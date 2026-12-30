import json
from contextlib import asynccontextmanager
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.routers.communities import (
    follow_community,
    get_community_detail,
    get_community_posts,
    get_community_tracks,
    list_communities,
    toggle_post_like,
)
from api.schemas.common import TelegramUser
from bot.services.communities.export_parser import parse_community_export
from bot.services.communities.service import CommunityService
from shared.models import (
    Base,
    Community,
    CommunityKind,
    CommunityPost,
    CommunityPostTrack,
    Track,
    User,
)


SAMPLE_HTML = b"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"/></head>
<body>
<div class="page_wrap">
  <div class="page_header"><div class="content"><div class="text bold">GANJAMONSTA Channel</div></div></div>
  <div class="page_body chat_page"><div class="history">
    <div class="message service" id="message1"><div class="body details">Channel created</div></div>
    <div class="message default clearfix" id="message39">
      <div class="body">
        <div class="pull_right date details" title="13.11.2025 08:21:01 UTC+03:00">08:21</div>
        <div class="media_wrap clearfix"><a class="photo_wrap clearfix pull_left" href="photos/p1.jpg"></a></div>
        <div class="text"><a href="https://open.spotify.com/album/3RlqALQx1lecboi1wwKthf">Dubsidia - Pasta With Ganja</a> #dubstep #riddim</div>
      </div>
    </div>
    <div class="message default clearfix joined" id="message43">
      <div class="body">
        <div class="pull_right date details" title="13.11.2025 08:21:36 UTC+03:00">08:21</div>
        <div class="reply_to details">In reply to <a href="#go_to_message39">this message</a></div>
        <div class="media_wrap clearfix">
          <a class="media clearfix pull_left block_link media_audio_file" href="files/Pasta.mp3">
            <div class="body"><div class="title bold">Dubsidia - Pasta Gangsta</div><div class="status details">05:21</div></div>
          </a>
        </div>
      </div>
    </div>
    <div class="message default clearfix joined" id="message44">
      <div class="body">
        <div class="pull_right date details" title="13.11.2025 08:21:36 UTC+03:00">08:21</div>
        <div class="reply_to details">In reply to <a href="#go_to_message39">this message</a></div>
        <div class="media_wrap clearfix">
          <a class="media clearfix pull_left block_link media_audio_file" href="files/Ganja.mp3">
            <div class="body"><div class="title bold">Dubsidia - Ganja Monsta</div><div class="status details">04:50</div></div>
          </a>
        </div>
      </div>
    </div>
    <div class="message default clearfix" id="message50">
      <div class="body">
        <div class="pull_right date details" title="14.11.2025 12:00:00 UTC+03:00">12:00</div>
        <div class="text">New drop on <a href="https://soundcloud.com/optimushigh/armor-breach">SoundCloud</a></div>
      </div>
    </div>
  </div></div>
