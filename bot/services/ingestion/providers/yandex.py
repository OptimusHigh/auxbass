"""
TG Player - Yandex Music Provider
Supports Yandex Music tracks, albums, legacy & UUID playlists, artists,
search, OAuth Device Flow authentication, personal likes & playlists syncing,
and direct CDN downloading (no proxy) with AudioResolver fallback.
"""
import os
import re
import shutil
import logging
import asyncio
from typing import Optional, List, Tuple, Dict, Any, Callable

import aiohttp
from yandex_music import ClientAsync
from yandex_music.exceptions import DeviceAuthError
from yandex_music.utils.request_async import Request

from ..base import (
    BaseMusicProvider,
    EntityType,
    SourceEntity,
    TrackMetadata,
    DownloadedAudio,
)
from ..audio_resolver import audio_resolver

logger = logging.getLogger(__name__)

_YM_HOST = r"(?:https?://)?(?:m\.)?music\.yandex\.(?:ru|com|by|kz|uz)"

# Order matters: track-in-album must be checked before album.
_YM_TRACK_ALBUM_RE = re.compile(
    rf"^{_YM_HOST}/album/(\d+)/track/(\d+)(?:[/?#].*)?$", re.IGNORECASE
)
_YM_TRACK_RE = re.compile(
    rf"^{_YM_HOST}/track/(\d+)(?:[/?#].*)?$", re.IGNORECASE
)
_YM_ALBUM_RE = re.compile(
    rf"^{_YM_HOST}/album/(\d+)(?:[/?#].*)?$", re.IGNORECASE
)
_YM_LEGACY_PLAYLIST_RE = re.compile(
    rf"^{_YM_HOST}/users/([^/?#]+)/playlists/(\d+)(?:[/?#].*)?$", re.IGNORECASE
)
_YM_IFRAME_PLAYLIST_RE = re.compile(
    rf"^{_YM_HOST}/iframe/playlist/([^/?#]+)/(\d+)(?:[/?#].*)?$", re.IGNORECASE
)
_YM_UUID_PLAYLIST_RE = re.compile(
    rf"^{_YM_HOST}/playlists/([a-zA-Z0-9._\-]+)(?:[/?#].*)?$", re.IGNORECASE
)
_YM_ARTIST_RE = re.compile(
    rf"^{_YM_HOST}/artist/(\d+)(?:/tracks)?(?:[/?#].*)?$", re.IGNORECASE
)
_YM_USER_PROFILE_RE = re.compile(
    rf"{_YM_HOST}/users/([^/?#]+)", re.IGNORECASE
)


def _clean_text(value: Optional[str]) -> str:
    """Normalize NBSP and surrounding whitespace."""
    if not value or not isinstance(value, str):
        return ""
    return value.replace("\xa0", " ").strip()


def _format_cover_url(cover_uri: Optional[str]) -> Optional[str]:
    """Build full 1000x1000 HTTPS artwork URL from Yandex cover URI."""
    if not cover_uri or not isinstance(cover_uri, str):
        return None
    uri = cover_uri.strip()
    if not uri:
        return None
    uri = uri.replace("%%", "1000x1000")
    if uri.startswith("//"):
        return f"https:{uri}"
    if uri.startswith("http://") or uri.startswith("https://"):
        return uri
    return f"https://{uri.lstrip('/')}"


def _extract_cover_from_obj(obj: Any) -> Optional[str]:
    """Extract cover URL from a yandex_music model or raw dict."""
    if obj is None:
        return None
    if isinstance(obj, dict):
        uri = obj.get("cover_uri") or obj.get("coverUri") or obj.get("og_image") or obj.get("ogImage")
        if not uri:
            cover = obj.get("cover")
            if isinstance(cover, dict):
                items_uri = cover.get("items_uri") or cover.get("itemsUri") or []
                uri = cover.get("uri") or (items_uri[0] if items_uri else None)
        if not uri:
            albums = obj.get("albums") or []
            if albums and isinstance(albums[0], dict):
                uri = albums[0].get("cover_uri") or albums[0].get("coverUri") or albums[0].get("og_image")
        return _format_cover_url(uri)

    uri = getattr(obj, "cover_uri", None) or getattr(obj, "og_image", None)
    if not uri:
        cover = getattr(obj, "cover", None)
        if cover is not None:
            items_uri = getattr(cover, "items_uri", None) or []
            uri = getattr(cover, "uri", None) or (items_uri[0] if items_uri else None)
    if not uri:
        albums = getattr(obj, "albums", None) or []
        if albums:
            uri = getattr(albums[0], "cover_uri", None) or getattr(albums[0], "og_image", None)
    return _format_cover_url(uri)


