"""
TG Player - Audio Audit Service
Scans a user's library using Shazam audio recognition to detect tracks
whose actual audio does not match their stored artist/title metadata.
"""
import asyncio
import json
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiohttp
from aiogram.types import FSInputFile
from sqlalchemy import select, update

from shared.bot_factory import create_bot
from shared.database import get_session
from shared.matching import fuzzy_match_artist, fuzzy_match_title, normalize_artist, normalize_title
from shared.models import EnrichmentStatus, ForwardSourceType, LibrarySource, Track, UserLibrary, utcnow

logger = logging.getLogger(__name__)


def classify_shazam_match(db_title: str, db_artist: str, shazam_track: Optional[dict]) -> dict:
    """Compare Shazam recognition result against stored track metadata."""
    if not shazam_track:
        return {
            "status": "unrecognized",
            "shazam_title": None,
            "shazam_artist": None,
            "title_score": None,
            "artist_score": None,
        }

    sh_title = (shazam_track.get("title") or "").strip()
    sh_artist = (shazam_track.get("subtitle") or "").strip()
    if not sh_title:
        return {
            "status": "unrecognized",
            "shazam_title": None,
            "shazam_artist": None,
            "title_score": None,
            "artist_score": None,
        }

    t_score = round(fuzzy_match_title(db_title or "", sh_title), 3)
    a_score = round(fuzzy_match_artist(db_artist or "", sh_artist), 3) if sh_artist else 0.0

    norm_db = normalize_title(db_title or "")
    norm_sh = normalize_title(sh_title)
    substring_match = bool(norm_db and norm_sh and (norm_db in norm_sh or norm_sh in norm_db))

    is_match = t_score >= 0.55 or substring_match or (a_score >= 0.70 and t_score >= 0.40)
    return {
        "status": "match" if is_match else "mismatch",
        "shazam_title": sh_title,
        "shazam_artist": sh_artist,
        "title_score": t_score,
        "artist_score": a_score,
    }