</div>
</body>
</html>
"""


def test_parse_html_export_groups_release_and_extracts_links_hashtags():
    title, posts = parse_community_export([("messages.html", SAMPLE_HTML)])
    assert title == "GANJAMONSTA Channel"
    assert len(posts) == 2

    rel = posts[0]
    assert rel.tg_message_id == 39
    assert rel.has_photo is True
    assert rel.has_audio is True
    assert rel.photo_msg_ids == [39]
    assert rel.audio_msg_ids == [43, 44]
    assert rel.hashtags == ["dubstep", "riddim"]
    assert rel.links[0]["platform"] == "spotify"

    sc_post = posts[1]
    assert sc_post.tg_message_id == 50
    assert sc_post.has_audio is False
    assert sc_post.links[0]["platform"] == "soundcloud"


def test_parse_json_export():
    payload = {
        "name": "Dub Shtep Melody",
        "messages": [
            {
                "id": 10,
                "type": "message",
                "date_unixtime": "1765900000",
                "photo": "photos/cover.jpg",
                "text": ["Welcome ", {"type": "link", "text": "https://soundcloud.com/test"}, " #dubstep"],
            },
            {
                "id": 11,
                "type": "message",
                "date_unixtime": "1765900005",
                "reply_to_message_id": 10,
                "media_type": "audio_file",
                "file": "files/test.mp3",
                "performer": "Artist",
                "title": "Wobble",
            },
        ],
    }
    title, posts = parse_community_export([("result.json", json.dumps(payload).encode("utf-8"))])
    assert title == "Dub Shtep Melody"
    assert len(posts) == 1
    assert posts[0].photo_msg_ids == [10]
    assert posts[0].audio_msg_ids == [11]
    assert "dubstep" in posts[0].hashtags


@pytest.mark.asyncio
async def test_community_connect_and_api_flow(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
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

    import bot.services.communities.service as svc_mod
    monkeypatch.setattr(svc_mod, "get_session", _test_get_session)

    svc = CommunityService()

    # Fake bot: non-admin user rejected, admin accepted
    bot = MagicMock()
    bot.id = 999
    bot.get_chat = AsyncMock(
        return_value=SimpleNamespace(
            type="channel",
            title="GANJAMONSTA",
            username="ganjamonsta_ch",
            description="Bass music",
            photo=SimpleNamespace(big_file_id="avatar_fid_1", small_file_id="avatar_sm"),
        )
    )

    async def _get_chat_member(chat_id, uid):
        if uid == 999:
            return SimpleNamespace(status="administrator")
        if uid == 10:
            return SimpleNamespace(status="creator")
        return SimpleNamespace(status="member")

    bot.get_chat_member = AsyncMock(side_effect=_get_chat_member)

    comm_denied, err_denied = await svc.connect_channel(user_id=20, channel_id=-100111, bot=bot)
    assert comm_denied is None
    assert "администратор" in err_denied

    comm, err = await svc.connect_channel(
        user_id=10, channel_id=-100111, bot=bot, kind=CommunityKind.ARTIST
    )
    assert err is None
    assert comm is not None
    assert comm.slug == "ganjamonsta_ch" or comm.slug == "ganjamonsta-ch"
    assert comm.avatar_file_id == "avatar_fid_1"

    # Import HTML export (without bot backfill so no Telegram forward calls are made)
    res = await svc.import_export_files(
        community_id=comm.id,
        admin_user_id=10,
        files=[("messages.html", SAMPLE_HTML)],
        bot=None,
    )
    assert res["success"] is True
    assert res["posts_created"] == 2
    assert res["media_queued"] == 3  # 1 photo + 2 audio msg IDs

    # Attach a Track to post 39 and test API endpoints
    async with async_session() as db:
        viewer = User(id=20, username="listener", first_name="Listener")
        db.add(viewer)
        t = Track(
            file_id="tg_audio_43",
            file_unique_id="uniq_43",
            title="Pasta Gangsta",
            artist="Dubsidia",
            duration=321,
            uploader_id=10,
            is_public=True,
            is_unavailable=False,
        )
        db.add(t)
        await db.flush()

        post39 = await db.scalar(
            select(CommunityPost).where(CommunityPost.tg_message_id == 39)
        )
        db.add(CommunityPostTrack(post_id=post39.id, track_id=t.id, tg_message_id=43, position=0))
        await db.commit()

        tg_viewer = TelegramUser(id=20, first_name="Listener", username="listener")

        listed = await list_communities(filter="all", search="ganja", page=1, per_page=20, user=tg_viewer, db=db)
        assert listed["total"] == 1
        assert listed["items"][0]["tracks_count"] == 1

        detail = await get_community_detail(comm.slug, user=tg_viewer, db=db)
        assert detail["posts_count"] == 2
        assert detail["is_owner"] is False

        f_res = await follow_community(comm.slug, user=tg_viewer, db=db)
        assert f_res["followers_count"] == 1

        posts_res = await get_community_posts(comm.slug, hashtag="dubstep", only_music=False, page=1, per_page=20, user=tg_viewer, db=db)
        assert posts_res["total"] == 1
        assert len(posts_res["items"][0]["tracks"]) == 1

        like_res = await toggle_post_like(post39.id, user=tg_viewer, db=db)
        assert like_res["liked"] is True
        assert like_res["likes_count"] == 1

        tracks_res = await get_community_tracks(comm.slug, search="Pasta", hashtag=None, page=1, per_page=50, user=tg_viewer, db=db)
        assert tracks_res["total"] == 1
        assert tracks_res["items"][0]["title"] == "Pasta Gangsta"

        # Cyrillic hashtag test
        cyr_post = CommunityPost(
            community_id=comm.id,
            tg_message_id=99,
            text="Новый трек #дабстеп #басс",
            hashtags=["дабстеп", "басс"],
            published_at=datetime(2026, 1, 1, 12, 0, 0),
        )
        db.add(cyr_post)
        await db.commit()
        cyr_res = await get_community_posts(comm.slug, hashtag="дабстеп", only_music=False, page=1, per_page=20, user=tg_viewer, db=db)
        assert cyr_res["total"] == 1
        assert cyr_res["items"][0]["tg_message_id"] == 99

    await engine.dispose()


def test_html_export_header_with_entities():
    html_bytes = b'<div class="page_header"><div class="content"><div class="text bold">Bass &amp; Dubstep</div></div></div><div class="history"><div class="message default" id="message1"><div class="body"><div class="text">Hi</div></div></div></div>'
    title, posts = parse_community_export([("messages.html", html_bytes)])
    assert title == "Bass & Dubstep"
    assert len(posts) == 1


@pytest.mark.asyncio
async def test_targeted_backfill_sqlite_no_lock(tmp_path, monkeypatch):
    db_file = tmp_path / "backfill_test.db"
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

    import bot.services.communities.service as svc_mod
    import bot.services.tracks.service as tr_svc_mod
    monkeypatch.setattr(svc_mod, "get_session", _test_get_session)
    monkeypatch.setattr(tr_svc_mod, "get_session", _test_get_session)

    svc = CommunityService()

    async with async_session() as db:
        owner = User(id=10, username="owner", first_name="Owner")
        db.add(owner)
        comm = Community(
            tg_chat_id=-100222,
            slug="backfill-test",
            title="Backfill Test",
            owner_id=10,
            is_public=True,
            is_active=True,
        )
        db.add(comm)
        await db.flush()
        comm_id = comm.id
        db.add(
            CommunityPost(
                community_id=comm_id,
                tg_message_id=39,
                text="Release",
                has_pending_audio=True,
                has_pending_photo=True,
                pending_media_msg_ids=[39, 43, 44],
            )
        )
        await db.commit()

    async def _fake_forward(chat_id, from_chat_id, message_id, disable_notification=True):
        if message_id == 39:
            return SimpleNamespace(
                message_id=1000 + message_id,
                audio=None,
                document=None,
                photo=[SimpleNamespace(file_id="photo_fid_39")],
            )
        return SimpleNamespace(
            message_id=1000 + message_id,
            audio=SimpleNamespace(
                file_id=f"audio_fid_{message_id}",
                file_unique_id=f"uniq_fid_{message_id}",
                title=f"Track {message_id}",
                performer="Artist",
                duration=180,
                file_size=1024,
                mime_type="audio/mpeg",
                file_name=f"track_{message_id}.mp3",
                thumbnail=None,
            ),
            document=None,
            photo=None,
        )

    bot = MagicMock()
    bot.forward_message = AsyncMock(side_effect=_fake_forward)
    bot.delete_messages = AsyncMock()

    await svc._run_targeted_backfill(comm_id, 10, bot)
    status = svc.get_backfill_status(comm_id)
    assert status["status"] == "completed", status
    assert status["audio_linked"] == 2
    assert status["photos_linked"] == 1

    await engine.dispose()


def test_parse_html_export_without_downloaded_media():
    html_no_media = b"""<!DOCTYPE html>
