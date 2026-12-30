"""
TG Player - Spotify Music Provider
Supports Spotify tracks, albums, playlists, public profiles, and personal account
likes syncing via browser session token (sp_dc) or public embed parser.
"""
import os
import re
import json
import logging
import asyncio
import tempfile
from typing import Optional, List, Tuple, Dict, Any, Callable

import aiohttp

from shared.config import get_proxy_url
from shared.matching import clean_track_metadata
from ..base import (
    BaseMusicProvider,
    EntityType,
    SourceEntity,
    TrackMetadata,
    DownloadedAudio,
)
from ..audio_resolver import audio_resolver

logger = logging.getLogger(__name__)


class SpotifyProvider(BaseMusicProvider):
    name: str = "spotify"

    USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

    # Match: open.spotify.com/track/..., /album/..., /playlist/..., /user/...
    # or URI: spotify:track:..., spotify:album:..., spotify:playlist:...
    URL_PATTERN = re.compile(
        r"(?:https?://(?:open|play)\.spotify\.com/(?:intl-[a-z]{2}/)?(track|album|playlist|user)/([a-zA-Z0-9]+)|spotify:(track|album|playlist|user):([a-zA-Z0-9]+))"
    )

    def can_handle(self, url: str) -> bool:
        return bool(self.URL_PATTERN.search(url.strip()))

    def _parse_url(self, url: str) -> Tuple[Optional[str], Optional[str]]:
        """Extract (entity_type, entity_id) from Spotify URL or URI."""
        m = self.URL_PATTERN.search(url.strip())
        if not m:
            return None, None
        etype = m.group(1) or m.group(3)
        eid = m.group(2) or m.group(4)
        return etype, eid

    async def _fetch_oembed_data(self, entity_type: str, entity_id: str) -> dict:
        """Fallback fetch from public Spotify oEmbed API."""
        target_url = f"https://open.spotify.com/{entity_type}/{entity_id}"
        oembed_url = f"https://open.spotify.com/oembed?url={target_url}"
        headers = {
            "User-Agent": self.USER_AGENT,
            "Accept": "application/json",
        }
        proxy = get_proxy_url()
        try:
            async with aiohttp.ClientSession(headers=headers, trust_env=True) as session:
                async with session.get(oembed_url, timeout=aiohttp.ClientTimeout(total=10), proxy=proxy) as resp:
                    if resp.status == 200:
                        return await resp.json()
        except Exception as e:
            logger.debug(f"[Spotify] oEmbed fallback failed for {target_url}: {e}")
        return {}

    async def _fetch_open_page_meta(self, entity_type: str, entity_id: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Fallback parser for open.spotify.com meta tags (title, author, cover)."""
        page_url = f"https://open.spotify.com/{entity_type}/{entity_id}"
        proxy = get_proxy_url()
        html = None
        for ua in (
            "Mozilla/5.0 (compatible; Discordbot/2.0; +https://discordapp.com)",
            "facebookexternalhit/1.1",
        ):
            headers = {
                "User-Agent": ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
            try:
                async with aiohttp.ClientSession(headers=headers, trust_env=True) as session:
                    async with session.get(page_url, timeout=aiohttp.ClientTimeout(total=12), proxy=proxy) as resp:
                        if resp.status == 200:
                            html = await resp.text()
                            if html:
                                break
            except Exception as e:
                logger.debug(f"[Spotify] Open page fallback failed for {page_url}: {e}")

        if not html:
            return None, None, None

        import html as html_lib

        def _meta(prop: str) -> Optional[str]:
            m = re.search(rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)["\']', html, re.IGNORECASE)
            if not m:
                m = re.search(rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(prop)}["\']', html, re.IGNORECASE)
            return html_lib.unescape(m.group(1)).strip() if m else None

        og_title = _meta("og:title")
        og_image = _meta("og:image")
        musician = _meta("music:musician_description")
        if musician:
            return og_title, musician, og_image

        og_desc = _meta("og:description") or ""
        # Typical format: "Dubsidia · Song · 2012" or "Listen to X on Spotify. Dubsidia · Song · 2012."
        cleaned_desc = re.sub(r"^Listen to .*? on Spotify\.\s*", "", og_desc, flags=re.IGNORECASE).strip()
        if "·" in cleaned_desc:
            candidate = cleaned_desc.split("·", 1)[0].strip()
            if candidate:
                return og_title, candidate, og_image

        title_tag = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
        if title_tag:
            raw_t = html_lib.unescape(title_tag.group(1)).strip()
            # Format: "Elekktroshockk - Original Mix - song and lyrics by Dubsidia | Spotify"
            m_by = re.search(r"\bby\s+(.+?)\s*\|\s*Spotify\s*$", raw_t, re.IGNORECASE)
            if m_by:
                return og_title, m_by.group(1).strip(), og_image

        return og_title, None, og_image

    async def _fetch_embed_data(self, entity_type: str, entity_id: str) -> dict:
        """Fetch and extract __NEXT_DATA__ JSON from public Spotify embed page."""
        embed_url = f"https://open.spotify.com/embed/{entity_type}/{entity_id}"
        headers = {
            "User-Agent": self.USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        proxy = get_proxy_url()

        async with aiohttp.ClientSession(headers=headers, trust_env=True) as session:
            async with session.get(embed_url, timeout=aiohttp.ClientTimeout(total=15), proxy=proxy) as resp:
                if resp.status == 404:
                    raise ValueError(f"Spotify {entity_type} '{entity_id}' не найден (404).")
                if resp.status != 200:
                    raise ValueError(f"Не удалось загрузить страницу Spotify ({resp.status}).")
                html = await resp.text()

        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.DOTALL)
        if not m:
            raise ValueError("Не удалось извлечь метаданные со страницы Spotify.")

        data = json.loads(m.group(1))
        entity = (
            data.get("props", {})
            .get("pageProps", {})
            .get("state", {})
            .get("data", {})
            .get("entity", {})
        )
        return entity

    async def resolve_track_cover(self, track_url: str) -> Optional[str]:
        """Resolve official album artwork URL for an individual Spotify track."""
        etype_str, eid = self._parse_url(track_url)
        if etype_str != "track" or not eid:
            return None

        # 1. Fast path: Spotify oEmbed API (returns 300x300 thumbnail_url; upgrade to 640x640 hash)
        try:
            oembed = await self._fetch_oembed_data("track", eid)
            thumb = oembed.get("thumbnail_url") if isinstance(oembed, dict) else None
            if thumb:
                if "ab67616d00001e02" in thumb:
                    return thumb.replace("ab67616d00001e02", "ab67616d0000b273")
                return thumb
        except Exception as e:
            logger.debug(f"[Spotify] oEmbed cover lookup failed for {eid}: {e}")

        # 2. Fallback: Spotify embed page visualIdentity
        try:
            embed_data = await self._fetch_embed_data("track", eid)
            images = (
                embed_data.get("visualIdentity", {}).get("image")
                or embed_data.get("images")
                or embed_data.get("album", {}).get("images")
                or []
            )
            if isinstance(images, list) and images:
                sorted_imgs = sorted(images, key=lambda x: x.get("maxWidth") or x.get("width") or 0, reverse=True)
                return sorted_imgs[0].get("url")
        except Exception as e:
            logger.debug(f"[Spotify] Embed cover lookup failed for {eid}: {e}")

        return None

    async def resolve_entity(self, url: str) -> SourceEntity:
        """Inspect Spotify URL and return metadata with track count and artwork."""
        etype_str, eid = self._parse_url(url)
        if not etype_str or not eid:
            raise ValueError("Некорректная ссылка Spotify")

        if etype_str == "track":
            etype = EntityType.TRACK
        elif etype_str == "album":
            etype = EntityType.ALBUM
        elif etype_str == "playlist":
            etype = EntityType.PLAYLIST
        else:
            raise ValueError(f"Тип сущности Spotify '{etype_str}' пока не поддерживается.")

        clean_url = f"https://open.spotify.com/{etype_str}/{eid}"
        entity_data = {}
        for attempt in range(2):
            try:
                entity_data = await self._fetch_embed_data(etype_str, eid)
                if entity_data and (entity_data.get("artists") or entity_data.get("subtitle") or etype != EntityType.TRACK):
                    break
            except Exception as embed_err:
                logger.warning(f"[Spotify] Embed fetch failed for {clean_url} (attempt {attempt + 1}): {embed_err}")
            if attempt == 0:
                await asyncio.sleep(0.5)

        title = (entity_data.get("title") or entity_data.get("name") or "").replace("\xa0", " ").strip() or None
        author = None
        artists = entity_data.get("artists") or []
        if artists:
            author = ", ".join(
                a.get("name").replace("\xa0", " ").strip()
                for a in artists
                if isinstance(a, dict) and a.get("name")
            )
        elif entity_data.get("subtitle"):
            author = entity_data.get("subtitle").replace("\xa0", " ").strip()

        cover_url = None
        images = (
            entity_data.get("visualIdentity", {}).get("image")
            or entity_data.get("images")
            or entity_data.get("album", {}).get("images")
            or []
        )
        if isinstance(images, list) and images:
            sorted_imgs = sorted(images, key=lambda x: x.get("maxWidth") or x.get("width") or 0, reverse=True)
            cover_url = sorted_imgs[0].get("url")

        # Fallback to oEmbed if embed page returned empty or incomplete data
        if not title or title.strip() == "Spotify Item" or (etype == EntityType.TRACK and not author):
            oembed_data = await self._fetch_oembed_data(etype_str, eid)
            if oembed_data:
                if not title or title.strip() == "Spotify Item":
                    title = oembed_data.get("title")
                if not cover_url and oembed_data.get("thumbnail_url"):
                    cover_url = oembed_data.get("thumbnail_url")
                if not author and oembed_data.get("author_name"):
                    author = oembed_data.get("author_name")
                if not entity_data:
                    entity_data = {
                        "title": title,
                        "name": title,
                        "id": eid,
                    }

        # Fallback to open.spotify.com meta tags if author/title is still missing
        if not title or title.strip() == "Spotify Item" or (etype == EntityType.TRACK and not author):
            meta_title, meta_author, meta_cover = await self._fetch_open_page_meta(etype_str, eid)
            if (not title or title.strip() == "Spotify Item") and meta_title:
                title = meta_title
            if not author and meta_author:
                author = meta_author
            if not cover_url and meta_cover:
                cover_url = meta_cover
            if title and not entity_data:
                entity_data = {"title": title, "name": title, "id": eid}

        # Strict validation: never allow dummy fallbacks to silently leak into download engine
        if not title or title.strip().lower() in ("spotify item", "unknown"):
            proxy_hint = f" (прокси: {get_proxy_url()})" if get_proxy_url() else " (прокси НЕ настроен, добавьте PROXY_URL в .env)"
            raise ValueError(f"Не удалось извлечь название трека из Spotify{proxy_hint}. Проверьте доступ к Spotify.")

        if etype == EntityType.TRACK and (not author or author.strip().lower() in ("artist", "unknown")):
            proxy_hint = f" (прокси: {get_proxy_url()})" if get_proxy_url() else " (прокси НЕ настроен)"
            raise ValueError(f"Не удалось определить исполнителя трека из Spotify '{title}'{proxy_hint}.")

        track_list = entity_data.get("trackList") or []
        track_count = len(track_list) if etype != EntityType.TRACK else 1

        return SourceEntity(
            provider_name=self.name,
            entity_type=etype,
            url=clean_url,
            title=title,
            author=author,
            cover_url=cover_url,
            track_count=track_count,
            raw_data=entity_data,
        )

    async def fetch_tracklist(self, entity: SourceEntity) -> List[TrackMetadata]:
        """Fetch list of all tracks from the Spotify entity."""
        if not entity.raw_data and entity.url:
            try:
                resolved = await self.resolve_entity(entity.url)
                entity.raw_data = resolved.raw_data
                if not entity.title:
                    entity.title = resolved.title
                if not entity.author:
                    entity.author = resolved.author
                if not entity.cover_url:
                    entity.cover_url = resolved.cover_url
            except Exception as e:
                logger.warning(f"[Spotify] Could not re-resolve entity metadata for {entity.url}: {e}")

        raw = entity.raw_data or {}

        if entity.entity_type == EntityType.TRACK:
            title = raw.get("title") or raw.get("name") or entity.title
            if not title or title.strip().lower() in ("spotify item", "unknown"):
                raise ValueError("Некорректное название трека Spotify.")
            artists = raw.get("artists") or []
            artist_name = ", ".join(a.get("name") for a in artists if a.get("name")) if artists else entity.author
            if not artist_name or artist_name.strip().lower() in ("artist", "unknown"):
                raise ValueError(f"Некорректный исполнитель трека Spotify: '{title}'.")
            dur_ms = raw.get("duration") or 0
            duration = int(dur_ms / 1000) if dur_ms else None

            return [
                TrackMetadata(
                    provider_name=self.name,
                    url=entity.url,
                    title=title,
                    artist=artist_name,
                    album=raw.get("album", {}).get("name"),
                    duration=duration,
                    cover_url=entity.cover_url,
                    external_id=str(raw.get("id") or ""),
                )
            ]

        # Album or Playlist
        track_list = raw.get("trackList") or []
        tracks: List[TrackMetadata] = []
        is_album = (entity.entity_type == EntityType.ALBUM)

        for idx, item in enumerate(track_list, start=1):
            if not isinstance(item, dict):
                continue

            t_title = (item.get("title") or f"Track {idx}").replace("\xa0", " ").strip()
            t_artist = (item.get("subtitle") or entity.author or "Artist").replace("\xa0", " ").strip()
            dur_ms = item.get("duration") or 0
            duration = int(dur_ms / 1000) if dur_ms else None
            uri = item.get("uri") or ""
            t_id = uri.split(":")[-1] if ":" in uri else str(item.get("id") or idx)
            t_url = f"https://open.spotify.com/track/{t_id}" if t_id else f"{entity.url}#{idx}"

            # Spotify embed playlist trackList items do not include per-track images.
            # Never propagate the playlist cover onto individual tracks; only albums share artwork.
            item_cover = item.get("cover_url") or item.get("image")
            if not item_cover and isinstance(item.get("images"), list) and item["images"]:
                sorted_imgs = sorted(
                    [img for img in item["images"] if isinstance(img, dict) and img.get("url")],
                    key=lambda x: x.get("maxWidth") or x.get("width") or 0,
                    reverse=True,
                )
                if sorted_imgs:
                    item_cover = sorted_imgs[0]["url"]
            track_cover = item_cover or (entity.cover_url if is_album else None)

            tracks.append(
                TrackMetadata(
                    provider_name=self.name,
                    url=t_url,
                    title=t_title,
                    artist=t_artist,
                    album=entity.title if is_album else None,
                    duration=duration,
                    cover_url=track_cover,
                    track_number=idx,
                    external_id=t_id,
                )
            )

        return tracks

    async def download_track(
        self,
        track_meta: TrackMetadata,
        temp_dir: str,
        progress_hook: Optional[Callable[[int], None]] = None,
        chunk_only: bool = False,
        chunk_duration: int = 30,
        chunk_start: Optional[int] = None,
    ) -> DownloadedAudio:
        """
        Download track using the Audio Sourcing Engine.
        Matches unencrypted audio streams, applies 320kbps MP3 conversion (or 192kbps 30s preview),
        and saves official high-resolution artwork.
        """
        return await audio_resolver.resolve_and_download(
            track_meta,
            temp_dir,
            progress_hook=progress_hook,
            chunk_only=chunk_only,
            chunk_duration=chunk_duration,
            chunk_start=chunk_start,
        )

    async def search(self, query: str, limit: int = 30) -> List[TrackMetadata]:
        """
        Search tracks by keyword.
        Uses SoundCloud provider search for high-fidelity streamable catalog.
        """
        from .soundcloud import SoundCloudProvider
        sc = SoundCloudProvider()
        results = await sc.search(query, limit=limit)
        # Re-tag provider as spotify-compatible search item
        return [
            TrackMetadata(
                provider_name=self.name,
                url=r.url,
                title=r.title,
                artist=r.artist,
                duration=r.duration,
                cover_url=r.cover_url,
                external_id=r.external_id,
            )
            for r in results
        ]

    # ============== Spotify Public Profile Resolution ==============

    async def resolve_user_profile(
        self, username_or_url: str, auth_token: Optional[str] = None
    ) -> dict:
        """
        Resolve Spotify user profile identifier.
        """
        raw = username_or_url.strip()
        user_id = raw
        if "spotify.com/user/" in raw:
            m = re.search(r"spotify\.com/user/([a-zA-Z0-9_\-]+)", raw)
            if m:
                user_id = m.group(1)

        return {
            "external_id": user_id,
            "username": user_id,
            "display_name": user_id,
            "profile_url": f"https://open.spotify.com/user/{user_id}",
            "avatar_url": None,
            "likes_count": 0,
            "tracks_count": 0,
            "auth_token": None,
        }
