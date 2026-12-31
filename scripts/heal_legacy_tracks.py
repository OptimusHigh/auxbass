"""
TG Player - Global Legacy Track Audit & Self-Healing Script

Safely audits tracks with stale/legacy Telegram file_ids (e.g. from Jan/Feb 2026 bot migration),
refreshes channel-backed tracks, relinks duplicates to live tracks, marks unrecoverable ones
unavailable, and optionally re-downloads dead tracks via AudioResolver without losing user
library dates, likes, playlists, albums, or channel sync.

Usage:
    python scripts/heal_legacy_tracks.py --phase audit --dry-run
    python scripts/heal_legacy_tracks.py --phase audit
    python scripts/heal_legacy_tracks.py --phase redownload --user-id 733016419
    python scripts/heal_legacy_tracks.py --phase all --user-id 874295897 --limit 50
"""
import argparse
import asyncio
import logging
import os
import shutil
import sys
from datetime import datetime
from typing import Optional

from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from sqlalchemy import select, or_

# Ensure project root is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.config import get_settings
from shared.database import get_session, init_db, close_db
from shared.models import Track, UserLibrary, utcnow
from bot.services.channels import init_channel_service
from bot.services.ingestion.pipeline import _find_existing_track
from bot.services.tracks.healing import (
    check_telegram_file_alive,
    heal_dead_track,
    queue_channel_forwards_for_track,
    relink_track_references,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("heal_legacy_tracks")

LEGACY_CUTOFF = datetime(2026, 3, 1, 0, 0, 0)


async def run_audit(
    *,
    dry_run: bool = False,
    user_id: Optional[int] = None,
    all_dates: bool = False,
    include_channel_scoped: bool = False,
    limit: Optional[int] = None,
) -> dict:
    stats = {
        "checked": 0,
        "alive": 0,
        "transient": 0,
        "refreshed_from_channel": 0,
        "relinked_to_existing": 0,
        "marked_unavailable": 0,
    }

    async with get_session() as session:
        stmt = select(Track).where(Track.is_unavailable == False)
        if not all_dates:
            stmt = stmt.where(
                or_(
                    Track.created_at < LEGACY_CUTOFF,
                    ~Track.file_id.like("CQACAgIAAxkDAAI%"),
                )
            )
        if not include_channel_scoped:
            stmt = stmt.where(~Track.file_id.like("CQACAgIAAx0C%"))
        if user_id is not None:
            stmt = stmt.join(UserLibrary, UserLibrary.track_id == Track.id).where(UserLibrary.user_id == user_id)
        stmt = stmt.order_by(Track.id.asc())
        if limit:
            stmt = stmt.limit(limit)

        tracks = (await session.execute(stmt)).unique().scalars().all()
        logger.info(
            f"[Audit] Found {len(tracks)} candidate tracks "
            f"(dry_run={dry_run}, user_id={user_id}, include_channel_scoped={include_channel_scoped})"
        )

        from api.routers.player import refresh_file_id_from_channel

        for idx, track in enumerate(tracks, start=1):
            if idx % 100 == 1:
                free_mb = shutil.disk_usage(".").free // (1024 * 1024)
                if free_mb < 512:
                    logger.error(f"[Audit] Aborting early: low disk space ({free_mb} MB free)")
                    break

            stats["checked"] += 1

            # For known legacy-bot PM file_ids, try channel refresh BEFORE getFile to avoid downloading MP3s to local Bot API cache
            if not dry_run and track.file_id and track.file_id.startswith("CQACAgIAAxkBAAI"):
                new_fid, _err, _title = await refresh_file_id_from_channel(track.id, session)
                if new_fid:
                    stats["refreshed_from_channel"] += 1
                    if stats["refreshed_from_channel"] % 25 == 0:
                        logger.info(f"[Audit] Progress {idx}/{len(tracks)}: refreshed={stats['refreshed_from_channel']}")
                    continue

            status = await check_telegram_file_alive(track.file_id)
            if status == "alive":
                stats["alive"] += 1
                continue
            if status == "transient":
                stats["transient"] += 1
                continue

            # Confirmed dead via getFile; 1) Try channel/community refresh
            if not dry_run and not (track.file_id and track.file_id.startswith("CQACAgIAAxkBAAI")):
                new_fid, _err, _title = await refresh_file_id_from_channel(track.id, session)
                if new_fid:
                    stats["refreshed_from_channel"] += 1
                    if stats["refreshed_from_channel"] % 25 == 0:
                        logger.info(f"[Audit] Progress {idx}/{len(tracks)}: refreshed={stats['refreshed_from_channel']}")
                    continue

            # 2) Check if another live streamable duplicate exists in DB
            live_dup = None
            if track.title and track.artist:
                cand = await _find_existing_track(
                    track.title,
                    track.artist,
                    track.duration,
                    session=session,
                    allow_chunk=False,
                    require_streamable=True,
                )
                if cand and cand.id != track.id:
                    cand_status = await check_telegram_file_alive(cand.file_id)
                    if cand_status == "alive":
                        live_dup = cand

            if live_dup:
                stats["relinked_to_existing"] += 1
                logger.info(
                    f"[Audit] {'[DRY] Would relink' if dry_run else 'Relinking'} dead track {track.id} "
                    f"({track.artist} - {track.title}) -> live {live_dup.id}"
                )
                if not dry_run:
                    relink_info = await relink_track_references(session, track.id, live_dup.id)
                    await session.commit()
                    await queue_channel_forwards_for_track(
                        session, live_dup.id, relink_info["affected_user_ids"] or None
                    )
                continue

            # 3) Confirmed dead & unrecoverable -> mark is_unavailable = True
            stats["marked_unavailable"] += 1
            if not dry_run:
                track.is_unavailable = True
                track.updated_at = utcnow()
                if stats["marked_unavailable"] % 50 == 0:
                    await session.commit()

        if not dry_run:
            await session.commit()

    logger.info(f"[Audit] Completed: {stats}")
    return stats


async def run_redownload(
    *,
    dry_run: bool = False,
    user_id: Optional[int] = None,
    limit: Optional[int] = None,
    delay: float = 1.2,
) -> dict:
    stats = {
        "candidates": 0,
        "refreshed": 0,
        "redownloaded": 0,
        "relinked": 0,
        "skipped_no_metadata": 0,
        "failed": 0,
    }

    settings = get_settings()
    async with get_session() as session:
        stmt = (
            select(Track.id)
            .join(UserLibrary, UserLibrary.track_id == Track.id)
            .where(Track.is_unavailable == True)
        )
        if user_id is not None:
            stmt = stmt.where(UserLibrary.user_id == user_id)
        stmt = stmt.distinct().order_by(Track.id.asc())
        if limit:
            stmt = stmt.limit(limit)

        track_ids = (await session.execute(stmt)).scalars().all()
        stats["candidates"] = len(track_ids)
        logger.info(f"[Redownload] Found {len(track_ids)} unavailable library tracks (dry_run={dry_run}, user_id={user_id})")

        if dry_run or not track_ids:
            for tid in track_ids[:20]:
                t = await session.get(Track, tid)
                if t:
                    logger.info(f"[Redownload][DRY] track {t.id}: {t.artist} - {t.title} ({t.duration}s)")
            return stats

    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is required for redownload phase")

    bot_session = (
        AiohttpSession(api=TelegramAPIServer.from_base(settings.telegram_api_url))
        if settings.telegram_api_url
        else AiohttpSession()
    )
    bot = Bot(token=settings.bot_token, session=bot_session)
    ch_svc = init_channel_service(bot)
    await ch_svc.start_queue_worker()

    try:
        for idx, tid in enumerate(track_ids, start=1):
            async with get_session() as session:
                t = await session.get(Track, tid)
                if not t or not t.is_unavailable:
                    continue
                target_chat = settings.scanner_buffer_chat_id or user_id or t.uploader_id
                healed, reason = await heal_dead_track(
                    session=session,
                    bot=bot,
                    track_id=tid,
                    target_chat_id=target_chat,
                    try_channel_refresh=True,
                    queue_channel_forward=True,
                )
                if reason == "refreshed_from_channel":
                    stats["refreshed"] += 1
                elif reason == "redownloaded":
                    stats["redownloaded"] += 1
                elif reason == "relinked_to_unique":
                    stats["relinked"] += 1
                elif reason == "skipped_no_metadata":
                    stats["skipped_no_metadata"] += 1
                else:
                    stats["failed"] += 1

                logger.info(
                    f"[Redownload] [{idx}/{len(track_ids)}] track={tid} -> {reason} "
                    f"(ok={stats['redownloaded'] + stats['relinked'] + stats['refreshed']}, fail={stats['failed']})"
                )

            if delay > 0 and idx < len(track_ids):
                await asyncio.sleep(delay)

        # Wait for channel forward queue to drain (plus buffer for the final popped item's 3s send)
        wait_loops = 0
        while ch_svc.get_queue_size() > 0 and wait_loops < 600:
            await asyncio.sleep(1.0)
            wait_loops += 1
        await asyncio.sleep(5.0)
    finally:
        await ch_svc.stop_queue_worker()
        await bot.session.close()

    logger.info(f"[Redownload] Completed: {stats}")
    return stats


async def async_main():
    parser = argparse.ArgumentParser(description="Audit and heal legacy dead Telegram file_ids")
    parser.add_argument("--phase", choices=["audit", "redownload", "all"], default="audit")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--user-id", type=int, default=None)
    parser.add_argument("--all-dates", action="store_true")
    parser.add_argument("--include-channel-scoped", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--delay", type=float, default=1.2)
    args = parser.parse_args()

    await init_db()
    try:
        if args.phase in ("audit", "all"):
            await run_audit(
                dry_run=args.dry_run,
                user_id=args.user_id,
                all_dates=args.all_dates,
                include_channel_scoped=args.include_channel_scoped,
                limit=args.limit,
            )
        if args.phase in ("redownload", "all"):
            await run_redownload(
                dry_run=args.dry_run,
                user_id=args.user_id,
                limit=args.limit,
                delay=args.delay,
            )
    finally:
        try:
            from api.routers.player import close_http_session
            await close_http_session()
        except Exception:
            pass
        await close_db()


if __name__ == "__main__":
    asyncio.run(async_main())
