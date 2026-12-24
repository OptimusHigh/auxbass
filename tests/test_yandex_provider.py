import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from yandex_music.exceptions import DeviceAuthError

from bot.services.ingestion.base import DownloadedAudio, EntityType, TrackMetadata
from bot.services.ingestion.providers import SoundCloudProvider, YandexMusicProvider


def _make_artist(name: str):
    return SimpleNamespace(name=name)


def _make_album(album_id: int, title: str, cover_uri: str = None, artists=None):
    return SimpleNamespace(
        id=album_id,
        title=title,
        cover_uri=cover_uri,
        og_image=None,
        artists=artists or [],
    )


def _make_track(
    track_id=101,
    title="Test\xa0Track",
    artists=("Artist\xa0One",),
    album_id=202,
    album_title="Album\xa0One",
    duration_ms=185000,
    cover_uri="avatars.yandex.net/get-music-content/1/2/%%",
    isrc="RU1234567890",
    version=None,
):
    return SimpleNamespace(
        id=track_id,
        real_id=str(track_id),
        title=title,
        version=version,
        artists=[_make_artist(a) for a in artists],
        albums=[_make_album(album_id, album_title, cover_uri=cover_uri)] if album_id else [],
        duration_ms=duration_ms,
        cover_uri=cover_uri,
        og_image=None,
        isrc=isrc,
    )


class _AsyncCtx:
    def __init__(self, obj):
        self._obj = obj

    async def __aenter__(self):
        return self._obj

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeStreamContent:
    def __init__(self, chunks):
        self._chunks = chunks

    async def iter_chunked(self, size):
        for ch in self._chunks:
            yield ch


class _FakeResponse:
    def __init__(self, status=200, json_data=None, body=b"", headers=None, chunks=None):
        self.status = status
        self._json = json_data
        self._body = body
        self.headers = headers or {}
        self.content = _FakeStreamContent(chunks or ([body] if body else []))

    async def json(self):
        return self._json

    async def read(self):
        return self._body


def test_exports():
    assert YandexMusicProvider.name == "yandex"
    assert SoundCloudProvider.name == "soundcloud"


def test_url_parsing_and_can_handle():
    p = YandexMusicProvider()

    # Track in album & standalone track across regional/mobile domains
    assert p.can_handle("https://music.yandex.ru/album/12345/track/67890?from=serp") is True
    assert p._parse_url("https://music.yandex.ru/album/12345/track/67890?from=serp") == ("track", ("67890", "12345"))

    assert p.can_handle("https://m.music.yandex.by/track/67890") is True
    assert p._parse_url("https://m.music.yandex.by/track/67890") == ("track", ("67890",))

    # Album
    assert p.can_handle("https://music.yandex.kz/album/12345?activeTab=track-list") is True
    assert p._parse_url("https://music.yandex.kz/album/12345?activeTab=track-list") == ("album", ("12345",))

    # Legacy playlist & iframe playlist
    assert p.can_handle("https://music.yandex.com/users/music-blog.test/playlists/1003") is True
    assert p._parse_url("https://music.yandex.com/users/music-blog.test/playlists/1003") == (
        "playlist_legacy",
        ("music-blog.test", "1003"),
    )
    assert p.can_handle("https://music.yandex.ru/iframe/playlist/yamusic/2501") is True
    assert p._parse_url("https://music.yandex.ru/iframe/playlist/yamusic/2501") == (
        "playlist_legacy",
        ("yamusic", "2501"),
    )

    # Modern UUID / chart / liked playlists
    for uuid in ("ch.9a8b7c6d-1234", "lk.abc123_def", "12345678-abcd-ef01-2345-6789abcdef01"):
        u = f"https://music.yandex.uz/playlists/{uuid}?utm=share"
        assert p.can_handle(u) is True
        assert p._parse_url(u) == ("playlist_uuid", (uuid,))

    # Artist
    assert p.can_handle("https://music.yandex.ru/artist/555111") is True
    assert p._parse_url("https://music.yandex.ru/artist/555111") == ("artist", ("555111",))
    assert p.can_handle("https://m.music.yandex.ru/artist/555111/tracks?lang=ru") is True
    assert p._parse_url("https://m.music.yandex.ru/artist/555111/tracks?lang=ru") == ("artist", ("555111",))

    # Invalid URLs
    assert p.can_handle("https://open.spotify.com/track/123") is False
    assert p.can_handle("https://music.youtube.com/watch?v=123") is False
    assert p.can_handle("") is False


