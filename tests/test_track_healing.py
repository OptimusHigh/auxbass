"""
Unit tests for global track healing, reference relinking, and file_id verification.
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from shared.models import (
    Album,
    AlbumTrack,
    Base,
    ChannelMessage,
    ChannelMessageStatus,
    Community,
    CommunityPost,
    CommunityPostTrack,
    Playlist,
    PlaylistTrack,
    SourceCollection,
    SourceCollectionTrack,
    ForwardSourceType,
    Track,
    User,
    UserChannel,
    UserLibrary,
)


@pytest.mark.asyncio
async def test_relink_track_references_merges_and_avoids_unique_violations():
    from bot.services.tracks.healing import relink_track_references

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async_session = async_sessionmaker(engine, expire_on_commit=False)

    t_old = datetime(2026, 1, 25, 10, 0, 0)
    t_new = datetime(2026, 12, 30, 10, 0, 0)

    async with async_session() as s:
        u1 = User(id=1, username="u1")
        u2 = User(id=2, username="u2")
        s.add_all([u1, u2])
        await s.flush()

        dead = Track(id=10, file_id="dead_fid", file_unique_id="u_dead", title="Song", artist="Art", uploader_id=1, is_unavailable=False)
        live = Track(id=20, file_id="live_fid", file_unique_id="u_live", title="Song", artist="Art", uploader_id=2, is_unavailable=False)
        s.add_all([dead, live])
        await s.flush()

        # u1 has BOTH dead (older, liked, 3 plays) and live (newer, unliked, 1 play) -> must merge cleanly
        s.add(UserLibrary(user_id=1, track_id=10, is_liked=True, liked_at=t_old, play_count=3, added_at=t_old))
        s.add(UserLibrary(user_id=1, track_id=20, is_liked=False, play_count=1, added_at=t_new))
        # u2 has ONLY dead -> must relink to live keeping added_at
        s.add(UserLibrary(user_id=2, track_id=10, is_liked=False, play_count=2, added_at=t_old))

        pl = Playlist(id=1, owner_id=1, name="PL")
        alb = Album(id=1, name="Alb", artist="Art", normalized_name="alb", normalized_artist="art")
        sc = SourceCollection(id=1, owner_id=1, source_type=ForwardSourceType.BOT, source_id=99, source_name="Bot")
        comm = Community(id=1, tg_chat_id=-100999, owner_id=1, title="Comm", slug="comm")
        s.add_all([pl, alb, sc, comm])
        await s.flush()

        post = CommunityPost(id=1, community_id=1, tg_message_id=55)
        ch = UserChannel(id=1, user_id=1, channel_id=-100111, channel_title="Ch", is_active=True, auto_forward=True)
        s.add_all([post, ch])
        await s.flush()

        # Playlist has both dead & live -> duplicate dead deleted
        s.add_all([
            PlaylistTrack(playlist_id=1, track_id=10, position=1),
            PlaylistTrack(playlist_id=1, track_id=20, position=2),
            AlbumTrack(album_id=1, track_id=10, track_number=4),
            SourceCollectionTrack(collection_id=1, track_id=10),
            CommunityPostTrack(post_id=1, track_id=10, position=0),
            ChannelMessage(channel_id=1, track_id=10, status=ChannelMessageStatus.FAILED, last_error="wrong file identifier"),
        ])
        await s.commit()

        info = await relink_track_references(s, dead_track_id=10, live_track_id=20)
        await s.commit()

        assert info["affected_user_ids"] == [1, 2]
        assert info["merged_library"] == 1
        assert info["relinked_library"] == 1

        u1_libs = (await s.execute(select(UserLibrary).where(UserLibrary.user_id == 1))).scalars().all()
        assert len(u1_libs) == 1
        assert u1_libs[0].track_id == 20
        assert u1_libs[0].is_liked is True
        assert u1_libs[0].play_count == 4
        assert u1_libs[0].added_at == t_old

        u2_libs = (await s.execute(select(UserLibrary).where(UserLibrary.user_id == 2))).scalars().all()
        assert len(u2_libs) == 1
        assert u2_libs[0].track_id == 20

        pts = (await s.execute(select(PlaylistTrack).where(PlaylistTrack.playlist_id == 1))).scalars().all()
        assert [p.track_id for p in pts] == [20]

        ats = (await s.execute(select(AlbumTrack).where(AlbumTrack.album_id == 1))).scalars().all()
        assert len(ats) == 1 and ats[0].track_id == 20 and ats[0].track_number == 4

        scts = (await s.execute(select(SourceCollectionTrack).where(SourceCollectionTrack.collection_id == 1))).scalars().all()
        assert [x.track_id for x in scts] == [20]

        cpts = (await s.execute(select(CommunityPostTrack).where(CommunityPostTrack.post_id == 1))).scalars().all()
        assert [x.track_id for x in cpts] == [20]

        cms = (await s.execute(select(ChannelMessage).where(ChannelMessage.track_id == 10))).scalars().all()
        assert cms == []

        dead_db = await s.get(Track, 10)
        assert dead_db.is_unavailable is True

    await engine.dispose()


@pytest.mark.asyncio
async def test_heal_dead_track_inplace_and_unique_collision(monkeypatch, tmp_path):
    from bot.services.ingestion.base import DownloadedAudio, TrackMetadata
    from bot.services.tracks import healing as heal_mod
    from bot.services.ingestion import audio_resolver as ar_mod
    import api.routers.player as player_mod

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async_session = async_sessionmaker(engine, expire_on_commit=False)

    async def _no_refresh(track_id, db):
        return None, None, None

    monkeypatch.setattr(player_mod, "refresh_file_id_from_channel", _no_refresh)

    async def _fake_resolve(meta, temp_dir, **kwargs):
        p = tmp_path / f"{meta.title}.mp3"
        p.write_bytes(b"ID3" + b"\x00" * 256)
        return DownloadedAudio(
            audio_path=str(p),
            cover_path=None,
            metadata=TrackMetadata(provider_name="system", url="", title=meta.title, artist=meta.artist, duration=150),
            file_size=259,
            mime_type="audio/mpeg",
        )

    monkeypatch.setattr(ar_mod.audio_resolver, "resolve_and_download", _fake_resolve)

    # Bot returns distinct file_unique_id for track 1, and colliding file_unique_id for track 2 -> 3
    bot = MagicMock()
    call_idx = {"n": 0}

    async def _fake_send_audio(chat_id, audio, **kwargs):
        call_idx["n"] += 1
        msg = MagicMock()
        msg.audio = MagicMock()
        if call_idx["n"] == 1:
            msg.audio.file_id = "new_fid_1"
            msg.audio.file_unique_id = "new_uid_1"
        else:
            msg.audio.file_id = "new_fid_3"
            msg.audio.file_unique_id = "existing_uid_3"
        msg.audio.duration = 150
        msg.audio.file_size = 259
        msg.audio.mime_type = "audio/mpeg"
        return msg

    bot.send_audio = AsyncMock(side_effect=_fake_send_audio)

    async with async_session() as s:
        s.add(User(id=50, username="u50"))
        s.add(Track(id=1, file_id="old1", file_unique_id="uold1", title="First", artist="Art1", duration=150, mime_type="audio/x-flac", uploader_id=50, is_unavailable=True))
        s.add(Track(id=2, file_id="old2", file_unique_id="uold2", title="Second", artist="Art2", duration=150, mime_type="audio/x-flac", uploader_id=50, is_unavailable=True))
        s.add(Track(id=3, file_id="live3", file_unique_id="existing_uid_3", title="Second", artist="Art2", duration=150, mime_type="audio/mpeg", uploader_id=50, is_unavailable=False))
        s.add(UserLibrary(user_id=50, track_id=1))
        s.add(UserLibrary(user_id=50, track_id=2))
        await s.commit()

        # 1. In-place heal updates mime_type, file_id, and clears is_unavailable
        t1, r1 = await heal_mod.heal_dead_track(s, bot, 1, target_chat_id=50, queue_channel_forward=False)
        assert r1 == "redownloaded"
        assert t1.id == 1
        assert t1.file_id == "new_fid_1"
        assert t1.mime_type == "audio/mpeg"
        assert t1.is_unavailable is False

        # 2. Collision heal relinks track 2 -> existing track 3 without IntegrityError
        t2, r2 = await heal_mod.heal_dead_track(s, bot, 2, target_chat_id=50, queue_channel_forward=False)
        assert r2 == "relinked_to_unique"
        assert t2.id == 3
        assert t2.is_unavailable is False
        dead2 = await s.get(Track, 2)
        assert dead2.is_unavailable is True
        libs = (await s.execute(select(UserLibrary).where(UserLibrary.user_id == 50))).scalars().all()
        assert sorted(l.track_id for l in libs) == [1, 3]

    await engine.dispose()
