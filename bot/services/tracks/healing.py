"""
TG Player - Track Healing & Reference Relinking Service

Provides unified, idempotent utilities for:
- Checking whether a Telegram file_id is actually alive via Bot API getFile
- Relinking UserLibrary / PlaylistTrack / AlbumTrack / SourceCollectionTrack / CommunityPostTrack
  from a dead Track to a live Track without violating UniqueConstraints
- Healing a dead Track via channel refresh or AudioResolver re-download + Telegram upload
"""
import asyncio
import logging
import os
import tempfile
from typing import Dict, List, Literal, Optional, Set, Tuple

import aiohttp
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.types import FSInputFile
from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from shared.config import get_settings
from shared.models import (
    AlbumTrack,
    ChannelMessage,
    ChannelMessageStatus,
    CommunityPostTrack,
    PlaylistTrack,
    SourceCollectionTrack,
    Track,
    UserLibrary,
    utcnow,
)

logger = logging.getLogger(__name__)

# Per-track locks to prevent concurrent re-downloads of the same track
_heal_locks: Dict[int, asyncio.Lock] = {}


def _get_heal_lock(track_id: int) -> asyncio.Lock:
    lock = _heal_locks.get(track_id)
    if lock is None:
        lock = asyncio.Lock()
        _heal_locks[track_id] = lock
    return lock


async def check_telegram_file_alive(file_id: Optional[str]) -> Literal["alive", "dead", "transient"]:
    """
    Verify whether `file_id` is currently accessible by the active Telegram bot.

    Returns:
        "alive"     - Bot API getFile returned ok=True, OR file exists (>20MB cloud limit)
        "dead"      - Telegram returned 400 wrong file_id / temporarily unavailable / empty/lazy
        "transient" - Network/5xx/429 error; caller must NOT mark the track unavailable
    """
    if not file_id or file_id.startswith("lazy:") or file_id.startswith("pending:"):
        return "dead"

    settings = get_settings()
    if not settings.bot_token:
        return "transient"

    base_url = settings.telegram_api_url.rstrip("/")
    api_url = f"{base_url}/bot{settings.bot_token}/getFile"

    try:
        from api.routers.player import get_http_session
        session = await get_http_session()
        async with session.get(api_url, params={"file_id": file_id}) as resp:
            if resp.status in (500, 502, 503, 504, 429):
                return "transient"
            try:
                data = await resp.json()
            except Exception:
                return "transient" if resp.status >= 500 else "dead"

            if resp.status == 200 and data.get("ok"):
                return "alive"

            desc = str(data.get("description", "")).lower()
            if "file is too big" in desc:
                return "alive"
            if resp.status == 400 or any(
                k in desc for k in ("wrong file_id", "wrong file identifier", "temporarily unavailable")
            ):
                return "dead"
            return "transient"
    except (aiohttp.ClientError, asyncio.TimeoutError) as e:
        logger.debug(f"[TrackHealing] Transient error checking file_id {file_id[:20]}...: {e}")
        return "transient"
    except Exception as e:
        logger.debug(f"[TrackHealing] Unexpected error checking file_id {file_id[:20]}...: {e}")
        return "transient"