<html><head><meta charset="utf-8"/></head><body>
<div class="page_wrap">
  <div class="page_header"><div class="content"><div class="text bold">GM2</div></div></div>
  <div class="history">
    <div class="message default clearfix" id="message39">
      <div class="body">
        <div class="pull_right date details" title="13.11.2025 08:21:01 UTC+03:00">08:21</div>
        <div class="media_wrap clearfix">
          <div class="media clearfix pull_left media_photo">
            <div class="body"><div class="title bold">Photo</div><div class="description">Not included</div></div>
          </div>
        </div>
        <div class="text">Release cover</div>
      </div>
    </div>
    <div class="message default clearfix joined" id="message43">
      <div class="body">
        <div class="pull_right date details" title="13.11.2025 08:21:36 UTC+03:00">08:21</div>
        <div class="reply_to details">In reply to <a href="#go_to_message39">this message</a></div>
        <div class="media_wrap clearfix">
          <div class="media clearfix pull_left media_audio_file">
            <div class="body"><div class="title bold">Dubsidia - Pasta Gangsta</div><div class="status details">05:21</div></div>
          </div>
        </div>
      </div>
    </div>
    <div class="message default clearfix" id="message99">
      <div class="body">
        <div class="pull_right date details" title="14.11.2025 09:00:00 UTC+03:00">09:00</div>
        <div class="media_wrap clearfix">
          <div class="media clearfix pull_left media_file">
            <div class="body"><div class="title bold">track.wav</div><div class="status details">41.0 MB</div></div>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>
</body></html>
"""
    title, posts = parse_community_export([("messages.html", html_no_media)])
    assert title == "GM2"
    assert len(posts) == 2
    assert posts[0].photo_msg_ids == [39]
    assert posts[0].audio_msg_ids == [43]
    assert posts[1].audio_msg_ids == [99]
    assert posts[1].media_hints[0]["title"] == "track.wav"