@pytest.mark.asyncio
async def test_no_proxy_and_anonymous_init_fallback():
    p = YandexMusicProvider()
    fake_track = _make_track(track_id=555, cover_uri="//avatars.yandex.net/get-music-content/1/2/%%")
    mock_client = MagicMock()
    mock_client.init = AsyncMock(side_effect=RuntimeError("anonymous init error"))
    mock_client.tracks = AsyncMock(return_value=[fake_track])

    with patch("bot.services.ingestion.providers.yandex.Request") as mock_req, \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client) as mock_ca:
        entity = await p.resolve_entity("https://music.yandex.ru/album/202/track/555")

    mock_req.assert_called_once_with(proxy_url=None)
    mock_ca.assert_called_once()
    assert mock_ca.call_args.kwargs["token"] is None
    assert entity.entity_type == EntityType.TRACK
    assert entity.title == "Test Track"
    assert entity.author == "Artist One"
    assert entity.cover_url == "https://avatars.yandex.net/get-music-content/1/2/1000x1000"

    # fetch_tracklist must NOT trigger any extra network calls
    tracks = await p.fetch_tracklist(entity)
    assert len(tracks) == 1
    assert tracks[0].duration == 185
    assert tracks[0].isrc == "RU1234567890"
    assert mock_client.tracks.call_count == 1


@pytest.mark.asyncio
async def test_resolve_album_flattens_volumes():
    p = YandexMusicProvider()
    t1 = _make_track(track_id=1, title="Track\xa01", duration_ms=120000, album_id=None)
    t2 = _make_track(track_id=2, title="Track\xa02", duration_ms=200000, album_id=999, album_title="Double\xa0LP")
    t3 = _make_track(track_id=3, title="Track\xa03", duration_ms=150000, album_id=None)
    album_obj = SimpleNamespace(
        id=999,
        title="Double\xa0LP",
        artists=[_make_artist("Band\xa0Name")],
        cover_uri="avatars.yandex.net/get-music-content/9/9/%%",
        og_image=None,
        track_count=3,
        volumes=[[t1, t2], [t3]],
    )
    mock_client = MagicMock()
    mock_client.init = AsyncMock(return_value=mock_client)
    mock_client.albums_with_tracks = AsyncMock(return_value=album_obj)

    with patch("bot.services.ingestion.providers.yandex.Request"), \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client):
        entity = await p.resolve_entity("https://music.yandex.ru/album/999")

    assert entity.entity_type == EntityType.ALBUM
    assert entity.title == "Double LP"
    assert entity.author == "Band Name"
    assert entity.track_count == 3

    tracks = await p.fetch_tracklist(entity)
    assert [t.track_number for t in tracks] == [1, 2, 3]
    assert [t.title for t in tracks] == ["Track 1", "Track 2", "Track 3"]
    assert all(t.album == "Double LP" for t in tracks)


@pytest.mark.asyncio
async def test_resolve_legacy_playlist_hydrates_missing_tracks():
    p = YandexMusicProvider()
    short_1 = SimpleNamespace(id=11, track_id="11:202", track=_make_track(track_id=11, title="Inline"))
    short_2 = SimpleNamespace(id=12, track_id="12:202", track=None)
    pl_obj = SimpleNamespace(
        title="My\xa0Playlist",
        owner=SimpleNamespace(display_name="Owner\xa0Name", name=None, login="owner1"),
        cover=SimpleNamespace(uri="avatars.yandex.net/pl/%%", items_uri=[]),
        cover_uri=None,
        og_image=None,
        track_count=2,
        tracks=[short_1, short_2],
    )
    mock_client = MagicMock()
    mock_client.init = AsyncMock(return_value=mock_client)
    mock_client.users_playlists = AsyncMock(return_value=pl_obj)
    mock_client.tracks = AsyncMock(return_value=[_make_track(track_id=12, title="Hydrated")])

    with patch("bot.services.ingestion.providers.yandex.Request"), \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client):
        entity = await p.resolve_entity("https://music.yandex.ru/users/owner1/playlists/1003")

    assert entity.entity_type == EntityType.PLAYLIST
    assert entity.title == "My Playlist"
    assert entity.author == "Owner Name"
    mock_client.tracks.assert_awaited_once_with(["12:202"])
    tracks = await p.fetch_tracklist(entity)
    assert [t.title for t in tracks] == ["Inline", "Hydrated"]
    assert [t.track_number for t in tracks] == [1, 2]


