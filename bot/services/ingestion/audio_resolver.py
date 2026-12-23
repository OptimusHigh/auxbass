"""
TG Player - Unified Audio Sourcing Engine
Finds and downloads unencrypted high-quality audio streams matching
metadata (artist, title, duration) for Spotify tracks, SoundCloud DRM fallbacks,
and YouTube Music fallback audio sourcing.
"""
import os
import re
import shutil
import logging
import asyncio
import tempfile
from typing import Optional, List, Set, Callable, Tuple

import aiohttp
import yt_dlp
from yt_dlp.utils import download_range_func

from shared.config import get_settings, get_proxy_url
from shared.matching import (
    clean_track_metadata,
    fuzzy_match_artist,
    fuzzy_match_title,
    normalize_title,
    normalize_unicode,
    remove_parenthetical,
    is_bogus_album_name,
    extract_version_markers,
    are_version_details_compatible,
    ARTIST_MATCH_THRESHOLD,
    TITLE_MATCH_THRESHOLD,
)
from .base import TrackMetadata, DownloadedAudio, calculate_preview_range

logger = logging.getLogger(__name__)

NON_ALBUM_PAREN_KEYWORDS = {
    "official", "audio", "video", "lyric", "lyrics", "visualizer",
    "hd", "hq", "4k", "remaster", "remastered", "ost", "soundtrack",
    "original", "mix", "remix", "rmx", "vip", "edit", "bootleg",
    "rework", "flip", "live", "acoustic", "instrumental", "cover",
    "slowed", "reverb", "sped up", "speed up", "feat", "ft", "featuring",
    "prod", "explicit", "clean", "radio", "extended", "club", "dub",
}


def _extract_album_core(album: Optional[str]) -> str:
    """Extract clean searchable album name without OST/Deluxe parenthetical suffixes."""
    if not album or is_bogus_album_name(album):
        return ""
    cleaned = album.replace("\xa0", " ").strip()
    cleaned = remove_parenthetical(cleaned)
    cleaned = normalize_unicode(cleaned).lower()
    cleaned = re.sub(r"\b(?:original\s+(?:game|motion\s+picture)?\s*soundtrack|soundtrack|ost|deluxe\s+edition|deluxe)\b", "", cleaned)
    cleaned = " ".join(cleaned.split()).strip(" -:")
    return cleaned


