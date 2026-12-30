"""
Tests for channel member handling, channel verification, and unavailable track reconciliation.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock
from api.schemas.common import UserStatusResponse, TelegramUser


def test_user_status_response_schema_with_error():
    user = TelegramUser(id=123, first_name="Test")
    resp = UserStatusResponse(
        user=user,
        has_channel=False,
        can_save=False,
        channel_info=None,
        error="Бот не имеет прав администратора в канале",
    )
    assert resp.has_channel is False
    assert resp.error == "Бот не имеет прав администратора в канале"


def test_user_status_response_schema_active():
    user = TelegramUser(id=123, first_name="Test")
    resp = UserStatusResponse(
        user=user,
        has_channel=True,
        can_save=True,
        channel_info={"channel_id": -10012345, "channel_title": "My Music"},
    )
    assert resp.has_channel is True
    assert resp.error is None
    assert resp.channel_info["channel_title"] == "My Music"


@pytest.mark.asyncio
async def test_reconcile_channel_tracks():
    from bot.services.channels.service import ChannelService
    ch_svc = ChannelService()

    # When user has no active channel, reconcile returns 0
    restored = await ch_svc.reconcile_channel_tracks(99999999)
    assert restored == 0


@pytest.mark.asyncio
async def test_forward_track_refreshes_stale_file_id_or_marks_unavailable(monkeypatch):
    from contextlib import asynccontextmanager
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from aiogram.exceptions import TelegramBadRequest
    from aiogram.methods import SendAudio
    from shared.models import Base, Track, User, UserChannel, ChannelMessage, ChannelMessageStatus
    import bot.services.channels.service as ch_mod
    import api.routers.player as player_mod

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async_session = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def _fake_get_session():
        async with async_session() as s:
            yield s

    monkeypatch.setattr(ch_mod, "get_session", _fake_get_session)

    async with async_session() as s:
        s.add(User(id=101, username="tester"))
        s.add(UserChannel(id=1, user_id=101, channel_id=-100111, channel_title="MyCh", is_active=True, auto_forward=True))
        s.add(Track(id=501, file_id="dead_fid", file_unique_id="u501", title="Dead", artist="Art", uploader_id=101, is_unavailable=False))
        s.add(Track(id=502, file_id="stale_fid", file_unique_id="u502", title="Refreshable", artist="Art", uploader_id=101, is_unavailable=False))
        await s.commit()

    bot = MagicMock()
    sent_msg = MagicMock()
    sent_msg.message_id = 777

    async def _fake_send_audio(chat_id, audio, **kwargs):
        if audio == "fresh_fid":
            return sent_msg
        raise TelegramBadRequest(method=SendAudio(chat_id=chat_id, audio=audio), message="Bad Request: wrong file identifier/HTTP URL specified")

    async def _fake_send_doc(chat_id, document, **kwargs):
        raise TelegramBadRequest(method=SendAudio(chat_id=chat_id, audio=document), message="Bad Request: wrong file identifier/HTTP URL specified")

    bot.send_audio = AsyncMock(side_effect=_fake_send_audio)
    bot.send_document = AsyncMock(side_effect=_fake_send_doc)

    async def _fake_refresh(track_id, db):
        if track_id == 502:
            return "fresh_fid", None, "SourceCh"
        return None, None, None

    monkeypatch.setattr(player_mod, "refresh_file_id_from_channel", _fake_refresh)

    svc = ch_mod.ChannelService()
    # 1. Dead track cannot be refreshed -> marked is_unavailable=True, ChannelMessage=FAILED
    ok_dead = await svc._forward_track_immediately(101, 501, bot=bot)
    assert ok_dead is False

    # 2. Refreshable track gets fresh_fid and succeeds -> ChannelMessage=SENT
    ok_ref = await svc._forward_track_immediately(101, 502, bot=bot)
    assert ok_ref is True

    async with async_session() as s:
        t501 = await s.get(Track, 501)
        t502 = await s.get(Track, 502)
        assert t501.is_unavailable is True
        assert t502.is_unavailable is False
        assert t502.file_id == "fresh_fid"
        cm502 = await s.get(ChannelMessage, 2)
        assert cm502.status == ChannelMessageStatus.SENT
        assert cm502.message_id == 777

    await engine.dispose()