@pytest.mark.asyncio
async def test_resolve_uuid_playlist_http_fallback_no_proxy():
    p = YandexMusicProvider()
    mock_client = MagicMock()
    mock_client.init = AsyncMock(return_value=mock_client)
    mock_client.playlist = AsyncMock(return_value=None)

    raw_api_payload = {
        "result": {
            "title": "Чарт\xa0Яндекса",
            "owner": {"displayName": "Яндекс Музыка", "login": "yamusic"},
            "cover": {"uri": "avatars.yandex.net/chart/%%"},
            "tracks": [
                {
                    "id": 301,
                    "track": {
                        "id": 301,
                        "title": "Chart\xa0Hit",
                        "durationMs": 210000,
                        "artists": [{"name": "Star"}],
                        "albums": [{"id": 88, "title": "Single"}],
                        "coverUri": "avatars.yandex.net/hit/%%",
                    },
                }
            ],
        }
    }

    fake_session = MagicMock()
    fake_session.get = MagicMock(return_value=_AsyncCtx(_FakeResponse(status=200, json_data=raw_api_payload)))

    with patch("bot.services.ingestion.providers.yandex.Request"), \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client), \
         patch("bot.services.ingestion.providers.yandex.aiohttp.ClientSession", return_value=_AsyncCtx(fake_session)) as mock_cs:
        entity = await p.resolve_entity("https://music.yandex.ru/playlists/ch.abc-123")

    assert mock_cs.call_args.kwargs["trust_env"] is False
    assert "proxy" not in fake_session.get.call_args.kwargs
    assert entity.entity_type == EntityType.PLAYLIST
    assert entity.title == "Чарт Яндекса"
    assert entity.cover_url == "https://avatars.yandex.net/chart/1000x1000"
    tracks = await p.fetch_tracklist(entity)
    assert len(tracks) == 1
    assert tracks[0].title == "Chart Hit"
    assert tracks[0].duration == 210


@pytest.mark.asyncio
async def test_resolve_artist_tracks():
    p = YandexMusicProvider()
    brief = SimpleNamespace(
        artist=SimpleNamespace(
            name="Artist\xa0X",
            cover=SimpleNamespace(uri="avatars.yandex.net/art/%%", items_uri=[]),
            og_image=None,
        ),
        popular_tracks=[],
    )
    artist_tracks = SimpleNamespace(tracks=[_make_track(track_id=77, title="Top\xa0Song")])

    mock_client = MagicMock()
    mock_client.init = AsyncMock(return_value=mock_client)
    mock_client.artists_brief_info = AsyncMock(return_value=brief)
    mock_client.artists_tracks = AsyncMock(return_value=artist_tracks)

    with patch("bot.services.ingestion.providers.yandex.Request"), \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client):
        entity = await p.resolve_entity("https://music.yandex.ru/artist/500/tracks")

    assert entity.entity_type == EntityType.PLAYLIST
    assert entity.title == "Artist X"
    tracks = await p.fetch_tracklist(entity)
    assert len(tracks) == 1
    assert tracks[0].title == "Top Song"


@pytest.mark.asyncio
async def test_download_track_direct_mp3_and_cover_no_proxy(tmp_path):
    p = YandexMusicProvider()
    meta = TrackMetadata(
        provider_name="yandex",
        url="https://music.yandex.ru/album/202/track/101",
        title="Direct Song",
        artist="Artist",
        duration=180,
        cover_url="https://avatars.yandex.net/cover/1000x1000",
        external_id="101",
        extra={"auth_token": "y0_test_token"},
    )

    infos = [
        SimpleNamespace(codec="mp3", bitrate_in_kbps=192, preview=False, direct_link="https://cdn.yandex.net/192.mp3", download_info_url="u1"),
        SimpleNamespace(codec="mp3", bitrate_in_kbps=320, preview=False, direct_link="https://cdn.yandex.net/320.mp3", download_info_url="u2"),
        SimpleNamespace(codec="mp4-enc", bitrate_in_kbps=320, preview=False, direct_link="https://cdn.yandex.net/enc", download_info_url="u3"),
    ]
    mock_client = MagicMock()
    mock_client.init = AsyncMock(return_value=mock_client)
    mock_client.tracks_download_info = AsyncMock(return_value=infos)

    def _fake_get(url, **kwargs):
        assert "proxy" not in kwargs
        if "320.mp3" in url:
            return _AsyncCtx(_FakeResponse(status=200, headers={"Content-Length": "6"}, chunks=[b"MP3", b"DAT"]))
        return _AsyncCtx(_FakeResponse(status=200, body=b"JPGDATA"))

    fake_session = MagicMock()
    fake_session.get = MagicMock(side_effect=_fake_get)

    fake_mutagen = MagicMock()
    fake_mutagen.info = SimpleNamespace(length=180.4)
    progress_vals = []

    with patch("bot.services.ingestion.providers.yandex.Request"), \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client), \
         patch("bot.services.ingestion.providers.yandex.aiohttp.ClientSession", return_value=_AsyncCtx(fake_session)) as mock_cs, \
         patch("mutagen.File", return_value=fake_mutagen):
        res = await p.download_track(meta, str(tmp_path), progress_hook=progress_vals.append)

    assert all(call.kwargs.get("trust_env") is False for call in mock_cs.call_args_list)
    assert isinstance(res, DownloadedAudio)
    assert res.audio_path == os.path.join(str(tmp_path), "resolved_audio.mp3")
    assert res.cover_path == os.path.join(str(tmp_path), "cover.jpg")
    assert open(res.audio_path, "rb").read() == b"MP3DAT"
    assert open(res.cover_path, "rb").read() == b"JPGDATA"
    assert 100 in progress_vals