class AudioResolver:
    """
    Resolves an unencrypted audio stream for any given TrackMetadata,
    matching duration, artist, and title, and downloads it in 320kbps MP3.
    Features candidate retry loop and automatic fallback to YouTube Music on DRM.
    """

    MAX_DURATION_DIFF_SECONDS = 15

    def _get_ydl_opts(self, extra: Optional[dict] = None) -> dict:
        settings = get_settings()
        opts = {
            "quiet": True,
            "no_warnings": True,
            "socket_timeout": settings.ytdlp_timeout,
            "retries": 5,
            "fragment_retries": 10,
            "file_access_retries": 3,
            "extractor_retries": 3,
            "remote_components": ["ejs:github"],
        }
        deno_path = shutil.which("deno")
        if not deno_path:
            for candidate in ("/home/container/.deno/bin/deno", os.path.expanduser("~/.deno/bin/deno")):
                if os.path.isfile(candidate):
                    deno_path = candidate
                    break
        if deno_path:
            opts["js_runtimes"] = {"deno": {"path": deno_path}}
        if settings.ytdlp_pot_base_url and settings.ytdlp_pot_base_url.strip():
            opts["extractor_args"] = {
                "youtubepot-bgutilhttp": {"base_url": [settings.ytdlp_pot_base_url.strip()]},
                "youtube": {"player_client": ["mweb", "web"]},
            }
        if settings.ytdlp_cookies_file and os.path.isfile(settings.ytdlp_cookies_file):
            opts["cookiefile"] = settings.ytdlp_cookies_file
        proxy = get_proxy_url()
        if proxy:
            opts["proxy"] = proxy
        if extra:
            opts.update(extra)
        return opts

    async def resolve_and_download(
        self,
        track_meta: TrackMetadata,
        temp_dir: str,
        exclude_urls: Optional[Set[str]] = None,
        progress_hook: Optional[Callable[[int], None]] = None,
        chunk_only: bool = False,
        chunk_duration: int = 30,
        chunk_start: Optional[int] = None,
    ) -> DownloadedAudio:
        """
        Find an alternative unencrypted audio stream matching the track,
        download it at 320kbps MP3 (or 192kbps 30s chunk), and tag it with original metadata and cover.
        Tries SoundCloud candidates with retry loop, then falls back to YouTube Music.
        """
        clean_title_raw = (track_meta.title or "").replace("\xa0", " ").strip()
        clean_artist_raw = (track_meta.artist or "").replace("\xa0", " ").strip()
        clean_title = clean_title_raw.lower()
        clean_artist = clean_artist_raw.lower()
        if clean_title in ("spotify item", "unknown track", "") or clean_artist in ("artist", "unknown artist", ""):
            raise ValueError(
                f"Невозможно подобрать аудио: некорректные метаданные '{track_meta.artist} - {track_meta.title}'. "
                f"Проверьте настройки прокси (PROXY_URL в .env) для корректного получения информации о треке."
            )

        os.makedirs(temp_dir, exist_ok=True)
        exclude_set = set(exclude_urls or set())
        if track_meta.url:
            exclude_set.add(track_meta.url)

        first_artist = clean_artist_raw.split(",")[0].split(" feat")[0].split(" ft")[0].strip()
        album_core = _extract_album_core(track_meta.album)
        base_query = f"{first_artist} {clean_title_raw}".strip()
        yt_primary_query = (
            f"{first_artist} {album_core} {clean_title_raw}".strip()
            if album_core and len(album_core) >= 3 and album_core not in clean_artist
            else base_query
        )
        downloaded_audio_path = None
        matched_candidate_title = None
        matched_candidate_url = None

        # =========================================================================
        # Concurrently search both SoundCloud and YouTube candidates
        # =========================================================================
        sc_task = self._search_candidates(base_query, limit=10)
        yt_task = self._search_youtube_candidates(yt_primary_query, limit=10)

        sc_candidates, yt_candidates = await asyncio.gather(sc_task, yt_task, return_exceptions=True)
        all_candidates = []
        if isinstance(sc_candidates, list):
            all_candidates.extend(sc_candidates)
        if isinstance(yt_candidates, list):
            all_candidates.extend(yt_candidates)

        ranked = self._rank_candidates(track_meta, all_candidates, exclude_set)

        is_studio = not bool(extract_version_markers(clean_title_raw))

        # Ensure we have resilient alternative candidates if primary pool is small or sub-optimal
        best_penalty = ranked[0].get("_penalty", 999.0) if ranked else 999.0
        if len(ranked) < 3 or best_penalty > 10.0:
            more_queries = []
            if yt_primary_query != base_query:
                more_queries.append(base_query)
            if is_studio:
                more_queries.append(f"{first_artist} {clean_title_raw} audio".strip())
            more_queries.append(f"{first_artist} {clean_title_raw} topic".strip())

            seen_urls = {c.get("webpage_url") or c.get("url") for c in ranked}
            for q in more_queries:
                try:
                    more_yt = await self._search_youtube_candidates(q, limit=6)
                    for mc in self._rank_candidates(track_meta, more_yt, exclude_set):
                        mc_url = mc.get("webpage_url") or mc.get("url")
                        if mc_url and mc_url not in seen_urls:
                            seen_urls.add(mc_url)
                            ranked.append(mc)
                except Exception as q_err:
                    logger.debug(f"[AudioResolver] Auxiliary YouTube query '{q}' failed: {q_err}")

            ranked.sort(key=lambda x: x.get("_penalty", 999.0))

        for cand in ranked:
            cand_url = cand.get("webpage_url") or cand.get("url")
            if not cand_url and cand.get("id"):
                cand_url = f"https://www.youtube.com/watch?v={cand['id']}"
            cand_title = cand.get("title") or "Track"
            try:
                logger.info(
                    f"[AudioResolver] Trying candidate for '{track_meta.artist} - {track_meta.title}': "
                    f"'{cand_title}' ({cand_url}) [penalty={cand.get('_penalty', 0):.1f}]"
                )
                downloaded_audio_path = await self._download_stream(
                    cand_url, temp_dir, progress_hook=progress_hook,
                    chunk_only=chunk_only, chunk_duration=chunk_duration,
                    chunk_start=chunk_start, total_duration=track_meta.duration,
                )
                matched_candidate_title = cand_title
                matched_candidate_url = cand_url
                break
            except Exception as e:
                err_clean = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', str(e))
                logger.warning(f"[AudioResolver] Candidate '{cand_title}' failed: {err_clean}. Trying next candidate...")

        if not downloaded_audio_path or not os.path.exists(downloaded_audio_path):
            raise ValueError(
                f"Не удалось найти доступный незашифрованный аудиопоток для '{track_meta.artist} - {track_meta.title}'."
            )

        logger.info(
            f"[AudioResolver] Successfully sourced audio for '{track_meta.artist} - {track_meta.title}' "
            f"via '{matched_candidate_title}' ({matched_candidate_url})"
        )

        # Download high-quality cover artwork if available
        cover_path = None
        if track_meta.cover_url:
            cover_path = os.path.join(temp_dir, "cover.jpg")
            try:
                proxy = get_proxy_url()
                async with aiohttp.ClientSession(trust_env=True) as session:
                    async with session.get(track_meta.cover_url, timeout=aiohttp.ClientTimeout(total=10), proxy=proxy) as resp:
                        if resp.status == 200:
                            content = await resp.read()
                            with open(cover_path, "wb") as f:
                                f.write(content)
                        else:
                            cover_path = None
            except Exception as e:
                logger.warning(f"[AudioResolver] Failed to download cover for {track_meta.title}: {e}")
                cover_path = None

        if not cover_path:
            track_meta.cover_url = None

        file_size = os.path.getsize(downloaded_audio_path)

        # Check real length with mutagen to keep metadata accurate
        try:
            import mutagen
            mut_file = mutagen.File(downloaded_audio_path)
            if mut_file and mut_file.info and getattr(mut_file.info, "length", None):
                actual_track_len = float(mut_file.info.length)
                if not chunk_only:
                    track_meta.duration = int(round(actual_track_len))
        except Exception:
            pass

        if chunk_only:
            if track_meta.duration and track_meta.duration > chunk_duration:
                track_meta.extra["full_duration"] = track_meta.duration
            track_meta.duration = chunk_duration
            track_meta.extra["is_chunk"] = True
        else:
            track_meta.extra["is_chunk"] = False

        return DownloadedAudio(
            audio_path=downloaded_audio_path,
            cover_path=cover_path,
            metadata=track_meta,
            file_size=file_size,
            mime_type="audio/mpeg",
        )

    async def _search_candidates(self, query: str, limit: int = 10) -> List[dict]:
        """Search SoundCloud for potential unencrypted candidate streams."""
        def _search():
            ydl_opts = self._get_ydl_opts({
                "extract_flat": True,
                "skip_download": True,
            })
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                res = ydl.extract_info(f"scsearch{limit}:{query}", download=False)
                return res.get("entries") or []

        try:
            return await asyncio.to_thread(_search)
        except Exception as e:
            logger.warning(f"[AudioResolver] SoundCloud candidate search failed for '{query}': {e}")
            return []

    async def _search_youtube_candidates(self, query: str, limit: int = 6) -> List[dict]:
        """Search YouTube for potential candidate streams."""
        def _search_yt():
            ydl_opts = self._get_ydl_opts({
                "extract_flat": True,
                "skip_download": True,
            })
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                res = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
                return res.get("entries") or []

        try:
            return await asyncio.to_thread(_search_yt)
        except Exception as e:
            logger.warning(f"[AudioResolver] YouTube candidate search failed for '{query}': {e}")
            return []

    def _rank_candidates(
        self,
        target: TrackMetadata,
        candidates: List[dict],
        exclude_urls: Set[str],
    ) -> List[dict]:
        """Score candidates based on duration match, title similarity, version, and album alignment."""
        valid_candidates: List[Tuple[float, dict]] = []

        target_markers = extract_version_markers(target.title)
        if target.extra and target.extra.get("tags"):
            tags_list = target.extra.get("tags")
            if isinstance(tags_list, list):
                target_markers |= extract_version_markers(" ".join(str(t) for t in tags_list if t))

        clean_target_artist = (target.artist or "").replace("\xa0", " ").lower().strip()
        first_artist = clean_target_artist.split(",")[0].split(" feat")[0].split(" ft")[0].strip()
        album_core = _extract_album_core(target.album)
        album_tokens = album_core.split() if album_core else []

        for c in candidates:
            if not isinstance(c, dict):
                continue
            cand_url = c.get("webpage_url") or c.get("url") or ""
            if not cand_url and c.get("id"):
                cand_url = f"https://www.youtube.com/watch?v={c['id']}"

            if not cand_url or cand_url in exclude_urls:
                continue

            cand_dur = int(c.get("duration") or 0)
            cand_title = (c.get("title") or "").replace("\xa0", " ")
            cand_uploader = (c.get("uploader") or c.get("channel") or "").replace("\xa0", " ").strip()
            cand_desc = (c.get("description") or "").replace("\xa0", " ").lower()
            cand_album = (c.get("album") or "").replace("\xa0", " ").lower()

            # If uploader not present in flat entry, try extracting from soundcloud URL path
            if not cand_uploader and "soundcloud.com/" in cand_url:
                match = re.search(r'soundcloud\.com/([^/]+)', cand_url)
                if match and match.group(1) not in ("discover", "stream", "search"):
                    cand_uploader = match.group(1).replace("-", " ")

            cand_uploader_lower = cand_uploader.lower()
            cand_title_lower = cand_title.lower()
            cand_text = f"{cand_title_lower} {cand_album} {cand_desc}"

            # Check duration difference
            if target.duration and cand_dur:
                diff = abs(cand_dur - target.duration)
                if diff > self.MAX_DURATION_DIFF_SECONDS:
                    # Allow relaxed fallback tier up to 35s diff if title is a high-confidence match
                    clean_target_t = target.title.lower()
                    clean_cand_t = cand_title_lower
                    if diff <= 35 and (fuzzy_match_title(target.title, cand_title) >= 0.7 or clean_target_t in clean_cand_t):
                        diff += 60.0  # Heavy penalty so exact duration matches take priority
                    else:
                        continue
            else:
                diff = 10  # neutral penalty if duration unknown

            title_score = fuzzy_match_title(target.title, cand_title)
            norm_target_title = normalize_title(target.title)
            norm_cand_title = normalize_title(cand_title)
            has_exact_title_substring = bool(
                norm_target_title and (
                    norm_target_title in norm_cand_title
                    or norm_target_title in cand_title_lower
                )
            )
            if title_score < TITLE_MATCH_THRESHOLD and not has_exact_title_substring:
                continue

            cand_markers = extract_version_markers(cand_title)

            # Version alignment: distinguish studio vs live/acoustic/remix
            version_penalty = 0.0
            version_bonus = 0.0

            # Heavy penalty for covers, karaoke, tributes, bootlegs, nightcore unless target asked for them
            if any(k in cand_title_lower for k in ("cover", "tribute", "karaoke", "bootleg", "slowed", "reverb", "nightcore", "speed up")):
                if not any(k in target.title.lower() for k in ("cover", "tribute", "karaoke", "bootleg", "slowed", "reverb", "nightcore", "speed up")):
                    version_penalty += 400.0

            if target_markers != cand_markers or not are_version_details_compatible(target.title, cand_title):
                # Version mismatch (e.g. user wants studio, candidate is live, or vice-versa, or different remix)
                version_penalty += 250.0
            else:
                # Both versions agree (e.g. both are live, or both are studio, or same remix)
                if target_markers:
                    version_bonus -= 15.0

            # Album alignment when target album is known (e.g. Fallout 3 vs Fallout New Vegas)
            if album_core and len(album_core) >= 3:
                has_album_match = bool(re.search(rf'(?<!\w){re.escape(album_core)}(?!\w)', cand_text))
                if has_album_match:
                    version_bonus -= 50.0
                else:
                    # YouTube auto-generated Topic descriptions contain "Provided to YouTube by ... <Album>"
                    if "provided to youtube by" in cand_desc:
                        version_penalty += 80.0

                    # Check non-version parentheticals in candidate title (e.g. "(Fallout New Vegas)")
                    for paren_m in re.findall(r'[\(\[]([^\)\]]+)[\)\]]', cand_title_lower):
                        p_clean = " ".join(paren_m.split())
                        if p_clean in target.title.lower():
                            continue
                        p_words = set(re.findall(r'\w+', p_clean))
                        if p_words & NON_ALBUM_PAREN_KEYWORDS:
                            continue
                        if p_clean and album_core not in p_clean and p_clean not in album_core:
                            version_penalty += 150.0
                            break

                    # If album_core has a series prefix + number/word (e.g. "fallout 3", "crysis 2"),
                    # penalize candidates mentioning the series prefix with a DIFFERENT sequel/subtitle.
                    if len(album_tokens) >= 2 and len(album_tokens[0]) >= 4:
                        series_prefix = album_tokens[0]
                        expected_next = album_tokens[1]
                        for m_series in re.finditer(rf'(?<!\w){re.escape(series_prefix)}\s+([a-z0-9]+)', cand_text):
                            found_next = m_series.group(1)
                            if found_next != expected_next and found_next not in ("soundtrack", "ost", "theme", "music"):
                                version_penalty += 200.0
                                break

            # Studio official upload bonuses (Artist - Topic or Official Audio)
            is_topic = cand_uploader_lower.endswith(" - topic")
            clean_uploader_nospace = cand_uploader_lower.replace(" ", "")
            clean_artist_nospace = clean_target_artist.replace(" ", "")
            first_artist_nospace = first_artist.replace(" ", "")

            is_artist = (
                cand_uploader_lower == clean_target_artist
                or cand_uploader_lower == first_artist
                or clean_target_artist in cand_uploader_lower
                or (len(first_artist) > 3 and first_artist in cand_uploader_lower)
                or (len(clean_artist_nospace) > 3 and clean_artist_nospace in clean_uploader_nospace)
                or (len(first_artist_nospace) > 3 and first_artist_nospace in clean_uploader_nospace)
            )

            if is_topic:
                version_bonus -= 60.0  # Official distributor album upload on YouTube Music
            elif is_artist:
                version_bonus -= 45.0  # Official artist channel upload
            else:
                version_penalty += 35.0  # Third-party reupload penalty

            # Official title markers
            if any(k in cand_title_lower for k in (
                "(official audio)", "[official audio]",
                "(official video)", "[official video]",
                "(official lyric video)", "[official lyric video]"
            )):
                version_bonus -= 25.0
            elif any(k in cand_title_lower for k in ("(audio)", "[audio]", "(lyric video)", "[lyric video]")):
                version_bonus -= 10.0

            # Total penalty: lower is better
            total_penalty = diff * 1.5 + (1.0 - title_score) * 20 + version_penalty + version_bonus
            c_with_score = dict(c)
            c_with_score["_penalty"] = total_penalty
            valid_candidates.append((total_penalty, c_with_score))

        valid_candidates.sort(key=lambda x: x[0])
        return [c for _, c in valid_candidates]

    def _pick_best_candidate(
        self,
        target: TrackMetadata,
        candidates: List[dict],
        exclude_urls: Set[str],
    ) -> Optional[dict]:
        """Score candidates and return the single best one (for backwards compatibility)."""
        ranked = self._rank_candidates(target, candidates, exclude_urls)
        return ranked[0] if ranked else None

    async def _download_stream(
        self,
        url: str,
        temp_dir: str,
        progress_hook: Optional[Callable[[int], None]] = None,
        chunk_only: bool = False,
        chunk_duration: int = 30,
        chunk_start: Optional[int] = None,
        total_duration: Optional[int] = None,
    ) -> str:
        """Download candidate audio stream to MP3 at 320kbps (or 192kbps 30s preview chunk)."""
        out_template = os.path.join(temp_dir, "resolved_audio.%(ext)s")

        # Calculate preview range avoiding empty intros
        start_sec, end_sec = (0, chunk_duration)
        if chunk_only:
            if chunk_start is not None:
                start_sec = max(0, chunk_start)
                end_sec = start_sec + chunk_duration
            else:
                start_sec, end_sec = calculate_preview_range(total_duration, chunk_seconds=chunk_duration)
            logger.info(
                f"[AudioResolver] Downloading {chunk_duration}s preview chunk for stream {url} "
                f"(range: {start_sec}s..{end_sec}s)"
            )

        def _yt_progress(d):
            if not progress_hook:
                return
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                if total > 0:
                    pct = min(99, max(0, int((downloaded / total) * 100)))
                    try:
                        progress_hook(pct)
                    except Exception:
                        pass
            elif d.get("status") == "finished":
                try:
                    progress_hook(100)
                except Exception:
                    pass

        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            def _dl():
                ydl_opts = self._get_ydl_opts({
                    "format": "bestaudio/best",
                    "outtmpl": out_template,
                    "concurrent_fragment_downloads": 1,
                    "color": "never",
                    "progress_hooks": [_yt_progress] if progress_hook else [],
                    "postprocessors": [
                        {
                            "key": "FFmpegExtractAudio",
                            "preferredcodec": "mp3",
                            "preferredquality": "192" if chunk_only else "0",
                        }
                    ],
                })
                if chunk_only:
                    ydl_opts["download_ranges"] = download_range_func(None, [(start_sec, end_sec)])
                    ydl_opts["force_keyframes_at_cuts"] = True

                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([url])

            try:
                await asyncio.to_thread(_dl)
                break
            except Exception as dl_err:
                err_clean = re.sub(r'\x1b\[[0-9;]*[a-zA-Z]', '', str(dl_err))
                err_lower = err_clean.lower()
                is_net_err = any(
                    k in err_lower
                    for k in ("_ssl", "handshake", "timed out", "timeout", "connection", "transport", "403", "forbidden")
                )
                if attempt < max_attempts and is_net_err:
                    logger.warning(
                        f"[AudioResolver] Transient network/SSL glitch downloading '{url}' (attempt {attempt}/{max_attempts}): {err_clean}. "
                        f"Retrying with single-connection mode..."
                    )
                    await asyncio.sleep(1.5)
                    continue
                raise dl_err

        expected_audio = os.path.join(temp_dir, "resolved_audio.mp3")
        if not os.path.exists(expected_audio):
            for f in os.listdir(temp_dir):
                if f.lower().endswith((".mp3", ".m4a", ".opus", ".ogg")):
                    expected_audio = os.path.join(temp_dir, f)
                    break

        if not os.path.exists(expected_audio):
            raise FileNotFoundError(f"Failed to extract audio from resolved stream: {url}")

        if not chunk_only:
            actual_len = None
            try:
                import mutagen
                mut_file = mutagen.File(expected_audio)
                if mut_file and mut_file.info and getattr(mut_file.info, "length", None):
                    actual_len = float(mut_file.info.length)
            except Exception:
                pass
            expected_dur = total_duration or 0
            if actual_len is not None and actual_len <= 35.0 and expected_dur > 45:
                try:
                    os.remove(expected_audio)
                except Exception:
                    pass
                raise ValueError(
                    f"Candidate stream '{url}' returned a 30s preview snippet ({actual_len:.1f}s), not a full track"
                )

        return expected_audio


# Global singleton instance
audio_resolver = AudioResolver()