def _extract_artists_str(artists: Any) -> str:
    """Join artist names from yandex_music Artist objects or dicts."""
    if not artists:
        return ""
    names: List[str] = []
    for a in artists:
        if isinstance(a, dict):
            name = _clean_text(a.get("name"))
        else:
            name = _clean_text(getattr(a, "name", None))
        if name:
            names.append(name)
    return ", ".join(names)


def _track_to_dict(
    track: Any,
    track_number: Optional[int] = None,
    fallback_album: Optional[str] = None,
    fallback_cover: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Serialize a yandex_music Track (or raw dict) into a plain dict."""
    if track is None:
        return None

    # Handle TrackShort wrapper
    if not isinstance(track, dict) and getattr(track, "track", None) is not None:
        track = track.track
    elif isinstance(track, dict) and isinstance(track.get("track"), dict):
        track = track["track"]

    if isinstance(track, dict):
        tid = track.get("id") or track.get("real_id") or track.get("realId")
        title = _clean_text(track.get("title"))
        version = _clean_text(track.get("version"))
        if version and version.lower() not in title.lower():
            title = f"{title} ({version})" if title else version
        artist = _extract_artists_str(track.get("artists")) or _clean_text(track.get("ugc_artist_name")) or "Unknown Artist"
        albums = track.get("albums") or []
        first_album = albums[0] if albums and isinstance(albums[0], dict) else {}
        album_id = first_album.get("id")
        album_title = _clean_text(first_album.get("title")) or fallback_album or None
        dur_ms = track.get("duration_ms") or track.get("durationMs") or 0
        duration = int(dur_ms) // 1000 if dur_ms else None
        cover_url = _extract_cover_from_obj(track) or fallback_cover
        isrc = track.get("isrc")
    else:
        tid = getattr(track, "id", None) or getattr(track, "real_id", None)
        title = _clean_text(getattr(track, "title", None))
        version = _clean_text(getattr(track, "version", None))
        if version and version.lower() not in title.lower():
            title = f"{title} ({version})" if title else version
        artist = (
            _extract_artists_str(getattr(track, "artists", None))
            or _clean_text(getattr(track, "ugc_artist_name", None))
            or "Unknown Artist"
        )
        albums = getattr(track, "albums", None) or []
        first_album = albums[0] if albums else None
        album_id = getattr(first_album, "id", None) if first_album else None
        album_title = _clean_text(getattr(first_album, "title", None)) if first_album else ""
        album_title = album_title or fallback_album or None
        dur_ms = getattr(track, "duration_ms", None) or 0
        duration = int(dur_ms) // 1000 if dur_ms else None
        cover_url = _extract_cover_from_obj(track) or fallback_cover
        isrc = getattr(track, "isrc", None)

    if not tid and not title:
        return None

    tid_str = str(tid) if tid is not None else ""
    if album_id is not None and tid_str:
        track_url = f"https://music.yandex.ru/album/{album_id}/track/{tid_str}"
    elif tid_str:
        track_url = f"https://music.yandex.ru/track/{tid_str}"
    else:
        track_url = ""

    return {
        "id": tid_str,
        "title": title or "Unknown Track",
        "artist": artist,
        "album": album_title,
        "duration": duration,
        "cover_url": cover_url,
        "url": track_url,
        "isrc": isrc,
        "track_number": track_number,
        "extra": {"is_yandex": True},
    }


def _dict_to_track_meta(
    item: Dict[str, Any],
    provider_name: str,
    auth_token: Optional[str] = None,
) -> TrackMetadata:
    extra = dict(item.get("extra") or {"is_yandex": True})
    if auth_token:
        extra["auth_token"] = auth_token
    return TrackMetadata(
        provider_name=provider_name,
        url=item.get("url") or "",
        title=item.get("title") or "Unknown Track",
        artist=item.get("artist") or "Unknown Artist",
        album=item.get("album"),
        duration=item.get("duration"),
        cover_url=item.get("cover_url"),
        track_number=item.get("track_number"),
        isrc=item.get("isrc"),
        external_id=item.get("id") or None,
        extra=extra,
    )


class YandexMusicProvider(BaseMusicProvider):
    name: str = "yandex"

    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    def can_handle(self, url: str) -> bool:
        if not url or not isinstance(url, str):
            return False
        etype, _ = self._parse_url(url)
        return etype is not None

    def _parse_url(self, url: str) -> Tuple[Optional[str], Optional[Tuple[str, ...]]]:
        """
        Parse Yandex Music URL into (kind, params_tuple).
        kind in: 'track', 'album', 'playlist_legacy', 'playlist_uuid', 'artist'.
        """
        raw = (url or "").strip()
        if not raw:
            return None, None

        m = _YM_TRACK_ALBUM_RE.match(raw)
        if m:
            return "track", (m.group(2), m.group(1))

        m = _YM_TRACK_RE.match(raw)
        if m:
            return "track", (m.group(1),)

        m = _YM_ALBUM_RE.match(raw)
        if m:
            return "album", (m.group(1),)

        m = _YM_LEGACY_PLAYLIST_RE.match(raw)
        if m:
            return "playlist_legacy", (m.group(1), m.group(2))

        m = _YM_IFRAME_PLAYLIST_RE.match(raw)
        if m:
            return "playlist_legacy", (m.group(1), m.group(2))

        m = _YM_UUID_PLAYLIST_RE.match(raw)
        if m:
            return "playlist_uuid", (m.group(1),)

        m = _YM_ARTIST_RE.match(raw)
        if m:
            return "artist", (m.group(1),)

        return None, None

    async def _get_client(self, auth_token: Optional[str] = None) -> ClientAsync:
        """
        Create a ClientAsync configured WITHOUT proxy (proxy_url=None).
        Falls back gracefully if anonymous init() fails.
        """
        request = Request(proxy_url=None)
        client = ClientAsync(token=auth_token or None, request=request)
        try:
            inited = await client.init()
            return inited or client
        except Exception as e:
            if auth_token:
                raise
            logger.debug(f"[Yandex] Anonymous ClientAsync.init() failed, continuing without init: {e}")
            return client

    async def _hydrate_playlist_tracks(
        self,
        client: ClientAsync,
        raw_tracks: List[Any],
        fallback_cover: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Resolve TrackShort / dict items into full track dicts, batch-fetching missing tracks."""
        if not raw_tracks:
            return []

        missing_indices: List[Tuple[int, str]] = []
        resolved_objs: List[Any] = [None] * len(raw_tracks)

        for idx, item in enumerate(raw_tracks):
            if isinstance(item, dict):
                tr = item.get("track") if isinstance(item.get("track"), dict) else (item if item.get("title") else None)
                if tr is not None:
                    resolved_objs[idx] = tr
                else:
                    tid = item.get("id") or item.get("trackId")
                    aid = item.get("albumId") or item.get("album_id")
                    if tid is not None:
                        key = f"{tid}:{aid}" if aid else str(tid)
                        missing_indices.append((idx, key))
            else:
                inner = getattr(item, "track", None)
                if inner is not None:
                    resolved_objs[idx] = inner
                elif getattr(item, "title", None):
                    resolved_objs[idx] = item
                else:
                    key = getattr(item, "track_id", None) or str(getattr(item, "id", "") or "")
                    if key:
                        missing_indices.append((idx, key))

        if missing_indices:
            batch_size = 100
            for start in range(0, len(missing_indices), batch_size):
                chunk = missing_indices[start : start + batch_size]
                ids_to_fetch = [k for _, k in chunk]
                try:
                    fetched = await client.tracks(ids_to_fetch)
                    if fetched:
                        for (target_idx, _), track_obj in zip(chunk, fetched):
                            resolved_objs[target_idx] = track_obj
                except Exception as e:
                    logger.warning(f"[Yandex] Failed to batch-fetch playlist tracks: {e}")

        serialized: List[Dict[str, Any]] = []
        num = 1
        for obj in resolved_objs:
            d = _track_to_dict(obj, track_number=num, fallback_cover=fallback_cover)
            if d:
                serialized.append(d)
                num += 1
        return serialized

    async def _fetch_uuid_playlist_http(
        self, uuid: str, auth_token: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Direct HTTP fallback for UUID/chart/liked playlists (trust_env=False, NO proxy)."""
        api_url = f"https://api.music.yandex.net/playlist/{uuid}"
        headers = {
            "User-Agent": self.USER_AGENT,
            "Accept": "application/json",
        }
        if auth_token:
            headers["Authorization"] = f"OAuth {auth_token}"

        try:
            async with aiohttp.ClientSession(headers=headers, trust_env=False) as session:
                async with session.get(api_url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status != 200:
                        logger.debug(f"[Yandex] HTTP playlist fallback returned {resp.status} for {uuid}")
                        return None
                    payload = await resp.json()
        except Exception as e:
            logger.warning(f"[Yandex] HTTP playlist fallback failed for {uuid}: {e}")
            return None

        if not isinstance(payload, dict):
            return None
        result = payload.get("result")
        return result if isinstance(result, dict) else payload

    async def resolve_entity(
        self, url: str, auth_token: Optional[str] = None
    ) -> SourceEntity:
        """Inspect Yandex Music URL and return SourceEntity with pre-fetched tracks."""
        kind, params = self._parse_url(url)
        if not kind or not params:
            raise ValueError("Некорректная ссылка Яндекс Музыки")

        client = await self._get_client(auth_token=auth_token)
        clean_url = url.strip()

        if kind == "track":
            track_id = params[0]
            tracks = await client.tracks([track_id])
            if not tracks:
                raise ValueError(f"Трек Яндекс Музыки '{track_id}' не найден.")
            track_obj = tracks[0]
            t_dict = _track_to_dict(track_obj)
            if not t_dict:
                raise ValueError(f"Не удалось получить метаданные трека '{track_id}'.")
            return SourceEntity(
                provider_name=self.name,
                entity_type=EntityType.TRACK,
                url=t_dict["url"] or clean_url,
                title=t_dict["title"],
                author=t_dict["artist"],
                cover_url=t_dict["cover_url"],
                track_count=1,
                raw_data={"tracks": [t_dict]},
            )

        if kind == "album":
            album_id = params[0]
            album = await client.albums_with_tracks(album_id)
            if not album:
                raise ValueError(f"Альбом Яндекс Музыки '{album_id}' не найден.")
            album_title = _clean_text(getattr(album, "title", None)) or f"Album {album_id}"
            album_author = _extract_artists_str(getattr(album, "artists", None)) or None
            cover_url = _extract_cover_from_obj(album)
            volumes = getattr(album, "volumes", None) or []
            track_dicts: List[Dict[str, Any]] = []
            num = 1
            for vol in volumes:
                for tr in (vol or []):
                    d = _track_to_dict(
                        tr,
                        track_number=num,
                        fallback_album=album_title,
                        fallback_cover=cover_url,
                    )
                    if d:
                        track_dicts.append(d)
                        num += 1
            return SourceEntity(
                provider_name=self.name,
                entity_type=EntityType.ALBUM,
                url=f"https://music.yandex.ru/album/{album_id}",
                title=album_title,
                author=album_author,
                cover_url=cover_url,
                track_count=len(track_dicts) or int(getattr(album, "track_count", 0) or 0),
                raw_data={"tracks": track_dicts},
            )

        if kind == "playlist_legacy":
            owner, pl_kind = params
            res = await client.users_playlists(pl_kind, owner)
            pl = res[0] if isinstance(res, list) and res else (res if not isinstance(res, list) else None)
            if not pl:
                raise ValueError(f"Плейлист Яндекс Музыки '{owner}/{pl_kind}' не найден.")
            title = _clean_text(getattr(pl, "title", None)) or f"Playlist {pl_kind}"
            pl_owner = getattr(pl, "owner", None)
            author = (
                _clean_text(
                    getattr(pl_owner, "display_name", None)
                    or getattr(pl_owner, "name", None)
                    or getattr(pl_owner, "login", None)
                )
                if pl_owner
                else owner
            ) or owner
            cover_url = _extract_cover_from_obj(pl)
            track_dicts = await self._hydrate_playlist_tracks(
                client, getattr(pl, "tracks", None) or [], fallback_cover=cover_url
            )
            return SourceEntity(
                provider_name=self.name,
                entity_type=EntityType.PLAYLIST,
                url=f"https://music.yandex.ru/users/{owner}/playlists/{pl_kind}",
                title=title,
                author=author,
                cover_url=cover_url,
                track_count=len(track_dicts) or int(getattr(pl, "track_count", 0) or 0),
                raw_data={"tracks": track_dicts},
            )

        if kind == "playlist_uuid":
            uuid = params[0]
            pl = None
            try:
                pl = await client.playlist(uuid)
            except Exception as e:
                logger.debug(f"[Yandex] client.playlist({uuid}) failed, trying HTTP fallback: {e}")

            if pl is not None:
                title = _clean_text(getattr(pl, "title", None)) or f"Playlist {uuid}"
                pl_owner = getattr(pl, "owner", None)
                author = (
                    _clean_text(
                        getattr(pl_owner, "display_name", None)
                        or getattr(pl_owner, "name", None)
                        or getattr(pl_owner, "login", None)
                    )
                    if pl_owner
                    else None
                )
                cover_url = _extract_cover_from_obj(pl)
                track_dicts = await self._hydrate_playlist_tracks(
                    client, getattr(pl, "tracks", None) or [], fallback_cover=cover_url
                )
            else:
                raw_pl = await self._fetch_uuid_playlist_http(uuid, auth_token=auth_token)
                if not raw_pl:
                    raise ValueError(f"Плейлист Яндекс Музыки '{uuid}' не найден.")
                title = _clean_text(raw_pl.get("title")) or f"Playlist {uuid}"
                pl_owner = raw_pl.get("owner") or {}
                author = (
                    _clean_text(
                        pl_owner.get("displayName")
                        or pl_owner.get("display_name")
                        or pl_owner.get("name")
                        or pl_owner.get("login")
                    )
                    or None
                )
                cover_url = _extract_cover_from_obj(raw_pl)
                track_dicts = await self._hydrate_playlist_tracks(
                    client, raw_pl.get("tracks") or [], fallback_cover=cover_url
                )

            return SourceEntity(
                provider_name=self.name,
                entity_type=EntityType.PLAYLIST,
                url=f"https://music.yandex.ru/playlists/{uuid}",
                title=title,
                author=author,
                cover_url=cover_url,
                track_count=len(track_dicts),
                raw_data={"tracks": track_dicts},
            )

        if kind == "artist":
            artist_id = params[0]
            brief_res, tracks_res = await asyncio.gather(
                client.artists_brief_info(artist_id),
                client.artists_tracks(artist_id, page_size=50),
                return_exceptions=True,
            )
            brief = None if isinstance(brief_res, Exception) else brief_res
            artist_tracks = None if isinstance(tracks_res, Exception) else tracks_res

            artist_obj = getattr(brief, "artist", None) if brief else None
            artist_name = _clean_text(getattr(artist_obj, "name", None)) or f"Artist {artist_id}"
            cover_url = _extract_cover_from_obj(artist_obj)

            raw_list = (
                (getattr(artist_tracks, "tracks", None) or [])
                if artist_tracks is not None
                else []
            )
            if not raw_list and brief is not None:
                raw_list = getattr(brief, "popular_tracks", None) or []

            if not raw_list and brief is None and artist_tracks is None:
                raise ValueError(f"Исполнитель Яндекс Музыки '{artist_id}' не найден.")

            track_dicts: List[Dict[str, Any]] = []
            num = 1
            for tr in raw_list:
                d = _track_to_dict(tr, track_number=num, fallback_cover=cover_url)
                if d:
                    track_dicts.append(d)
                    num += 1

            return SourceEntity(
                provider_name=self.name,
                entity_type=EntityType.PLAYLIST,
                url=f"https://music.yandex.ru/artist/{artist_id}",
                title=artist_name,
                author=artist_name,
                cover_url=cover_url,
                track_count=len(track_dicts),
                raw_data={"tracks": track_dicts},
            )

        raise ValueError("Неподдерживаемый тип ссылки Яндекс Музыки")

    async def fetch_tracklist(
        self, entity: SourceEntity, auth_token: Optional[str] = None
    ) -> List[TrackMetadata]:
        """Return TrackMetadata list from cached raw_data (or resolve if absent)."""
        if (not entity.raw_data or "tracks" not in entity.raw_data) and entity.url:
            resolved = await self.resolve_entity(entity.url, auth_token=auth_token)
            entity.raw_data = resolved.raw_data
            if not entity.title:
                entity.title = resolved.title
            if not entity.author:
                entity.author = resolved.author
            if not entity.cover_url:
                entity.cover_url = resolved.cover_url
            entity.track_count = resolved.track_count

        raw_tracks = (entity.raw_data or {}).get("tracks") or []
        return [
            _dict_to_track_meta(item, self.name, auth_token=auth_token)
            for item in raw_tracks
            if isinstance(item, dict)
        ]

    @staticmethod
    def _select_best_download_info(infos: List[Any]) -> Optional[Any]:
        """
        Pick best non-encrypted mp3 (prefer 320kbps, else >= 192kbps) or aac stream.
        """
        candidates = []
        for info in infos or []:
            codec = (getattr(info, "codec", None) or "").lower().strip()
            if not codec or "enc" in codec or codec not in ("mp3", "aac"):
                continue
            if not (getattr(info, "direct_link", None) or getattr(info, "download_info_url", None)):
                continue
            candidates.append(info)

        if not candidates:
            return None

        non_preview = [i for i in candidates if not getattr(i, "preview", False)]
        pool = non_preview if non_preview else candidates

        def _score(info: Any) -> Tuple[int, int]:
            codec = (getattr(info, "codec", None) or "").lower().strip()
            bitrate = int(getattr(info, "bitrate_in_kbps", 0) or 0)
            if codec == "mp3" and bitrate >= 320:
                tier = 4
            elif codec == "mp3" and bitrate >= 192:
                tier = 3
            elif codec == "aac":
                tier = 2
            else:
                tier = 1
            return (tier, bitrate)

        pool.sort(key=_score, reverse=True)
        return pool[0]

    async def _download_yandex_cdn(
        self,
        track_meta: TrackMetadata,
        temp_dir: str,
        auth_token: str,
        progress_hook: Optional[Callable[[int], None]] = None,
        track_id_override: Optional[str] = None,
    ) -> DownloadedAudio:
        """Download full track directly from Yandex Music CDN (no proxy)."""
        effective_track_id = track_id_override or track_meta.external_id
        if not effective_track_id:
            raise ValueError("Missing Yandex track ID for CDN download")
        client = await self._get_client(auth_token=auth_token)
        infos = await client.tracks_download_info(effective_track_id, get_direct_links=True)
        chosen = self._select_best_download_info(infos)
        if not chosen:
            raise ValueError("No suitable non-encrypted mp3/aac stream available")

        direct_url = getattr(chosen, "direct_link", None)
        if not direct_url and hasattr(chosen, "get_direct_link_async"):
            direct_url = await chosen.get_direct_link_async()
        if not direct_url:
            raise ValueError("Failed to obtain direct CDN link from Yandex Music")

        codec = (getattr(chosen, "codec", None) or "mp3").lower().strip()
        out_path = os.path.join(temp_dir, "resolved_audio.mp3")
        raw_path = os.path.join(temp_dir, "raw_audio.aac") if codec == "aac" else out_path

        if progress_hook:
            try:
                progress_hook(10)
            except Exception:
                pass

        headers = {"User-Agent": self.USER_AGENT}
        async with aiohttp.ClientSession(headers=headers, trust_env=False) as session:
            async with session.get(direct_url, timeout=aiohttp.ClientTimeout(total=120)) as resp:
                if resp.status != 200:
                    raise ValueError(f"Yandex CDN returned HTTP {resp.status}")
                total_bytes = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                with open(raw_path, "wb") as f:
                    async for chunk in resp.content.iter_chunked(65536):
                        if not chunk:
                            continue
                        f.write(chunk)
                        downloaded += len(chunk)
                        if progress_hook and total_bytes > 0:
                            pct = min(90, 10 + int((downloaded / total_bytes) * 80))
                            try:
                                progress_hook(pct)
                            except Exception:
                                pass

        if codec == "aac":
            ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"
            proc = await asyncio.create_subprocess_exec(
                ffmpeg_bin,
                "-y",
                "-i",
                raw_path,
                "-vn",
                "-codec:a",
                "libmp3lame",
                "-b:a",
                "320k",
                out_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await proc.communicate()
            try:
                os.remove(raw_path)
            except OSError:
                pass
            if proc.returncode != 0 or not os.path.exists(out_path):
                err_msg = (stderr or b"").decode("utf-8", errors="ignore")[:200]
                raise RuntimeError(f"ffmpeg failed converting AAC to MP3: {err_msg}")

        if not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
            raise FileNotFoundError("Downloaded Yandex audio file is empty or missing")

        # Guard against 30s preview snippets masquerading as full tracks
        actual_len: Optional[float] = None
        try:
            import mutagen
            mut_file = mutagen.File(out_path)
            if mut_file and mut_file.info and getattr(mut_file.info, "length", None):
                actual_len = float(mut_file.info.length)
        except Exception:
            actual_len = None

        expected_dur = track_meta.duration or 0
        if actual_len is not None and actual_len <= 35.0 and expected_dur > 45:
            try:
                os.remove(out_path)
            except OSError:
                pass
            raise ValueError(
                f"Yandex CDN returned a preview snippet ({actual_len:.1f}s vs expected {expected_dur}s)"
            )

        if actual_len:
            track_meta.duration = int(round(actual_len))

        cover_path: Optional[str] = None
        if track_meta.cover_url:
            candidate_cover = os.path.join(temp_dir, "cover.jpg")
            try:
                async with aiohttp.ClientSession(headers=headers, trust_env=False) as session:
                    async with session.get(track_meta.cover_url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                        if resp.status == 200:
                            data = await resp.read()
                            if data:
                                with open(candidate_cover, "wb") as cf:
                                    cf.write(data)
                                cover_path = candidate_cover
            except Exception as e:
                logger.warning(f"[Yandex] Failed to download cover for '{track_meta.title}': {e}")

        if progress_hook:
            try:
                progress_hook(100)
            except Exception:
                pass

        return DownloadedAudio(
            audio_path=out_path,
            cover_path=cover_path,
            metadata=track_meta,
            file_size=os.path.getsize(out_path),
            mime_type="audio/mpeg",
        )

    async def download_track(
        self,
        track_meta: TrackMetadata,
        temp_dir: str,
        progress_hook: Optional[Callable[[int], None]] = None,
        chunk_only: bool = False,
        chunk_duration: int = 30,
        chunk_start: Optional[int] = None,
        auth_token: Optional[str] = None,
    ) -> DownloadedAudio:
        """
        Download track directly via Yandex Music CDN when auth_token is present
        and full track is requested; otherwise seamlessly fall back to AudioResolver.
        """
        effective_token = auth_token or (track_meta.extra or {}).get("auth_token")
        url_kind, url_params = self._parse_url(track_meta.url or "")
        url_track_id = url_params[0] if url_kind == "track" and url_params else None
        effective_track_id = url_track_id or track_meta.external_id

        if effective_token and effective_track_id and not chunk_only:
            try:
                return await self._download_yandex_cdn(
                    track_meta=track_meta,
                    temp_dir=temp_dir,
                    auth_token=effective_token,
                    progress_hook=progress_hook,
                    track_id_override=effective_track_id,
                )
            except Exception as e:
                logger.info(
                    f"[Yandex] Direct CDN download failed for '{track_meta.artist} - {track_meta.title}', "
                    f"falling back to AudioResolver: {e}"
                )

        return await audio_resolver.resolve_and_download(
            track_meta,
            temp_dir,
            progress_hook=progress_hook,
            chunk_only=chunk_only,
            chunk_duration=chunk_duration,
            chunk_start=chunk_start,
        )

    async def search(self, query: str, limit: int = 30) -> List[TrackMetadata]:
        """Search Yandex Music tracks by keyword."""
        clean_query = (query or "").strip()
        if not clean_query or limit <= 0:
            return []

        try:
            client = await self._get_client()
            res = await client.search(clean_query, type_="track")
            raw_results = (res.tracks.results if res and res.tracks and res.tracks.results else [])[:limit]
        except Exception as e:
            logger.warning(f"[Yandex] Search failed for '{clean_query}': {e}")
            return []

        tracks: List[TrackMetadata] = []
        for idx, tr in enumerate(raw_results, start=1):
            d = _track_to_dict(tr, track_number=idx)
            if d:
                tracks.append(_dict_to_track_meta(d, self.name))
        return tracks

    # ============== Device Flow OAuth & Personal Account Sync ==============

    async def start_device_auth(self) -> dict:
        """Start Yandex OAuth Device Flow and return verification details."""
        request = Request(proxy_url=None)
        client = ClientAsync(request=request)
        code = await client.request_device_code(device_name="TG Player")
        return {
            "device_code": code.device_code,
            "user_code": code.user_code,
            "verification_url": code.verification_url,
            "interval": code.interval,
            "expires_in": code.expires_in,
        }

    async def poll_device_auth(self, device_code: str) -> dict:
        """Poll Yandex OAuth Device Flow once and normalize status."""
        request = Request(proxy_url=None)
        client = ClientAsync(request=request)
        try:
            token = await client.poll_device_token(device_code)
            if token is None:
                return {"status": "pending"}
            access_token = getattr(token, "access_token", None)
            if access_token:
                return {"status": "authorized", "access_token": access_token}
            return {"status": "error", "error": "Missing access_token in OAuth response"}
        except DeviceAuthError as e:
            err_str = str(e)
            if "expired" in err_str.lower():
                return {"status": "expired"}
            return {"status": "error", "error": err_str}
        except Exception as e:
            err_str = str(e)
            lower = err_str.lower()
            if "authorization_pending" in lower:
                return {"status": "pending"}
            if "expired" in lower:
                return {"status": "expired"}
            return {"status": "error", "error": err_str}

    @staticmethod
    def _looks_like_token(value: str) -> bool:
        raw = (value or "").strip()
        if not raw or " " in raw or "/" in raw or raw.startswith("http"):
            return False
        return raw.startswith("y0_") or len(raw) >= 32

    async def resolve_user_profile(
        self, username_or_token: str, auth_token: Optional[str] = None
    ) -> dict:
        """
        Resolve Yandex Music user profile via OAuth token or public username/URL.
        """
        raw = (username_or_token or "").strip()
        effective_token = auth_token or (raw if self._looks_like_token(raw) else None)

        if effective_token:
            client = await self._get_client(auth_token=effective_token)
            status = getattr(client, "me", None) or await client.account_status()
            acc = getattr(status, "account", None) if status else None
            uid = str(getattr(acc, "uid", "") or "")
            login = _clean_text(getattr(acc, "login", None)) or uid or "yandex_user"
            display_name = (
                _clean_text(getattr(acc, "display_name", None))
                or _clean_text(getattr(acc, "full_name", None))
                or login
            )

            likes_count = 0
            try:
                likes = await client.users_likes_tracks()
                if likes and getattr(likes, "tracks", None):
                    likes_count = len(likes.tracks)
            except Exception as e:
                logger.debug(f"[Yandex] Could not read likes count for '{login}': {e}")

            return {
                "external_id": uid or login,
                "username": login,
                "display_name": display_name,
                "profile_url": f"https://music.yandex.ru/users/{login}",
                "avatar_url": None,
                "likes_count": likes_count,
                "tracks_count": likes_count,
                "auth_token": effective_token,
            }

        m = _YM_USER_PROFILE_RE.search(raw)
        login = m.group(1) if m else raw.lstrip("@").strip()
        if not login:
            raise ValueError("Не удалось определить имя пользователя Яндекс Музыки.")

        likes_count = 0
        try:
            client = await self._get_client()
            likes = await client.users_likes_tracks(login)
            if likes and getattr(likes, "tracks", None):
                likes_count = len(likes.tracks)
        except Exception:
            likes_count = 0

        return {
            "external_id": login,
            "username": login,
            "display_name": login,
            "profile_url": f"https://music.yandex.ru/users/{login}",
            "avatar_url": None,
            "likes_count": likes_count,
            "tracks_count": likes_count,
            "auth_token": None,
        }

    async def fetch_user_likes(
        self,
        auth_token: str,
        limit: int = 40,
        cursor: Optional[str] = None,
        offset: Optional[int] = None,
    ) -> Tuple[List[TrackMetadata], Optional[str]]:
        """Fetch paginated liked tracks for an authenticated Yandex Music user."""
        resolved_offset = int(offset) if offset is not None else int(cursor or 0)
        client = await self._get_client(auth_token=auth_token)
        likes_obj = await client.users_likes_tracks()
        short_tracks = (getattr(likes_obj, "tracks", None) or []) if likes_obj else []
        total = len(short_tracks)
        page_slice = short_tracks[resolved_offset : resolved_offset + limit]

        if not page_slice:
            return [], None

        track_dicts = await self._hydrate_playlist_tracks(client, page_slice)
        tracks_meta = [
            _dict_to_track_meta(d, self.name, auth_token=auth_token)
            for d in track_dicts
        ]
        next_cursor = str(resolved_offset + limit) if (resolved_offset + limit) < total else None
        return tracks_meta, next_cursor

    def _playlist_to_info_dict(self, pl: Any, fallback_owner: Optional[str] = None) -> dict:
        owner_obj = getattr(pl, "owner", None)
        owner_login = (
            _clean_text(getattr(owner_obj, "login", None))
            or str(getattr(owner_obj, "uid", "") or "")
            or str(getattr(pl, "uid", "") or "")
            or (fallback_owner or "")
        )
        author = (
            _clean_text(getattr(owner_obj, "display_name", None))
            or _clean_text(getattr(owner_obj, "name", None))
            or owner_login
        )
        kind = getattr(pl, "kind", None)
        pl_uuid = getattr(pl, "playlist_uuid", None)
        if owner_login and kind is not None:
            pl_id = f"{owner_login}:{kind}"
            permalink_url = f"https://music.yandex.ru/users/{owner_login}/playlists/{kind}"
        elif pl_uuid:
            pl_id = str(pl_uuid)
            permalink_url = f"https://music.yandex.ru/playlists/{pl_uuid}"
        else:
            pl_id = str(kind or "")
            permalink_url = ""

        dur_ms = getattr(pl, "duration_ms", None) or 0
        return {
            "id": pl_id,
            "title": _clean_text(getattr(pl, "title", None)) or "Плейлист",
            "permalink_url": permalink_url,
            "artwork_url": _extract_cover_from_obj(pl),
            "track_count": int(getattr(pl, "track_count", None) or 0),
            "duration": int(dur_ms) // 1000 if dur_ms else 0,
            "author": author,
        }

    async def fetch_user_playlists(self, auth_token: str) -> List[dict]:
        """Fetch playlists owned by the authenticated Yandex Music user."""
        client = await self._get_client(auth_token=auth_token)
        playlists = await client.users_playlists_list()
        if not playlists:
            return []
        return [self._playlist_to_info_dict(pl) for pl in playlists]

    async def fetch_playlist_tracks(
        self,
        owner: str,
        kind: str,
        auth_token: Optional[str] = None,
    ) -> Tuple[dict, List[TrackMetadata]]:
        """Fetch playlist metadata and hydrated tracks by owner & kind."""
        client = await self._get_client(auth_token=auth_token)
        res = await client.users_playlists(kind, owner)
        pl = res[0] if isinstance(res, list) and res else (res if not isinstance(res, list) else None)
        if not pl:
            raise ValueError(f"Плейлист Яндекс Музыки '{owner}/{kind}' не найден.")

        info = self._playlist_to_info_dict(pl, fallback_owner=owner)
        track_dicts = await self._hydrate_playlist_tracks(
            client, getattr(pl, "tracks", None) or [], fallback_cover=info["artwork_url"]
        )
        if not info["track_count"]:
            info["track_count"] = len(track_dicts)
        tracks_meta = [
            _dict_to_track_meta(d, self.name, auth_token=auth_token)
            for d in track_dicts
        ]
        return info, tracks_meta