class AudioAuditService:
    """Manages per-user background audio audit jobs and remediation actions."""

    def __init__(self) -> None:
        self._tasks: Dict[int, asyncio.Task] = {}
        self._states: Dict[int, Dict[str, Any]] = {}

    def _state_path(self, user_id: int) -> Path:
        return Path(tempfile.gettempdir()) / f"audio_audit_{user_id}.json"

    def _default_state(self) -> Dict[str, Any]:
        return {
            "status": "idle",
            "include_all": False,
            "total": 0,
            "processed": 0,
            "matched": 0,
            "unrecognized": 0,
            "errors": 0,
            "error_message": None,
            "started_at": None,
            "finished_at": None,
            "ignored_track_ids": [],
            "scanned_track_ids": [],
            "mismatches": [],
        }

    def _load_state(self, user_id: int) -> Dict[str, Any]:
        if user_id in self._states:
            return self._states[user_id]
        path = self._state_path(user_id)
        state = self._default_state()
        if path.exists():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    state.update(loaded)
                    if state.get("status") == "running" and user_id not in self._tasks:
                        state["status"] = "cancelled"
            except Exception as exc:
                logger.warning(f"[AudioAudit] Failed to load state for user {user_id}: {exc}")
        self._states[user_id] = state
        return state

    def _save_state(self, user_id: int) -> None:
        state = self._states.get(user_id)
        if not state:
            return
        try:
            path = self._state_path(user_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            logger.warning(f"[AudioAudit] Failed to save state for user {user_id}: {exc}")

    def get_status(self, user_id: int) -> Dict[str, Any]:
        state = self._load_state(user_id)
        task = self._tasks.get(user_id)
        if task and task.done():
            self._tasks.pop(user_id, None)
        return {
            "status": state["status"],
            "include_all": bool(state.get("include_all")),
            "total": state["total"],
            "processed": state["processed"],
            "matched": state["matched"],
            "unrecognized": state["unrecognized"],
            "errors": state["errors"],
            "error_message": state.get("error_message"),
            "ignored_count": len(state.get("ignored_track_ids") or []),
            "mismatches": list(state.get("mismatches") or []),
        }

    async def start_scan(
        self,
        user_id: int,
        include_all: bool = False,
        rescan: bool = False,
    ) -> Dict[str, Any]:
        existing_task = self._tasks.get(user_id)
        if existing_task and not existing_task.done():
            return self.get_status(user_id)

        state = self._load_state(user_id)
        ignored_ids = list(state.get("ignored_track_ids") or [])

        if rescan or state.get("include_all") != include_all or state.get("status") in ("completed", "error", "cancelled"):
            state.update({
                "status": "running",
                "include_all": include_all,
                "total": 0,
                "processed": 0,
                "matched": 0,
                "unrecognized": 0,
                "errors": 0,
                "error_message": None,
                "started_at": time.time(),
                "finished_at": None,
                "ignored_track_ids": ignored_ids,
                "scanned_track_ids": [],
                "mismatches": [],
            })
        else:
            state["status"] = "running"
            state["error_message"] = None

        self._save_state(user_id)
        task = asyncio.create_task(self._run_scan_loop(user_id, include_all))
        self._tasks[user_id] = task
        return self.get_status(user_id)

    async def stop_scan(self, user_id: int) -> Dict[str, Any]:
        task = self._tasks.pop(user_id, None)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        state = self._load_state(user_id)
        if state["status"] == "running":
            state["status"] = "cancelled"
            state["finished_at"] = time.time()
            self._save_state(user_id)
        return self.get_status(user_id)

    def ignore_track(self, user_id: int, track_id: int) -> Dict[str, Any]:
        state = self._load_state(user_id)
        ignored = set(state.get("ignored_track_ids") or [])
        ignored.add(track_id)
        state["ignored_track_ids"] = sorted(ignored)
        state["mismatches"] = [m for m in (state.get("mismatches") or []) if m.get("track_id") != track_id]
        self._save_state(user_id)
        return self.get_status(user_id)

    def remove_mismatch(self, user_id: int, track_id: int) -> Dict[str, Any]:
        state = self._load_state(user_id)
        state["mismatches"] = [m for m in (state.get("mismatches") or []) if m.get("track_id") != track_id]
        self._save_state(user_id)
        return self.get_status(user_id)

    async def redownload_track(self, user_id: int, track_id: int) -> Dict[str, Any]:
        """Resolve and download fresh audio for a mismatched track and update its Telegram file."""
        from bot.services.ingestion.audio_resolver import audio_resolver
        from bot.services.ingestion.base import TrackMetadata

        async with get_session() as db:
            row = (
                await db.execute(
                    select(Track, UserLibrary)
                    .join(UserLibrary, UserLibrary.track_id == Track.id)
                    .where(UserLibrary.user_id == user_id, Track.id == track_id)
                )
            ).first()
            if not row:
                raise ValueError("Трек не найден в вашей медиатеке")
            track, _ = row
            target_meta = TrackMetadata(
                provider_name="audio_audit",
                url="",
                title=track.title,
                artist=track.artist,
                duration=track.duration,
            )

        bot = create_bot()
        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                downloaded = await audio_resolver.resolve_and_download(target_meta, tmp_dir)
                audio_file = FSInputFile(downloaded.audio_path, filename=f"{track.artist} - {track.title}.mp3")
                thumb_file = (
                    FSInputFile(downloaded.cover_path)
                    if downloaded.cover_path and os.path.exists(downloaded.cover_path)
                    else None
                )
                sent = await bot.send_audio(
                    chat_id=user_id,
                    audio=audio_file,
                    title=track.title,
                    performer=track.artist,
                    duration=downloaded.metadata.duration,
                    thumbnail=thumb_file,
                )
                if not sent.audio:
                    raise RuntimeError("Telegram не вернул объект аудио после загрузки")

                async with get_session() as db:
                    await db.execute(
                        update(Track)
                        .where(Track.id == track_id)
                        .values(
                            file_id=sent.audio.file_id,
                            file_unique_id=sent.audio.file_unique_id,
                            file_size=sent.audio.file_size or downloaded.file_size,
                            duration=sent.audio.duration or downloaded.metadata.duration,
                        )
                    )
                    await db.commit()
        finally:
            await bot.session.close()

        self.remove_mismatch(user_id, track_id)
        return {"ok": True, "track_id": track_id}

    async def rename_and_download_desired(
        self,
        user_id: int,
        track_id: int,
        download_desired: bool = True,
    ) -> Dict[str, Any]:
        """Rename existing track in DB & channels to Shazam's actual title/artist, and optionally download the desired track."""
        from bot.services.channels import get_channel_service
        from bot.services.ingestion.audio_resolver import audio_resolver
        from bot.services.ingestion.base import TrackMetadata
        from bot.services.tracks import track_service

        state = self._load_state(user_id)
        mismatch = next((m for m in (state.get("mismatches") or []) if m.get("track_id") == track_id), None)
        if not mismatch or not mismatch.get("shazam_title"):
            raise ValueError("Информация Shazam для этого трека не найдена")

        new_title = mismatch["shazam_title"].strip()
        new_artist = (mismatch.get("shazam_artist") or "Unknown Artist").strip()

        async with get_session() as db:
            row = (
                await db.execute(
                    select(Track, UserLibrary)
                    .join(UserLibrary, UserLibrary.track_id == Track.id)
                    .where(UserLibrary.user_id == user_id, Track.id == track_id)
                )
            ).first()
            if not row:
                raise ValueError("Трек не найден в вашей медиатеке")
            track, _ = row
            old_title = track.title
            old_artist = track.artist
            old_duration = track.duration

            await db.execute(
                update(Track)
                .where(Track.id == track_id)
                .values(
                    title=new_title,
                    artist=new_artist,
                    normalized_artist=normalize_artist(new_artist),
                    file_name=f"{new_artist} - {new_title}.mp3",
                    enrichment_status=EnrichmentStatus.PENDING,
                    updated_at=utcnow(),
                )
            )
            await db.commit()

        try:
            ch_svc = get_channel_service()
            await ch_svc.update_channel_message(track_id)
        except Exception as exc:
            logger.debug(f"[AudioAudit] Channel caption update failed for track {track_id}: {exc}")

        new_track_id = None
        if download_desired:
            target_meta = TrackMetadata(
                provider_name="audio_audit",
                url="",
                title=old_title,
                artist=old_artist,
                duration=old_duration,
            )
            bot = create_bot()
            try:
                with tempfile.TemporaryDirectory() as tmp_dir:
                    downloaded = await audio_resolver.resolve_and_download(target_meta, tmp_dir)
                    audio_file = FSInputFile(downloaded.audio_path, filename=f"{old_artist} - {old_title}.mp3")
                    thumb_file = (
                        FSInputFile(downloaded.cover_path)
                        if downloaded.cover_path and os.path.exists(downloaded.cover_path)
                        else None
                    )
                    sent = await bot.send_audio(
                        chat_id=user_id,
                        audio=audio_file,
                        title=old_title,
                        performer=old_artist,
                        duration=downloaded.metadata.duration,
                        thumbnail=thumb_file,
                    )
                    if not sent.audio:
                        raise RuntimeError("Telegram не вернул объект аудио после загрузки")

                    save_result = await track_service.save_track(
                        user_id=user_id,
                        file_id=sent.audio.file_id,
                        file_unique_id=sent.audio.file_unique_id,
                        title=old_title,
                        artist=old_artist,
                        duration=sent.audio.duration or downloaded.metadata.duration,
                        file_size=sent.audio.file_size or downloaded.file_size,
                        mime_type=sent.audio.mime_type or "audio/mpeg",
                        file_name=f"{old_artist} - {old_title}.mp3",
                        forward_source_type=ForwardSourceType.BOT,
                        forward_source_name="audio_audit",
                        library_source=LibrarySource.UPLOADED,
                        enrich=True,
                        cover_url=downloaded.metadata.cover_url,
                    )
                    new_track_id = save_result.track_id
            finally:
                await bot.session.close()

        self.remove_mismatch(user_id, track_id)
        return {
            "ok": True,
            "renamed_track_id": track_id,
            "new_title": new_title,
            "new_artist": new_artist,
            "new_track_id": new_track_id,
        }

    async def _run_scan_loop(self, user_id: int, include_all: bool) -> None:
        state = self._load_state(user_id)
        bot = None
        try:
            from shazamio import Shazam

            async with get_session() as db:
                query = (
                    select(Track)
                    .join(UserLibrary, UserLibrary.track_id == Track.id)
                    .where(UserLibrary.user_id == user_id, Track.is_chunk == False)  # noqa: E712
                )
                if not include_all:
                    query = query.where(Track.forward_source_type == ForwardSourceType.BOT)
                query = query.order_by(Track.id.desc())
                tracks = list((await db.execute(query)).scalars().all())

            ignored_set = set(state.get("ignored_track_ids") or [])
            scanned_set = set(state.get("scanned_track_ids") or [])
            pending = [t for t in tracks if t.id not in ignored_set and t.id not in scanned_set]

            state["total"] = len(tracks) - len([t for t in tracks if t.id in ignored_set])
            self._save_state(user_id)

            if not pending:
                state["status"] = "completed"
                state["finished_at"] = time.time()
                self._save_state(user_id)
                return

            bot = create_bot()
            shazam = Shazam()
            base_url = bot.session.api.base.split("/bot{token}")[0]

            async with aiohttp.ClientSession() as sess:
                for track in pending:
                    try:
                        tg_file = await bot.get_file(track.file_id)
                        file_url = f"{base_url}/file/bot{bot.token}/{tg_file.file_path}"
                        async with sess.get(file_url, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                            if resp.status != 200:
                                raise RuntimeError(f"HTTP {resp.status}")
                            data = await resp.read()

                        res = None
                        for attempt in range(1, 4):
                            try:
                                res = await shazam.recognize(data)
                                break
                            except Exception as exc:
                                if attempt == 3:
                                    raise exc
                                await asyncio.sleep(2.0 * attempt)

                        info = classify_shazam_match(track.title, track.artist, (res or {}).get("track"))
                        if info["status"] == "match":
                            state["matched"] += 1
                        elif info["status"] == "mismatch":
                            state["mismatches"].append({
                                "track_id": track.id,
                                "title": track.title,
                                "artist": track.artist,
                                "duration": track.duration,
                                "file_id": track.file_id,
                                "shazam_title": info["shazam_title"],
                                "shazam_artist": info["shazam_artist"],
                                "title_score": info["title_score"],
                                "artist_score": info["artist_score"],
                            })
                        else:
                            state["unrecognized"] += 1
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        state["errors"] += 1
                        logger.debug(f"[AudioAudit] Error scanning track {track.id}: {exc}")

                    state["processed"] += 1
                    scanned_set.add(track.id)
                    state["scanned_track_ids"] = list(scanned_set)
                    if state["processed"] % 5 == 0 or state["processed"] >= state["total"]:
                        self._save_state(user_id)

                    await asyncio.sleep(1.2)

            state["status"] = "completed"
            state["finished_at"] = time.time()
            self._save_state(user_id)
        except asyncio.CancelledError:
            state["status"] = "cancelled"
            state["finished_at"] = time.time()
            self._save_state(user_id)
            raise
        except Exception as exc:
            logger.exception(f"[AudioAudit] Scan failed for user {user_id}: {exc}")
            state["status"] = "error"
            state["error_message"] = str(exc)
            state["finished_at"] = time.time()
            self._save_state(user_id)
        finally:
            if bot:
                await bot.session.close()
            self._tasks.pop(user_id, None)


audio_audit_service = AudioAuditService()