@pytest.mark.asyncio
async def test_download_track_aac_transcode_via_ffmpeg(tmp_path):
    p = YandexMusicProvider()
    meta = TrackMetadata(
        provider_name="yandex",
        url="https://music.yandex.ru/track/101",
        title="AAC Song",
        artist="Artist",
        duration=200,
        external_id="101",
    )
    infos = [
        SimpleNamespace(codec="aac", bitrate_in_kbps=256, preview=False, direct_link="https://cdn.yandex.net/audio.aac", download_info_url="u1"),
    ]
    mock_client = MagicMock()
    mock_client.init = AsyncMock(return_value=mock_client)
    mock_client.tracks_download_info = AsyncMock(return_value=infos)

    fake_session = MagicMock()
    fake_session.get = MagicMock(return_value=_AsyncCtx(_FakeResponse(status=200, chunks=[b"AACDATA"])))

    async def _fake_subprocess(*cmd, **kwargs):
        out_mp3 = cmd[-1]
        with open(out_mp3, "wb") as f:
            f.write(b"CONVERTED_MP3")
        proc = MagicMock()
        proc.returncode = 0
        proc.communicate = AsyncMock(return_value=(b"", b""))
        return proc

    fake_mutagen = MagicMock()
    fake_mutagen.info = SimpleNamespace(length=200.0)

    with patch("bot.services.ingestion.providers.yandex.Request"), \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client), \
         patch("bot.services.ingestion.providers.yandex.aiohttp.ClientSession", return_value=_AsyncCtx(fake_session)), \
         patch("bot.services.ingestion.providers.yandex.asyncio.create_subprocess_exec", side_effect=_fake_subprocess) as mock_ff, \
         patch("mutagen.File", return_value=fake_mutagen):
        res = await p.download_track(meta, str(tmp_path), auth_token="y0_token")

    mock_ff.assert_called_once()
    assert open(res.audio_path, "rb").read() == b"CONVERTED_MP3"
    assert not os.path.exists(os.path.join(str(tmp_path), "raw_audio.aac"))


@pytest.mark.asyncio
async def test_download_track_preview_guard_falls_back_to_audio_resolver(tmp_path):
    p = YandexMusicProvider()
    meta = TrackMetadata(
        provider_name="yandex",
        url="https://music.yandex.ru/track/101",
        title="Preview Guard",
        artist="Artist",
        duration=210,
        external_id="101",
    )
    infos = [
        SimpleNamespace(codec="mp3", bitrate_in_kbps=320, preview=False, direct_link="https://cdn.yandex.net/prev.mp3", download_info_url="u1"),
    ]
    mock_client = MagicMock()
    mock_client.init = AsyncMock(return_value=mock_client)
    mock_client.tracks_download_info = AsyncMock(return_value=infos)

    fake_session = MagicMock()
    fake_session.get = MagicMock(return_value=_AsyncCtx(_FakeResponse(status=200, chunks=[b"30S_SNIPPET"])))

    fake_mutagen = MagicMock()
    fake_mutagen.info = SimpleNamespace(length=30.0)

    fallback_result = DownloadedAudio(audio_path=os.path.join(str(tmp_path), "resolved_audio.mp3"), metadata=meta)

    with patch("bot.services.ingestion.providers.yandex.Request"), \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client), \
         patch("bot.services.ingestion.providers.yandex.aiohttp.ClientSession", return_value=_AsyncCtx(fake_session)), \
         patch("mutagen.File", return_value=fake_mutagen), \
         patch("bot.services.ingestion.providers.yandex.audio_resolver.resolve_and_download", new=AsyncMock(return_value=fallback_result)) as mock_res:
        res = await p.download_track(meta, str(tmp_path), auth_token="y0_token")

    mock_res.assert_awaited_once()
    assert res is fallback_result
    assert not os.path.exists(os.path.join(str(tmp_path), "resolved_audio.mp3"))