async def relink_track_references(
    session,
    dead_track_id: int,
    live_track_id: int,
) -> Dict[str, object]:
    """
    Safely move/merge all user library, playlist, album, source collection, and community post
    references from `dead_track_id` to `live_track_id` without violating UniqueConstraints.

    Caller is responsible for committing the session (or calling inside a transaction).
    """
    if dead_track_id == live_track_id:
        return {"affected_user_ids": [], "relinked_library": 0, "merged_library": 0}

    affected_user_ids: Set[int] = set()
    relinked_library = 0
    merged_library = 0

    # 1. UserLibrary (uq_user_library_track: user_id, track_id)
    dead_libs = (
        await session.execute(select(UserLibrary).where(UserLibrary.track_id == dead_track_id))
    ).scalars().all()
    for d_lib in dead_libs:
        affected_user_ids.add(d_lib.user_id)
        existing_live = await session.scalar(
            select(UserLibrary).where(
                UserLibrary.user_id == d_lib.user_id,
                UserLibrary.track_id == live_track_id,
            )
        )
        if existing_live:
            if d_lib.is_liked and not existing_live.is_liked:
                existing_live.is_liked = True
                existing_live.liked_at = d_lib.liked_at or existing_live.liked_at
            if d_lib.liked_at and existing_live.liked_at and d_lib.liked_at < existing_live.liked_at:
                existing_live.liked_at = d_lib.liked_at
            existing_live.play_count = (existing_live.play_count or 0) + (d_lib.play_count or 0)
            if d_lib.added_at and existing_live.added_at and d_lib.added_at < existing_live.added_at:
                existing_live.added_at = d_lib.added_at
            await session.delete(d_lib)
            merged_library += 1
        else:
            d_lib.track_id = live_track_id
            relinked_library += 1

    # 2. PlaylistTrack (uq_playlist_track: playlist_id, track_id)
    dead_pts = (
        await session.execute(select(PlaylistTrack).where(PlaylistTrack.track_id == dead_track_id))
    ).scalars().all()
    for d_pt in dead_pts:
        existing_pt = await session.scalar(
            select(PlaylistTrack).where(
                PlaylistTrack.playlist_id == d_pt.playlist_id,
                PlaylistTrack.track_id == live_track_id,
            )
        )
        if existing_pt:
            await session.delete(d_pt)
        else:
            d_pt.track_id = live_track_id

    # 3. AlbumTrack (uq_album_track: album_id, track_id)
    dead_ats = (
        await session.execute(select(AlbumTrack).where(AlbumTrack.track_id == dead_track_id))
    ).scalars().all()
    for d_at in dead_ats:
        existing_at = await session.scalar(
            select(AlbumTrack).where(
                AlbumTrack.album_id == d_at.album_id,
                AlbumTrack.track_id == live_track_id,
            )
        )
        if existing_at:
            await session.delete(d_at)
        else:
            d_at.track_id = live_track_id

    # 4. SourceCollectionTrack (uq_source_collection_track: collection_id, track_id)
    dead_scts = (
        await session.execute(select(SourceCollectionTrack).where(SourceCollectionTrack.track_id == dead_track_id))
    ).scalars().all()
    for d_sct in dead_scts:
        existing_sct = await session.scalar(
            select(SourceCollectionTrack).where(
                SourceCollectionTrack.collection_id == d_sct.collection_id,
                SourceCollectionTrack.track_id == live_track_id,
            )
        )
        if existing_sct:
            await session.delete(d_sct)
        else:
            d_sct.track_id = live_track_id

    # 5. CommunityPostTrack (uq_community_post_track: post_id, track_id)
    dead_cpts = (
        await session.execute(select(CommunityPostTrack).where(CommunityPostTrack.track_id == dead_track_id))
    ).scalars().all()
    for d_cpt in dead_cpts:
        existing_cpt = await session.scalar(
            select(CommunityPostTrack).where(
                CommunityPostTrack.post_id == d_cpt.post_id,
                CommunityPostTrack.track_id == live_track_id,
            )
        )
        if existing_cpt:
            await session.delete(d_cpt)
        else:
            d_cpt.track_id = live_track_id

    # 6. Clean up FAILED channel messages for the dead track & mark dead track unavailable
    await session.execute(
        delete(ChannelMessage).where(
            ChannelMessage.track_id == dead_track_id,
            ChannelMessage.status == ChannelMessageStatus.FAILED,
        )
    )
    dead_track = await session.get(Track, dead_track_id)
    if dead_track and not dead_track.is_unavailable:
        dead_track.is_unavailable = True
        dead_track.updated_at = utcnow()

    await session.flush()
    return {
        "affected_user_ids": sorted(affected_user_ids),
        "relinked_library": relinked_library,
        "merged_library": merged_library,
    }


