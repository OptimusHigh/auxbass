"""
TG Player - Ingestion Job Manager
Tracks status and progress of asynchronous background import jobs,
with database persistence so interrupted jobs automatically resume after server restarts.
"""
import json
import uuid
import asyncio
import logging
from datetime import datetime, timezone
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict, Any

from sqlalchemy import select, desc, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer

from shared.database import get_session
from shared.models import IngestionJobRecord, User, utcnow

logger = logging.getLogger(__name__)


class JobStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


def _to_json_safe(val: Any) -> Any:
    if val is None:
        return None
    try:
        return json.loads(json.dumps(val, default=str))
    except Exception:
        return None


@dataclass
class IngestionJob:
    """Represents a background audio import job."""
    id: str
    user_id: int
    url: str
    provider_name: str
    entity_type: str
    title: str
    author: Optional[str] = None
    cover_url: Optional[str] = None
    total_tracks: int = 1
    processed_tracks: int = 0
    skipped_tracks: int = 0
    failed_tracks: int = 0
    current_track_title: Optional[str] = None
    current_step: Optional[str] = None
    download_percent: Optional[int] = None
    status: JobStatus = JobStatus.PENDING
    error_message: Optional[str] = None
    playlist_id: Optional[int] = None
    album_id: Optional[int] = None
    imported_track_ids: List[int] = field(default_factory=list)
    uploaded_chat_id: Optional[int] = None
    uploaded_message_id: Optional[int] = None
    selected_urls: Optional[List[str]] = None
    custom_tracks: Optional[List[Dict[str, Any]]] = None
    raw_data: Optional[Dict[str, Any]] = None
    duplicate_action: str = "reuse"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def progress_percent(self) -> int:
        if self.total_tracks <= 0:
            return 100 if self.status == JobStatus.COMPLETED else 0
        return min(100, int((self.processed_tracks / self.total_tracks) * 100))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "url": self.url,
            "provider_name": self.provider_name,
            "entity_type": self.entity_type,
            "title": self.title,
            "author": self.author,
            "cover_url": self.cover_url,
            "total_tracks": self.total_tracks,
            "processed_tracks": self.processed_tracks,
            "skipped_tracks": self.skipped_tracks,
            "failed_tracks": self.failed_tracks,
            "current_track_title": self.current_track_title,
            "current_step": self.current_step,
            "download_percent": self.download_percent,
            "status": self.status.value,
            "progress_percent": self.progress_percent,
            "error_message": self.error_message,
            "playlist_id": self.playlist_id,
            "album_id": self.album_id,
            "imported_track_ids": self.imported_track_ids,
            "selected_urls": self.selected_urls,
            "duplicate_action": self.duplicate_action,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_record(cls, rec: IngestionJobRecord, *, summary_only: bool = False) -> "IngestionJob":
        try:
            st = JobStatus(rec.status)
        except ValueError:
            st = JobStatus.PENDING
        created = rec.created_at.replace(tzinfo=timezone.utc) if rec.created_at and rec.created_at.tzinfo is None else (rec.created_at or datetime.now(timezone.utc))
        updated = rec.updated_at.replace(tzinfo=timezone.utc) if rec.updated_at and rec.updated_at.tzinfo is None else (rec.updated_at or datetime.now(timezone.utc))
        raw_selected = None if summary_only else rec.__dict__.get("selected_urls")
        raw_custom = None if summary_only else rec.__dict__.get("custom_tracks")
        raw_payload = None if summary_only else rec.__dict__.get("raw_data")
        return cls(
            id=rec.id,
            user_id=rec.user_id,
            url=rec.url,
            provider_name=rec.provider_name,
            entity_type=rec.entity_type,
            title=rec.title,
            author=rec.author,
            cover_url=rec.cover_url,
            total_tracks=rec.total_tracks or 1,
            processed_tracks=rec.processed_tracks or 0,
            skipped_tracks=rec.skipped_tracks or 0,
            failed_tracks=rec.failed_tracks or 0,
            current_track_title=rec.current_track_title,
            current_step=rec.current_step,
            download_percent=rec.download_percent,
            status=st,
            error_message=rec.error_message,
            playlist_id=rec.playlist_id,
            album_id=rec.album_id,
            imported_track_ids=list(rec.imported_track_ids or []),
            selected_urls=list(raw_selected) if raw_selected is not None else None,
            custom_tracks=list(raw_custom) if raw_custom is not None else None,
            raw_data=dict(raw_payload) if raw_payload is not None else None,
            duplicate_action=rec.duplicate_action or "reuse",
            created_at=created,
            updated_at=updated,
        )