@pytest.mark.asyncio
async def test_download_track_chunk_only_and_no_token_fallback(tmp_path):
    p = YandexMusicProvider()
    meta = TrackMetadata(
        provider_name="yandex",
        url="https://music.yandex.ru/track/101",
        title="Fallback Song",
        artist="Artist",
        duration=180,
        external_id="101",
    )
    fallback_result = DownloadedAudio(audio_path=os.path.join(str(tmp_path), "chunk.mp3"), metadata=meta)

    with patch("bot.services.ingestion.providers.yandex.audio_resolver.resolve_and_download", new=AsyncMock(return_value=fallback_result)) as mock_res:
        res1 = await p.download_track(meta, str(tmp_path), chunk_only=True, auth_token="y0_token")
        res2 = await p.download_track(meta, str(tmp_path), chunk_only=False, auth_token=None)

    assert res1 is fallback_result
    assert res2 is fallback_result
    assert mock_res.await_count == 2


@pytest.mark.asyncio
async def test_search():
    p = YandexMusicProvider()
    search_res = SimpleNamespace(
        tracks=SimpleNamespace(
            results=[
                _make_track(track_id=1, title="Hit\xa0One", album_id=10),
                _make_track(track_id=2, title="Hit\xa0Two", album_id=None),
            ]
        )
    )
    mock_client = MagicMock()
    mock_client.init = AsyncMock(return_value=mock_client)
    mock_client.search = AsyncMock(return_value=search_res)

    with patch("bot.services.ingestion.providers.yandex.Request"), \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client):
        items = await p.search("hit", limit=1)

    mock_client.search.assert_awaited_once_with("hit", type_="track")
    assert len(items) == 1
    assert items[0].title == "Hit One"
    assert items[0].url == "https://music.yandex.ru/album/10/track/1"


@pytest.mark.asyncio
async def test_device_auth_flow():
    p = YandexMusicProvider()
    mock_client = MagicMock()
    mock_client.request_device_code = AsyncMock(
        return_value=SimpleNamespace(
            device_code="dev123",
            user_code="USR-456",
            verification_url="https://ya.ru/device",
            interval=5,
            expires_in=300,
        )
    )
    mock_client.poll_device_token = AsyncMock(
        side_effect=[
            None,
            SimpleNamespace(access_token="y0_authorized_token"),
            DeviceAuthError("expired_token"),
            DeviceAuthError("access_denied"),
        ]
    )

    with patch("bot.services.ingestion.providers.yandex.Request") as mock_req, \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client):
        start = await p.start_device_auth()
        assert start == {
            "device_code": "dev123",
            "user_code": "USR-456",
            "verification_url": "https://ya.ru/device",
            "interval": 5,
            "expires_in": 300,
        }
        mock_client.request_device_code.assert_awaited_once_with(device_name="TG Player")

        assert await p.poll_device_auth("dev123") == {"status": "pending"}
        assert await p.poll_device_auth("dev123") == {"status": "authorized", "access_token": "y0_authorized_token"}
        assert await p.poll_device_auth("dev123") == {"status": "expired"}
        err_res = await p.poll_device_auth("dev123")
        assert err_res["status"] == "error"
        assert "access_denied" in err_res["error"]

    assert all(c.kwargs == {"proxy_url": None} for c in mock_req.call_args_list)


