from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.services.ingestion.job_manager import IngestionJobManager, JobStatus
from bot.services.ingestion.pipeline import IngestionPipeline
from shared.models import Base, IngestionJobRecord, User


@pytest.mark.asyncio
async def test_job_manager_persists_and_resumes_interrupted_jobs(tmp_path, monkeypatch):
    db_file = tmp_path / "jobs_test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async_session = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def _test_get_session():
        async with async_session() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    import sys
    import bot.services.ingestion.job_manager  # noqa: F401
    import bot.services.ingestion.pipeline as pl_mod
    jm_mod = sys.modules["bot.services.ingestion.job_manager"]
    monkeypatch.setattr(jm_mod, "get_session", _test_get_session)
    monkeypatch.setattr(pl_mod, "get_session", _test_get_session)

    # 1. Manager A creates a job and simulates progress (2 of 3 tracks processed before restart)
    mgr_a = IngestionJobManager()
    job = await mgr_a.create_job(
        user_id=777,
        url="https://exportify.app",
        provider_name="spotify",
        entity_type="tracks",
        title="Liked CSV",
        total_tracks=3,
        custom_tracks=[
            {"title": "T1", "artist": "A1", "url": "https://open.spotify.com/track/1"},
            {"title": "T2", "artist": "A2", "url": "https://open.spotify.com/track/2"},
            {"title": "T3", "artist": "A3", "url": "https://open.spotify.com/track/3"},
        ],
        duplicate_action="skip",
        job_id="job_resume_1",
    )
    job.status = JobStatus.IN_PROGRESS
    job.processed_tracks = 2
    job.skipped_tracks = 2
    await mgr_a.persist_job(job)

    # Also create a cancelled job to verify it is NOT resumed
    job_c = await mgr_a.create_job(
        user_id=777,
        url="https://exportify.app",
        provider_name="spotify",
        entity_type="tracks",
        title="Cancelled CSV",
        total_tracks=1,
        job_id="job_cancel_1",
    )
    await mgr_a.cancel_job_async(job_c.id)

    # 2. Simulate restart: fresh IngestionJobManager with empty RAM
    mgr_b = IngestionJobManager()
    monkeypatch.setattr(pl_mod, "job_manager", mgr_b)

    assert mgr_b.get_job("job_resume_1") is None
    loaded = await mgr_b.get_job_async("job_resume_1")
    assert loaded is not None
    assert loaded.processed_tracks == 2

    interrupted = await mgr_b.list_interrupted_jobs()
    assert [j.id for j in interrupted] == ["job_resume_1"]

    # 3. Execute resumed job with mocked _find_existing_track verifying indices 0 & 1 are skipped
    seen_titles = []

    async def _fake_find_existing(title, artist, duration=None, **kwargs):
        seen_titles.append(title)
        return MagicMock(id=999, title=title, artist=artist, file_id="f1", file_unique_id="u1", duration=120)

    monkeypatch.setattr(pl_mod, "_find_existing_track", _fake_find_existing)

    bot = MagicMock()
    pipeline = IngestionPipeline(bot)
    await pipeline.execute_job(interrupted[0])

    assert seen_titles == ["T3"]
    assert interrupted[0].status == JobStatus.COMPLETED
    assert interrupted[0].processed_tracks == 3

    # Verify DB record is now COMPLETED and won't be resumed again
    mgr_c = IngestionJobManager()
    assert await mgr_c.list_interrupted_jobs() == []
    user_jobs = await mgr_c.get_user_jobs_async(777, limit=10)
    assert len(user_jobs) == 2
    assert user_jobs[0].id in ("job_resume_1", "job_cancel_1")
    final_rec = await mgr_c.get_job_async("job_resume_1")
    assert final_rec.status == JobStatus.COMPLETED
    assert final_rec.processed_tracks == 3

    await engine.dispose()


@pytest.mark.asyncio
async def test_verify_or_refresh_existing_track_marks_dead_and_refreshes(monkeypatch):
    from contextlib import asynccontextmanager
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from shared.models import Base, Track, User
    import bot.services.ingestion.pipeline as pl_mod
    import api.routers.player as player_mod

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async_session = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def _fake_get_session():
        async with async_session() as s:
            yield s

    monkeypatch.setattr(pl_mod, "get_session", _fake_get_session)

    async with async_session() as s:
        s.add(User(id=101, username="tester"))
        s.add(Track(id=1, file_id="alive_fid", file_unique_id="u1", title="Alive", artist="A", uploader_id=101, is_unavailable=False))
        s.add(Track(id=2, file_id="dead_fid", file_unique_id="u2", title="Dead", artist="B", uploader_id=101, is_unavailable=False))
        s.add(Track(id=3, file_id="stale_fid", file_unique_id="u3", title="Stale", artist="C", uploader_id=101, is_unavailable=False))
        await s.commit()
        t_alive = await s.get(Track, 1)
        t_dead = await s.get(Track, 2)
        t_stale = await s.get(Track, 3)

    async def _fake_get_file_path(fid):
        if fid == "alive_fid":
            return "music/alive.mp3"
        return None

    async def _fake_refresh(track_id, db):
        if track_id == 3:
            rec = await db.get(Track, 3)
            rec.file_id = "refreshed_fid"
            await db.commit()
            return "refreshed_fid", None, "Chan"
        return None, None, None

    monkeypatch.setattr(player_mod, "get_telegram_file_path", _fake_get_file_path)
    monkeypatch.setattr(player_mod, "refresh_file_id_from_channel", _fake_refresh)

    assert await pl_mod._verify_or_refresh_existing_track(t_alive) is True
    assert await pl_mod._verify_or_refresh_existing_track(t_dead) is False
    assert await pl_mod._verify_or_refresh_existing_track(t_stale) is True
    assert t_stale.file_id == "refreshed_fid"

    async with async_session() as s:
        db_dead = await s.get(Track, 2)
        assert db_dead.is_unavailable is True

    await engine.dispose()