async def queue_channel_forwards_for_track(session, track_id: int, user_ids: Optional[List[int]] = None) -> int:
    """Queue track forwarding to active channels for all (or specified) library owners."""
    try:
        from bot.services.channels import get_channel_service
        ch_svc = get_channel_service()
    except Exception:
        return 0
    if not ch_svc:
        return 0

    if user_ids is None:
        user_ids = (
            await session.execute(select(UserLibrary.user_id).where(UserLibrary.track_id == track_id))
        ).scalars().all()

    queued = 0
    for uid in set(user_ids):
        try:
            if await ch_svc.forward_track_to_channel(uid, track_id):
                queued += 1
        except Exception as e:
            logger.debug(f"[TrackHealing] Channel forward queue failed for user {uid}, track {track_id}: {e}")
    return queued


async def heal_dead_track(
    session,
    bot: Bot,
    track_id: int,
    *,
    target_chat_id: Optional[int] = None,
    custom_url: Optional[str] = None,
    try_channel_refresh: bool = True,
    queue_channel_forward: bool = True,
) -> Tuple[Optional[Track], str]:
    """
    Attempt to heal a dead/unavailable track (or replace audio via custom_url):
      1. Try refresh_file_id_from_channel (when try_channel_refresh and not custom_url)
      2. Download stream via provider (custom_url) or AudioResolver (artist + title + duration)
      3. Upload to Telegram via `bot.send_audio`
      4. Either relink references if `file_unique_id` already exists on another Track,
         or update this Track in-place (preserving playlists, albums, likes, enrichment)

    Returns:
        (healed_track_or_None, status_reason)
        status_reason in {
            "not_found", "refreshed_from_channel", "skipped_no_metadata",
            "download_failed", "exceeds_size_limit", "telegram_upload_failed",
            "relinked_to_unique", "redownloaded"
        }
    """
    lock = _get_heal_lock(track_id)
    async with lock:
        track = await session.scalar(
            select(Track)
            .options(selectinload(Track.enrichment), selectinload(Track.lyrics))
            .where(Track.id == track_id)
        )
        if not track:
            return None, "not_found"

        if try_channel_refresh and not custom_url:
            try:
                from api.routers.player import refresh_file_id_from_channel
                new_fid, _err, _ = await refresh_file_id_from_channel(track.id, session)
                if new_fid:
                    await session.refresh(track)
                    return track, "refreshed_from_channel"
            except Exception as ref_err:
                logger.debug(f"[TrackHealing] Channel refresh error for track {track.id}: {ref_err}")

        clean_title = (track.title or "").strip()
        clean_artist = (track.artist or "").strip()
        if (
            not custom_url
            and (
                not clean_title
                or clean_title.lower() in ("без названия", "unknown track", "track")
                or not clean_artist
                or clean_artist.lower() in ("неизвестен", "unknown artist", "artist", "<unknown>")
            )
        ):
            return None, "skipped_no_metadata"

        settings = get_settings()
        from bot.services.ingestion.audio_resolver import audio_resolver
        from bot.services.ingestion.base import TrackMetadata
        from bot.services.ingestion.registry import provider_registry

        cover_url = track.enrichment.cover_url if track.enrichment else None

        with tempfile.TemporaryDirectory(dir=tempfile.gettempdir()) as temp_dir:
            try:
                if custom_url:
                    prov = provider_registry.find_provider(custom_url)
                    if not prov:
                        raise ValueError(f"No provider found for URL: {custom_url}")
                    meta = TrackMetadata(
                        provider_name=prov.name,
                        url=custom_url,
                        title=clean_title or "Track",
                        artist=clean_artist or "Artist",
                        duration=track.duration,
                        cover_url=cover_url,
                    )
                    downloaded = await prov.download_track(meta, temp_dir)
                else:
                    meta = TrackMetadata(
                        provider_name="system",
                        url=track.source_url or "",
                        title=clean_title,
                        artist=clean_artist,
                        duration=track.duration,
                        cover_url=cover_url,
                    )
                    downloaded = await audio_resolver.resolve_and_download(meta, temp_dir=temp_dir)
            except Exception as dl_err:
                logger.warning(f"[TrackHealing] Download failed for track {track.id} ('{clean_artist} - {clean_title}'): {dl_err}")
                return None, "download_failed"

            is_local_bot_api = bool(
                settings.telegram_api_url and not settings.telegram_api_url.startswith("https://api.telegram.org")
            )
            max_upload_size = 2000 * 1024 * 1024 if is_local_bot_api else 50 * 1024 * 1024
            if downloaded.file_size > max_upload_size:
                logger.warning(f"[TrackHealing] Track {track.id} downloaded size {downloaded.file_size} exceeds limit")
                return None, "exceeds_size_limit"

            dest_chat = target_chat_id or settings.scanner_buffer_chat_id or track.uploader_id
            safe_filename = f"{clean_artist or 'Artist'} - {clean_title or 'Track'}.mp3".replace("/", "-")
            audio_input = FSInputFile(downloaded.audio_path, filename=safe_filename)
            thumb_input = (
                FSInputFile(downloaded.cover_path)
                if downloaded.cover_path and os.path.exists(downloaded.cover_path)
                else None
            )

            sent_msg = None
            retries = 3
            while retries > 0:
                try:
                    sent_msg = await bot.send_audio(
                        chat_id=dest_chat,
                        audio=audio_input,
                        title=clean_title or None,
                        performer=clean_artist or None,
                        duration=downloaded.metadata.duration if downloaded.metadata else track.duration,
                        thumbnail=thumb_input,
                    )
                    break
                except TelegramRetryAfter as e:
                    logger.warning(f"[TrackHealing] Flood wait {e.retry_after}s uploading track {track.id}")
                    await asyncio.sleep(e.retry_after + 1)
                    retries -= 1
                except TelegramBadRequest as e:
                    logger.error(f"[TrackHealing] TelegramBadRequest uploading track {track.id} to {dest_chat}: {e}")
                    break
                except Exception as e:
                    logger.error(f"[TrackHealing] Upload error for track {track.id}: {e}")
                    break

            if not sent_msg or not sent_msg.audio:
                return None, "telegram_upload_failed"

            new_file_id = sent_msg.audio.file_id
            new_unique_id = sent_msg.audio.file_unique_id
            new_duration = sent_msg.audio.duration or (downloaded.metadata.duration if downloaded.metadata else track.duration)
            new_file_size = sent_msg.audio.file_size or downloaded.file_size
            new_mime_type = sent_msg.audio.mime_type or "audio/mpeg"

            # Check for file_unique_id collision with another Track row
            existing_other = await session.scalar(
                select(Track)
                .options(selectinload(Track.enrichment), selectinload(Track.lyrics))
                .where(Track.file_unique_id == new_unique_id, Track.id != track.id)
            )
            if existing_other:
                existing_other.file_id = new_file_id
                existing_other.duration = new_duration or existing_other.duration
                existing_other.file_size = new_file_size or existing_other.file_size
                existing_other.mime_type = new_mime_type
                existing_other.is_unavailable = False
                existing_other.is_chunk = False
                existing_other.updated_at = utcnow()
                relink_stats = await relink_track_references(session, track.id, existing_other.id)
                await session.commit()
                await session.refresh(existing_other)
                if queue_channel_forward:
                    await queue_channel_forwards_for_track(
                        session, existing_other.id, relink_stats["affected_user_ids"] or None
                    )
                logger.info(f"[TrackHealing] Relinked dead track {track.id} -> existing live track {existing_other.id}")
                return existing_other, "relinked_to_unique"

            # Update dead track in-place
            track.file_id = new_file_id
            track.file_unique_id = new_unique_id
            track.duration = new_duration
            track.file_size = new_file_size
            track.mime_type = new_mime_type
            track.file_name = safe_filename
            track.is_unavailable = False
            track.is_chunk = False
            track.updated_at = utcnow()

            await session.execute(
                delete(ChannelMessage).where(
                    ChannelMessage.track_id == track.id,
                    ChannelMessage.status == ChannelMessageStatus.FAILED,
                )
            )
            await session.commit()
            await session.refresh(track)

            if queue_channel_forward:
                await queue_channel_forwards_for_track(session, track.id)

            logger.info(f"[TrackHealing] Healed track {track.id} ('{clean_artist} - {clean_title}') in-place")
            return track, "redownloaded"