@pytest.mark.asyncio
async def test_user_profile_likes_and_playlists():
    p = YandexMusicProvider()
    status_obj = SimpleNamespace(
        account=SimpleNamespace(uid=987654, login="asuka", display_name="Asuka\xa0Dev", full_name="Asuka")
    )
    likes_obj = SimpleNamespace(
        tracks=[
            SimpleNamespace(id=1, album_id=10, track_id="1:10", track=None),
            SimpleNamespace(id=2, album_id=20, track_id="2:20", track=None),
            SimpleNamespace(id=3, album_id=30, track_id="3:30", track=None),
        ]
    )
    pl_item = SimpleNamespace(
        uid=987654,
        kind=1005,
        playlist_uuid=None,
        title="Favorites\xa0Mix",
        owner=SimpleNamespace(uid=987654, login="asuka", display_name="Asuka\xa0Dev", name=None),
        cover=SimpleNamespace(uri="avatars.yandex.net/plmix/%%", items_uri=[]),
        cover_uri=None,
        og_image=None,
        track_count=2,
        duration_ms=360000,
        tracks=[
            SimpleNamespace(id=1, album_id=10, track_id="1:10", track=_make_track(track_id=1, title="One")),
        ],
    )

    mock_client = MagicMock()
    mock_client.me = status_obj
    mock_client.init = AsyncMock(return_value=mock_client)
    mock_client.account_status = AsyncMock(return_value=status_obj)
    mock_client.users_likes_tracks = AsyncMock(return_value=likes_obj)
    mock_client.tracks = AsyncMock(
        return_value=[_make_track(track_id=1, title="One"), _make_track(track_id=2, title="Two")]
    )
    mock_client.users_playlists_list = AsyncMock(return_value=[pl_item])
    mock_client.users_playlists = AsyncMock(return_value=pl_item)

    with patch("bot.services.ingestion.providers.yandex.Request"), \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client):
        prof = await p.resolve_user_profile("y0_AgAAAA_valid_token")
        assert prof["external_id"] == "987654"
        assert prof["username"] == "asuka"
        assert prof["display_name"] == "Asuka Dev"
        assert prof["likes_count"] == 3
        assert prof["auth_token"] == "y0_AgAAAA_valid_token"

        pub_prof = await p.resolve_user_profile("https://music.yandex.ru/users/public.user/playlists")
        assert pub_prof["username"] == "public.user"
        assert pub_prof["auth_token"] is None

        likes_page, next_cursor = await p.fetch_user_likes("y0_AgAAAA_valid_token", limit=2, cursor=None)
        assert [t.title for t in likes_page] == ["One", "Two"]
        assert next_cursor == "2"

        likes_page2, next_cursor2 = await p.fetch_user_likes("y0_AgAAAA_valid_token", limit=2, offset=2)
        assert next_cursor2 is None
        mock_client.tracks.assert_awaited_with(["3:30"])

        pls = await p.fetch_user_playlists("y0_AgAAAA_valid_token")
        assert len(pls) == 1
        assert pls[0]["id"] == "asuka:1005"
        assert pls[0]["title"] == "Favorites Mix"
        assert pls[0]["duration"] == 360

        pl_info, pl_tracks = await p.fetch_playlist_tracks("asuka", "1005", auth_token="y0_AgAAAA_valid_token")
        assert pl_info["title"] == "Favorites Mix"
        assert len(pl_tracks) == 1
        assert pl_tracks[0].title == "One"


@pytest.mark.asyncio
async def test_download_track_extracts_id_from_url_when_external_id_missing(tmp_path):
    p = YandexMusicProvider()
    meta = TrackMetadata(
        provider_name="yandex",
        url="https://music.yandex.ru/album/10100/track/999888",
        title="URL ID Track",
        artist="Artist",
        duration=180,
        external_id="1",  # e.g. fallback index from custom_tracks
    )
    infos = [
        SimpleNamespace(codec="mp3", bitrate_in_kbps=320, preview=False, direct_link="https://cdn.yandex.net/url.mp3", download_info_url="u1"),
    ]
    mock_client = MagicMock()
    mock_client.init = AsyncMock(return_value=mock_client)
    mock_client.tracks_download_info = AsyncMock(return_value=infos)

    fake_session = MagicMock()
    fake_session.get = MagicMock(return_value=_AsyncCtx(_FakeResponse(status=200, chunks=[b"MP3BYTES"])))

    fake_mutagen = MagicMock()
    fake_mutagen.info = SimpleNamespace(length=180.0)

    with patch("bot.services.ingestion.providers.yandex.Request"), \
         patch("bot.services.ingestion.providers.yandex.ClientAsync", return_value=mock_client), \
         patch("bot.services.ingestion.providers.yandex.aiohttp.ClientSession", return_value=_AsyncCtx(fake_session)), \
         patch("mutagen.File", return_value=fake_mutagen):
        res = await p.download_track(meta, str(tmp_path), auth_token="y0_token")

    mock_client.tracks_download_info.assert_awaited_once_with("999888", get_direct_links=True)
    assert os.path.exists(res.audio_path)