class IngestionJobManager:
    """Manages active and historical ingestion jobs with DB persistence."""

    def __init__(self, max_history_per_user: int = 20, max_concurrent_downloads: int = 1):
        self._jobs: Dict[str, IngestionJob] = {}
        self._user_jobs: Dict[int, List[str]] = {}
        self._active_tasks: Dict[str, asyncio.Task] = {}
        self._lock = asyncio.Lock()
        self._db_lock = asyncio.Lock()
        self._max_history = max_history_per_user
        # Global semaphore to limit heavy yt-dlp & ffmpeg processes to protect 1-vCPU server
        self._download_semaphore = asyncio.Semaphore(max_concurrent_downloads)

    @property
    def download_semaphore(self) -> asyncio.Semaphore:
        """Global concurrency limiter for heavy audio downloads & transcoding."""
        return self._download_semaphore

    def _register_in_memory(self, job: IngestionJob, *, append: bool = False):
        self._jobs[job.id] = job
        if job.user_id not in self._user_jobs:
            self._user_jobs[job.user_id] = []
        if job.id in self._user_jobs[job.user_id]:
            self._user_jobs[job.user_id].remove(job.id)
        if append:
            self._user_jobs[job.user_id].append(job.id)
        else:
            self._user_jobs[job.user_id].insert(0, job.id)
        if len(self._user_jobs[job.user_id]) > self._max_history:
            old_id = self._user_jobs[job.user_id].pop()
            task = self._active_tasks.get(old_id)
            if not task or task.done():
                self._active_tasks.pop(old_id, None)
                self._jobs.pop(old_id, None)

    async def persist_job(self, job: IngestionJob):
        """Insert or update job snapshot in DB for restart resilience."""
        async with self._db_lock:
            try:
                async with get_session() as session:
                    rec = await session.get(IngestionJobRecord, job.id)
                    if not rec:
                        user = await session.get(User, job.user_id)
                        if not user:
                            try:
                                async with get_session() as u_sess:
                                    u_sess.add(User(id=job.user_id))
                            except IntegrityError:
                                pass

                        rec = IngestionJobRecord(
                            id=job.id,
                            user_id=job.user_id,
                            url=job.url[:1000],
                            provider_name=job.provider_name[:50],
                            entity_type=job.entity_type[:50],
                            title=job.title[:255],
                            author=job.author[:255] if job.author else None,
                            cover_url=job.cover_url[:500] if job.cover_url else None,
                            selected_urls=_to_json_safe(job.selected_urls),
                            custom_tracks=_to_json_safe(job.custom_tracks),
                            raw_data=_to_json_safe(job.raw_data),
                            duplicate_action=(job.duplicate_action or "reuse")[:30],
                            created_at=utcnow(),
                        )
                        session.add(rec)
                    else:
                        rec.title = job.title[:255]
                        rec.author = job.author[:255] if job.author else None
                        rec.cover_url = job.cover_url[:500] if job.cover_url else None
                        if job.custom_tracks is not None:
                            rec.custom_tracks = _to_json_safe(job.custom_tracks)
                        if job.selected_urls is not None:
                            rec.selected_urls = _to_json_safe(job.selected_urls)

                    rec.total_tracks = int(job.total_tracks or 0)
                    rec.processed_tracks = int(job.processed_tracks or 0)
                    rec.skipped_tracks = int(job.skipped_tracks or 0)
                    rec.failed_tracks = int(job.failed_tracks or 0)
                    rec.current_track_title = job.current_track_title[:500] if job.current_track_title else None
                    rec.current_step = job.current_step[:255] if job.current_step else None
                    rec.download_percent = job.download_percent
                    rec.status = job.status.value
                    rec.error_message = job.error_message
                    rec.playlist_id = job.playlist_id
                    rec.album_id = job.album_id
                    rec.imported_track_ids = list(job.imported_track_ids or [])
                    rec.updated_at = utcnow()
            except Exception as e:
                logger.warning(f"[JobManager] Failed to persist job {job.id}: {e}")

    async def create_job(
        self,
        user_id: int,
        url: str,
        provider_name: str,
        entity_type: str,
        title: str,
        total_tracks: int = 1,
        author: Optional[str] = None,
        cover_url: Optional[str] = None,
        selected_urls: Optional[List[str]] = None,
        custom_tracks: Optional[List[Dict[str, Any]]] = None,
        raw_data: Optional[Dict[str, Any]] = None,
        duplicate_action: str = "reuse",
        job_id: Optional[str] = None,
        playlist_id: Optional[int] = None,
    ) -> IngestionJob:
        """Create and register a new pending job (persisted to DB)."""
        job = IngestionJob(
            id=job_id or uuid.uuid4().hex,
            user_id=user_id,
            url=url,
            provider_name=provider_name,
            entity_type=entity_type,
            title=title,
            author=author,
            cover_url=cover_url,
            total_tracks=total_tracks,
            selected_urls=selected_urls,
            custom_tracks=custom_tracks,
            raw_data=raw_data,
            duplicate_action=duplicate_action,
            playlist_id=playlist_id,
        )

        async with self._lock:
            self._register_in_memory(job)

        await self.persist_job(job)
        return job

    def get_job(self, job_id: str) -> Optional[IngestionJob]:
        return self._jobs.get(job_id)

    async def get_job_async(self, job_id: str) -> Optional[IngestionJob]:
        live_task = self._active_tasks.get(job_id)
        if live_task and not live_task.done() and job_id in self._jobs:
            return self._jobs[job_id]
        try:
            async with get_session() as session:
                rec = await session.get(IngestionJobRecord, job_id)
                if rec:
                    job = IngestionJob.from_record(rec)
                    async with self._lock:
                        self._register_in_memory(job)
                    return job
        except Exception as e:
            logger.warning(f"[JobManager] Failed loading job {job_id} from DB: {e}")
        return self._jobs.get(job_id)

    def get_user_jobs(self, user_id: int, limit: int = 10) -> List[IngestionJob]:
        job_ids = self._user_jobs.get(user_id, [])[:limit]
        return [self._jobs[jid] for jid in job_ids if jid in self._jobs]

    async def get_user_jobs_async(self, user_id: int, limit: int = 10) -> List[IngestionJob]:
        try:
            async with get_session() as session:
                rows = await session.execute(
                    select(IngestionJobRecord)
                    .options(
                        defer(IngestionJobRecord.custom_tracks),
                        defer(IngestionJobRecord.raw_data),
                    )
                    .where(IngestionJobRecord.user_id == user_id)
                    .order_by(desc(IngestionJobRecord.created_at))
                    .limit(limit)
                )
                records = rows.scalars().all()
                result: List[IngestionJob] = []
                for rec in records:
                    live_task = self._active_tasks.get(rec.id)
                    live = self._jobs.get(rec.id)
                    if live and live_task and not live_task.done():
                        result.append(live)
                    else:
                        loaded = IngestionJob.from_record(rec, summary_only=True)
                        # Avoid overwriting a full cached record in RAM with a summary-only copy
                        if rec.id not in self._jobs:
                            async with self._lock:
                                self._register_in_memory(loaded, append=True)
                        result.append(loaded)
                return result
        except Exception as e:
            logger.warning(f"[JobManager] Failed loading user jobs from DB: {e}")
            return self.get_user_jobs(user_id, limit=limit)

    async def list_interrupted_jobs(self) -> List[IngestionJob]:
        """Load all jobs left in pending/in_progress state across restarts."""
        try:
            async with get_session() as session:
                rows = await session.execute(
                    select(IngestionJobRecord)
                    .where(
                        IngestionJobRecord.status.in_(
                            [JobStatus.PENDING.value, JobStatus.IN_PROGRESS.value]
                        )
                    )
                    .order_by(IngestionJobRecord.created_at.asc())
                )
                records = rows.scalars().all()
                resumed: List[IngestionJob] = []
                for rec in records:
                    if rec.id in self._active_tasks and not self._active_tasks[rec.id].done():
                        continue
                    job = IngestionJob.from_record(rec)
                    job.current_step = "Возобновление после перезапуска..."
                    job.download_percent = None
                    async with self._lock:
                        self._register_in_memory(job)
                    resumed.append(job)
                return resumed
        except Exception as e:
            logger.error(f"[JobManager] Failed querying interrupted jobs: {e}")
            return []

    def register_task(self, job_id: str, task: asyncio.Task):
        self._active_tasks[job_id] = task

        def _cleanup(_t: asyncio.Task):
            if self._active_tasks.get(job_id) is _t:
                self._active_tasks.pop(job_id, None)

        task.add_done_callback(_cleanup)

    async def cancel_all_active_tasks(self):
        """Cancel and await all running ingestion tasks cleanly during server shutdown."""
        tasks = [t for t in self._active_tasks.values() if not t.done()]
        if not tasks:
            return
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def cancel_job(self, job_id: str) -> bool:
        task = self._active_tasks.get(job_id)
        job = self._jobs.get(job_id)
        if job:
            if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
                return False
            job.status = JobStatus.CANCELLED
            job.updated_at = datetime.now(timezone.utc)
        if task and not task.done():
            task.cancel()
            return True
        return job is not None

    async def cancel_job_async(self, job_id: str) -> bool:
        job = await self.get_job_async(job_id)
        if not job:
            return False
        if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
            return False
        cancelled = self.cancel_job(job_id)
        job.status = JobStatus.CANCELLED
        job.current_step = "Импорт отменён"
        job.download_percent = None
        job.updated_at = datetime.now(timezone.utc)
        await self.persist_job(job)
        return cancelled


# Global singleton instance
job_manager = IngestionJobManager()
