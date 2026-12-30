"""
TG Player - Unified Audio Sourcing Engine
Finds and downloads unencrypted high-quality audio streams matching
metadata (artist, title, duration) for Spotify tracks, SoundCloud DRM fallbacks,
and YouTube Music fallback audio sourcing.
"""
import os
import re
import math
import shutil
import logging
import asyncio
import tempfile
from typing import Optional, List, Set, Callable, Tuple, Dict, Any

import aiohttp
import yt_dlp
from yt_dlp.utils import download_range_func

from shared.config import get_settings, get_proxy_url
from shared.matching import (
    clean_track_metadata,
    fuzzy_match_artist,
    fuzzy_match_title,
    fuzzy_match_album,
    normalize_title,
    normalize_unicode,
    remove_parenthetical,
    is_bogus_album_name,
    extract_version_markers,
    are_version_details_compatible,
    ARTIST_MATCH_THRESHOLD,
    TITLE_MATCH_THRESHOLD,
    ALBUM_MATCH_THRESHOLD,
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
    "free", "download", "release", "unreleased", "bass", "boosted",
    "bassboosted", "snippet", "with",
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


def _parse_ytm_views(views_val: Any) -> int:
    """Parse ytmusicapi views strings like '323K', '1.5M', '938' into int."""
    if isinstance(views_val, int):
        return max(0, views_val)
    if not views_val or not isinstance(views_val, str):
        return 0
    s = views_val.strip().upper().replace(",", "").replace(" ", "")
    m = re.match(r"^(\d+(?:\.\d+)?)([KMB]?)$", s)
    if not m:
        return 0
    num = float(m.group(1))
    mult = {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[m.group(2)]
    return int(num * mult)


class AudioResolver:
    """
    Resolves an unencrypted audio stream for any given TrackMetadata,
    matching duration, artist, title, and album, and downloads it in 320kbps MP3.
    Uses ytmusicapi (songs -> videos) with ISRC support, SoundCloud & ytsearch fallbacks.
    """

    MAX_DURATION_DIFF_SECONDS = 15

    def __init__(self):
        self._ytm_client = None
        self._ytm_proxy: Optional[str] = None

    def _get_ytmusic_client(self):
        """Lazily create/reuse YTMusic client configured with proxy."""
        try:
            from ytmusicapi import YTMusic
        except ImportError:
            return None

        proxy = get_proxy_url()
        if self._ytm_client is None or self._ytm_proxy != proxy:
            proxies = {"http": proxy, "https": proxy} if proxy else None
            self._ytm_client = YTMusic(proxies=proxies, language="en")
            self._ytm_proxy = proxy
        return self._ytm_client

    def _ytm_result_to_candidate(self, item: Dict[str, Any], is_isrc_search: bool = False) -> Optional[Dict[str, Any]]:
        """Convert ytmusicapi search result dict to unified candidate dict."""
        if not isinstance(item, dict):
            return None
        vid = item.get("videoId")
        if not vid:
            return None
        artists = [
            a.get("name").replace("\xa0", " ").strip()
            for a in (item.get("artists") or [])
            if isinstance(a, dict) and a.get("name")
        ]
        dur_sec = item.get("duration_seconds")
        if not dur_sec and item.get("duration"):
            parts = str(item["duration"]).split(":")
            try:
                if len(parts) == 2:
                    dur_sec = int(parts[0]) * 60 + int(parts[1])
                elif len(parts) == 3:
                    dur_sec = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
            except ValueError:
                dur_sec = 0
        album_obj = item.get("album")
        album_name = album_obj.get("name", "").replace("\xa0", " ").strip() if isinstance(album_obj, dict) else ""
        url = f"https://www.youtube.com/watch?v={vid}"
        return {
            "id": vid,
            "webpage_url": url,
            "url": url,
            "title": (item.get("title") or "").replace("\xa0", " ").strip(),
            "uploader": ", ".join(artists),
            "artists_list": artists,
            "album": album_name,
            "duration": int(dur_sec or 0),
            "verified": item.get("resultType") == "song",
            "isrc_search": is_isrc_search,
            "views": _parse_ytm_views(item.get("views")),
            "source": "ytmusic",
        }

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
        search_title_raw = re.sub(
            r'\s+[-–—]\s+(?:original(?:\s+(?:mix|version|edit))?|album\s+(?:version|mix)|single\s+(?:version|edit)|(?:\d{4}\s+)?remaster(?:ed)?(?:\s+\d{4})?)\s*$',
            '',
            clean_title_raw,
            flags=re.IGNORECASE,
        ).strip() or clean_title_raw
        base_query = f"{first_artist} {search_title_raw}".strip()
        yt_album_query = (
            f"{first_artist} {album_core} {search_title_raw}".strip()
            if album_core and len(album_core) >= 3 and album_core not in clean_artist
            else base_query
        )
        isrc = (track_meta.extra or {}).get("isrc") if track_meta.extra else None
        downloaded_audio_path = None
        matched_candidate_title = None
        matched_candidate_url = None

        all_candidates_map: Dict[str, Dict[str, Any]] = {}

        def _merge_candidates(cands: Any):
            if not isinstance(cands, list):
                return
            for c in cands:
                if not isinstance(c, dict):
                    continue
                cu = c.get("webpage_url") or c.get("url") or (f"https://www.youtube.com/watch?v={c['id']}" if c.get("id") else "")
                if not cu:
                    continue
                existing = all_candidates_map.get(cu)
                # Prefer structured ytmusic entry over flat ytsearch entry
                if not existing or (c.get("source") == "ytmusic" and existing.get("source") != "ytmusic"):
                    all_candidates_map[cu] = c

        # =========================================================================
        # Step 0: Fast-path ISRC search via YouTube Music if ISRC is available
        # =========================================================================
        if isrc and isinstance(isrc, str) and isrc.strip():
            isrc_cands = await self._search_ytmusic(isrc.strip(), filter_type="songs", limit=5, is_isrc_search=True)
            _merge_candidates(isrc_cands)

        # =========================================================================
        # Step 1: Concurrently search YouTube Music (verified songs) & SoundCloud
        # =========================================================================
        ytm_task = self._search_ytmusic(base_query, filter_type="songs", limit=20)
        sc_task = self._search_candidates(base_query, limit=10)
        tasks = [ytm_task, sc_task]
        if yt_album_query != base_query:
            tasks.append(self._search_ytmusic(yt_album_query, filter_type="songs", limit=10))

        step1_results = await asyncio.gather(*tasks, return_exceptions=True)
        for res in step1_results:
            _merge_candidates(res)

        ranked = self._rank_candidates(track_meta, list(all_candidates_map.values()), exclude_set)
        is_studio = not bool(extract_version_markers(clean_title_raw))

        # =========================================================================
        # Step 2: Fallback to YouTube Music videos & ytsearch if no strong verified song found
        # =========================================================================
        top_cand = ranked[0] if ranked else None
        has_strong_verified = bool(
            top_cand and top_cand.get("verified") and top_cand.get("_penalty", 999.0) <= -20.0
        )

        if not has_strong_verified or len(ranked) < 3:
            fallback_tasks = [
                self._search_ytmusic(yt_album_query, filter_type="videos", limit=8),
                self._search_youtube_candidates(yt_album_query, limit=8),
            ]
            if yt_album_query != base_query:
                fallback_tasks.append(self._search_youtube_candidates(base_query, limit=6))
            if is_studio:
                fallback_tasks.append(self._search_youtube_candidates(f"{first_artist} {search_title_raw} audio".strip(), limit=6))

            fb_results = await asyncio.gather(*fallback_tasks, return_exceptions=True)
            for res in fb_results:
                _merge_candidates(res)

            ranked = self._rank_candidates(track_meta, list(all_candidates_map.values()), exclude_set)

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

        # Resolve per-track artwork when missing (e.g. Spotify playlist import)
        if not track_meta.cover_url:
            resolved_cover = await self._resolve_missing_cover_url(track_meta)
            if resolved_cover:
                track_meta.cover_url = resolved_cover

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

    async def _resolve_missing_cover_url(self, track_meta: TrackMetadata) -> Optional[str]:
        """Resolve real per-track artwork URL via Spotify track oEmbed/embed or Deezer when missing."""
        if track_meta.provider_name == "spotify" and track_meta.url and "spotify" in track_meta.url:
            try:
                from .providers.spotify import SpotifyProvider
                sp = SpotifyProvider()
                sp_cover = await sp.resolve_track_cover(track_meta.url)
                if sp_cover:
                    return sp_cover
            except Exception as e:
                logger.debug(f"[AudioResolver] Spotify track cover lookup failed for {track_meta.title}: {e}")

        try:
            from bot.services.enrichment.deezer import deezer_client
            dz = await deezer_client.search_track(
                track_meta.title,
                track_meta.artist,
                duration=track_meta.duration,
                expected_album=track_meta.album,
            )
            if dz and dz.get("cover_url"):
                return dz["cover_url"]
        except Exception as e:
            logger.debug(f"[AudioResolver] Deezer cover lookup failed for {track_meta.title}: {e}")

        return None

    async def _search_ytmusic(
        self,
        query: str,
        filter_type: str = "songs",
        limit: int = 20,
        is_isrc_search: bool = False,
    ) -> List[dict]:
        """Search YouTube Music structured catalog via ytmusicapi."""
        def _run():
            ytm = self._get_ytmusic_client()
            if not ytm:
                return []
            raw_items = ytm.search(query, filter=filter_type, ignore_spelling=True, limit=limit) or []
            out = []
            for item in raw_items:
                cand = self._ytm_result_to_candidate(item, is_isrc_search=is_isrc_search)
                if cand:
                    out.append(cand)
            return out

        try:
            return await asyncio.to_thread(_run)
        except Exception as e:
            logger.debug(f"[AudioResolver] YTMusic search ({filter_type}) failed for '{query}': {e}")
            return []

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
            cand_artists_list = [str(a).replace("\xa0", " ").lower().strip() for a in (c.get("artists_list") or []) if a]
            cand_desc = (c.get("description") or "").replace("\xa0", " ").lower()
            cand_album = (c.get("album") or "").replace("\xa0", " ").lower().strip()
            is_verified_song = bool(c.get("verified"))
            views = int(c.get("views") or c.get("view_count") or 0)

            # If uploader not present in flat entry, try extracting from soundcloud URL path
            if not cand_uploader and "soundcloud.com/" in cand_url:
                match = re.search(r'soundcloud\.com/([^/]+)', cand_url)
                if match and match.group(1) not in ("discover", "stream", "search"):
                    cand_uploader = match.group(1).replace("-", " ")

            cand_uploader_lower = cand_uploader.lower()
            cand_title_lower = cand_title.lower()

            # Check duration difference
            dur_relax_penalty = 0.0
            if target.duration and cand_dur:
                diff = abs(cand_dur - target.duration)
                if diff > self.MAX_DURATION_DIFF_SECONDS:
                    # Allow relaxed fallback tier up to 35s diff if title is a high-confidence match
                    clean_target_t = target.title.lower()
                    clean_cand_t = cand_title_lower
                    if diff <= 35 and (fuzzy_match_title(target.title, cand_title) >= 0.7 or clean_target_t in clean_cand_t):
                        dur_relax_penalty = 60.0  # Heavy penalty so exact duration matches take priority
                    else:
                        continue
            else:
                diff = 8  # neutral penalty if duration unknown

            # Smooth spotDL-style exponential duration penalty: 0s->0, 2s->8.2, 5s->17.7, 10s->28.4, 15s->35.0
            duration_penalty = (1.0 - math.exp(-0.1 * diff)) * 45.0 + dur_relax_penalty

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

            # Artist match check (supports both ytmusic structured artists_list and uploader/channel string)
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
                or (fuzzy_match_artist(first_artist, cand_uploader_lower) >= ARTIST_MATCH_THRESHOLD)
                or any(fuzzy_match_artist(first_artist, ca) >= ARTIST_MATCH_THRESHOLD for ca in cand_artists_list)
            )

            # Album alignment when target album is known
            if album_core and len(album_core) >= 3:
                if cand_album:
                    # Structured album field from ytmusicapi (cleanest signal!)
                    cand_album_core = _extract_album_core(cand_album)
                    album_matches = (
                        fuzzy_match_album(target.album, cand_album) >= ALBUM_MATCH_THRESHOLD
                        or (cand_album_core and cand_album_core == album_core)
                        or bool(re.search(rf'(?<!\w){re.escape(album_core)}(?!\w)', cand_album))
                    )
                    if album_matches:
                        version_bonus -= 60.0
                    else:
                        version_penalty += 90.0
                else:
                    # Fallback for ytsearch / SoundCloud without structured album field:
                    # Strip label/copyright tail ("℗ ...", "Released on:") before checking description
                    clean_desc = re.split(r'(?:℗|released on:|auto-generated by youtube)', cand_desc, maxsplit=1)[0]
                    cand_meta_text = f"{cand_title_lower} {clean_desc}"
                    has_album_match = bool(re.search(rf'(?<!\w){re.escape(album_core)}(?!\w)', cand_meta_text))
                    if has_album_match:
                        version_bonus -= 50.0
                    else:
                        if "provided to youtube by" in cand_desc:
                            version_penalty += 25.0

                        # Check non-version / non-year parentheticals in candidate title (e.g. "(Fallout New Vegas)")
                        for paren_m in re.findall(r'[\(\[]([^\)\]]+)[\)\]]', cand_title_lower):
                            p_clean = " ".join(paren_m.split())
                            if p_clean in target.title.lower():
                                continue
                            if re.fullmatch(r'(?:19|20)\d{2}', p_clean):
                                continue
                            p_words = set(re.findall(r'\w+', p_clean))
                            if p_words & NON_ALBUM_PAREN_KEYWORDS:
                                continue
                            if p_clean and album_core not in p_clean and p_clean not in album_core:
                                version_penalty += 80.0
                                break

            if is_verified_song and is_artist:
                version_bonus -= 65.0  # Verified official song on YouTube Music
            elif is_topic:
                version_bonus -= 60.0  # Official distributor album upload on YouTube Music
            elif is_artist:
                version_bonus -= 45.0  # Official artist channel upload
            elif c.get("source") == "ytmusic" and (not first_artist or first_artist not in cand_title_lower):
                version_penalty += 200.0  # Different artist on YouTube Music (cover/unrelated)
            else:
                version_penalty += 35.0  # Third-party reupload penalty

            # ISRC exact match bonus when artist & title match
            if c.get("isrc_search") and is_artist:
                version_bonus -= 30.0

            # Official title markers
            if any(k in cand_title_lower for k in (
                "(official audio)", "[official audio]",
                "(official video)", "[official video]",
                "(official lyric video)", "[official lyric video]"
            )):
                version_bonus -= 25.0
            elif any(k in cand_title_lower for k in ("(audio)", "[audio]", "(lyric video)", "[lyric video]")):
                version_bonus -= 10.0

            # Gentle views tiebreaker (up to -10.0) for official/verified uploads
            views_bonus = 0.0
            if views > 0 and (is_artist or is_topic or is_verified_song):
                views_bonus = -min(10.0, math.log10(views + 1) * 1.2)

            # Total penalty: lower is better
            total_penalty = duration_penalty + (1.0 - title_score) * 20 + version_penalty + version_bonus + views_bonus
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
