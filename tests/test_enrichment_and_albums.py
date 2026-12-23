"""
Regression tests for enrichment matching, album validation, and track assignment safety.
Covers the Crysis / Starfield cross-album contamination bug and related edge cases.
"""
import json
import random
import pytest
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from shared.database import get_session
from shared.models import (
    Album,
    AlbumTrack,
    EnrichmentStatus,
    Track,
    TrackEnrichment,
    User,
)
from bot.services.enrichment.deezer import DeezerClient
from bot.services.enrichment.processor import EnrichmentProcessor, EnrichmentResult
from bot.services.enrichment.worker import EnrichmentWorker
from bot.services.albums.service import AlbumService


@pytest.mark.asyncio
async def test_deezer_rejects_first_flight_for_first_light():
    """
    'First Light' (206s) must NOT match Deezer 'First Flight' (218s)
    from Starfield OST, even by the same composer Inon Zur.
    """
    client = DeezerClient()
    fake_response = {
        "data": [
            {
                "id": 2409198325,
                "title": "First Flight",
                "duration": 218,
                "artist": {"id": 99, "name": "Inon Zur"},
                "album": {
                    "id": 475796135,
                    "title": "Starfield (Original Game Soundtrack)",
                    "type": "album",
                },
            }
        ]
    }

    with patch.object(client, "_request", new=AsyncMock(return_value=fake_response)):
        res_no_album = await client.search_track("First Light", "Inon Zur", duration=206)
        assert res_no_album is None

        res_with_album = await client.search_track(
            "First Light",
            "Inon Zur",
            duration=206,
            expected_album="Crysis (Original Game Soundtrack)",
        )
        assert res_with_album is None


@pytest.mark.asyncio
async def test_deezer_accepts_exact_title_and_prefers_expected_album():
    """
    Genuine track match with matching album should succeed and prefer the expected album.
    """
    client = DeezerClient()
    fake_response = {
        "data": [
            {
                "id": 1001,
                "title": "By a Thread",
                "duration": 93,
                "artist": {"id": 99, "name": "Inon Zur"},
                "album": {"id": 111, "title": "Best of Game Music", "type": "album"},
            },
            {
                "id": 1002,
                "title": "By a Thread",
                "duration": 93,
                "artist": {"id": 99, "name": "Inon Zur"},
                "album": {"id": 222, "title": "Crysis (Original Game Soundtrack)", "type": "album"},
            },
        ]
    }

    with patch.object(client, "_request", new=AsyncMock(return_value=fake_response)):
        res = await client.search_track(
            "By a Thread",
            "Inon Zur",
            duration=92,
            expected_album="Crysis (Original Game Soundtrack)",
        )
        assert res is not None
        assert res["id"] == 1002


@pytest.mark.asyncio
async def test_processor_omits_mismatched_deezer_album_fields():
    """
    If Deezer finds a track by exact title on a compilation/different album,
    processor must NOT attach the wrong album_id, track_number, or release_date.
    """
    processor = EnrichmentProcessor()
    fake_track = {
        "id": 5555,
        "title": "By a Thread",
        "duration": 93,
        "artist": {"name": "Inon Zur"},
        "album": {
            "id": 9999,
            "title": "Epic Video Game Hits Compilation",
            "cover_xl": "https://cdn.example/comp.jpg",
        },
    }

    with patch("bot.services.enrichment.processor.deezer_client.search_track", new=AsyncMock(return_value=fake_track)), \
         patch("bot.services.enrichment.processor.deezer_client.get_album_tracks", new=AsyncMock()) as mock_tracks, \
         patch("bot.services.enrichment.processor.deezer_client.get_album", new=AsyncMock()) as mock_album:
        data = await processor._enrich_from_deezer(
            "By a Thread",
            "Inon Zur",
            duration=93,
            expected_album="Crysis (Original Game Soundtrack)",
        )
        assert data is not None
        assert "album" not in data
        assert "deezer_album_id" not in data
        assert "track_number" not in data
        assert "cover_url" not in data
        mock_tracks.assert_not_awaited()
        mock_album.assert_not_awaited()


@pytest.mark.asyncio
async def test_worker_does_not_overwrite_with_mismatched_album_metadata():
    """
    EnrichmentWorker must not inject deezer_album_id or track_number from a different album
    when the track already has an authoritative album_name.
    """
    suffix = random.randint(100000, 999999)
    user_id = 990000000 + suffix

    async with get_session() as session:
        session.add(User(id=user_id, username=f"test_{suffix}"))
        track = Track(
            file_id=f"fid_{suffix}",
            file_unique_id=f"fuid_{suffix}",
            title="First Light",
            artist="Inon Zur",
            duration=206,
            uploader_id=user_id,
            forward_source_name="spotify",
            enrichment_status=EnrichmentStatus.PENDING,
        )
        session.add(track)
        await session.flush()
        track_id = track.id

        session.add(
            TrackEnrichment(
                track_id=track_id,
                album_name="Crysis (Original Game Soundtrack)",
                cover_url="/api/images/spotify_cover",
                confidence=85,
            )
        )
        await session.commit()

    worker = EnrichmentWorker()
    bad_result = EnrichmentResult(
        success=True,
        confidence=75,
        album_name="Starfield (Original Game Soundtrack)",
        deezer_album_id=475796135,
        deezer_track_id=2409198325,
        track_number=5,
        release_date="2023-09-01",
        cover_url="https://cdn.example/starfield.jpg",
        genre="Soundtrack",
        tags=["soundtrack"],
        source="deezer",
    )

    with patch("bot.services.enrichment.worker.enrichment_processor.enrich_track", new=AsyncMock(return_value=bad_result)):
        await worker._enrich_track(track_id, "First Light", "Inon Zur", duration=206)

    async with get_session() as session:
        enr = await session.scalar(select(TrackEnrichment).where(TrackEnrichment.track_id == track_id))
        assert enr is not None
        assert enr.album_name == "Crysis (Original Game Soundtrack)"
        assert enr.deezer_album_id is None
        assert enr.track_number is None
        assert enr.release_date is None
        assert enr.deezer_track_id is None
        assert enr.cover_url == "/api/images/spotify_cover"
        # Non-album tags/genre can still enrich safely
        assert enr.genre == "Soundtrack"


@pytest.mark.asyncio
async def test_album_service_rejects_mismatched_deezer_album_and_preserves_positions():
    """
    1. _fetch_album_tracklist rejects Deezer album if title mismatches expected_album.
    2. _update_album_if_needed refuses to overwrite 22-track album with 79-track or 1-track list.
    3. assign_track_to_album with overwrite_track_number=False keeps existing track_number,
       and collision with a different song places it at the end instead of dropping it.
    """
    service = AlbumService()

    fake_album = {
        "id": 475796135,
        "title": "Starfield (Original Game Soundtrack)",
        "artist": {"name": "Inon Zur"},
    }
    with patch("bot.services.enrichment.deezer.deezer_client.get_album", new=AsyncMock(return_value=fake_album)):
        tl = await service._fetch_album_tracklist(
            475796135,
            expected_artist="Inon Zur",
            expected_album="Crysis (Original Game Soundtrack)",
        )
        assert tl is None

    suffix = random.randint(100000, 999999)
    user_id = 991000000 + suffix
    unique_artist = f"Inon Zur {suffix}"

    crysis_tracklist = [
        {"track_number": i, "title": f"Crysis Track {i}", "artist": unique_artist, "duration": 180}
        for i in range(1, 23)
    ]
    starfield_tracklist = [
        {"track_number": i, "title": f"Starfield Track {i}", "artist": unique_artist, "duration": 200}
        for i in range(1, 80)
    ]

    album_id = await service.find_or_create_album(
        album_name=f"Crysis Test {suffix}",
        artist_name=unique_artist,
        total_tracks=22,
        full_tracklist=crysis_tracklist,
    )

    # Attempt to overwrite with 79-track or 1-track list must be blocked
    await service.find_or_create_album(
        album_name=f"Crysis Test {suffix}",
        artist_name=unique_artist,
        deezer_album_id=475796135,
        total_tracks=79,
        full_tracklist=starfield_tracklist,
    )
    await service.find_or_create_album(
        album_name=f"Crysis Test {suffix}",
        artist_name=unique_artist,
        deezer_album_id=999999,
        total_tracks=1,
        full_tracklist=[starfield_tracklist[0]],
    )

    async with get_session() as session:
        alb = await session.get(Album, album_id)
        assert alb.deezer_album_id is None
        assert len(json.loads(alb.full_tracklist)) == 22

        session.add(User(id=user_id, username=f"u_{suffix}"))
        t1 = Track(
            file_id=f"f1_{suffix}",
            file_unique_id=f"u1_{suffix}",
            title="First Light",
            artist=unique_artist,
            duration=206,
            uploader_id=user_id,
        )
        t2 = Track(
            file_id=f"f2_{suffix}",
            file_unique_id=f"u2_{suffix}",
            title="Infiltration",
            artist=unique_artist,
            duration=191,
            uploader_id=user_id,
        )
        t3 = Track(
            file_id=f"f3_{suffix}",
            file_unique_id=f"u3_{suffix}",
            title="Extra Disc Track",
            artist=unique_artist,
            duration=150,
            uploader_id=user_id,
        )
        session.add_all([t1, t2, t3])
        await session.commit()
        t1_id, t2_id, t3_id = t1.id, t2.id, t3.id

    await service.assign_track_to_album(t1_id, album_id, track_number=2)
    # Background enrichment attempt with overwrite_track_number=False must NOT move t1 to position 5
    await service.assign_track_to_album(t1_id, album_id, track_number=5, overwrite_track_number=False)
    # Real track 5 must land cleanly on 5
    await service.assign_track_to_album(t2_id, album_id, track_number=5)
    # Different track colliding on position 5 must be placed at end (6), not dropped
    await service.assign_track_to_album(t3_id, album_id, track_number=5)

    async with get_session() as session:
        at1 = await session.scalar(select(AlbumTrack).where(AlbumTrack.album_id == album_id, AlbumTrack.track_id == t1_id))
        at2 = await session.scalar(select(AlbumTrack).where(AlbumTrack.album_id == album_id, AlbumTrack.track_id == t2_id))
        at3 = await session.scalar(select(AlbumTrack).where(AlbumTrack.album_id == album_id, AlbumTrack.track_id == t3_id))
        assert at1.track_number == 2
        assert at2.track_number == 5
        assert at3.track_number == 6


@pytest.mark.asyncio
async def test_lastfm_circuit_breaker_on_pro_required():
    """LastFmClient disables itself for session on HTTP 403 error 33 (Pro Required)."""
    from unittest.mock import MagicMock
    from bot.services.enrichment.lastfm import LastFmClient

    client = LastFmClient()
    client._api_key = "dummy_key"
    assert client.is_configured is True

    mock_resp = MagicMock()
    mock_resp.status = 403
    mock_resp.text = AsyncMock(return_value='{"message":"Pro Required","error":33}')

    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_resp
    mock_cm.__aexit__.return_value = None

    mock_sess = MagicMock()
    mock_sess.closed = False
    mock_sess.get.return_value = mock_cm

    with patch.object(client, "_get_session", new=AsyncMock(return_value=mock_sess)):
        res1 = await client._request("track.getInfo", {"artist": "A", "track": "B"})
        assert res1 is None
        assert client._pro_blocked is True
        assert client.is_configured is False

        # Subsequent calls should short-circuit without HTTP call
        res2 = await client._request("track.getTopTags", {"artist": "A", "track": "B"})
        assert res2 is None
        assert mock_sess.get.call_count == 1


def test_audio_resolver_ydl_opts_includes_pot_and_cookies(tmp_path):
    """AudioResolver._get_ydl_opts passes bgutilhttp PO-token and cookiefile when configured."""
    from types import SimpleNamespace
    from bot.services.ingestion.audio_resolver import AudioResolver

    cookies = tmp_path / "cookies.txt"
    cookies.write_text("# Netscape HTTP Cookie File\n")

    fake_settings = SimpleNamespace(
        ytdlp_timeout=30,
        ytdlp_pot_base_url="http://172.18.0.1:4416",
        ytdlp_cookies_file=str(cookies),
    )

    resolver = AudioResolver()
    with patch("bot.services.ingestion.audio_resolver.get_settings", return_value=fake_settings), \
         patch("bot.services.ingestion.audio_resolver.get_proxy_url", return_value="http://172.18.0.1:10809"):
        opts = resolver._get_ydl_opts()

    assert opts["proxy"] == "http://172.18.0.1:10809"
    assert opts["cookiefile"] == str(cookies)
    assert opts["extractor_args"]["youtubepot-bgutilhttp"]["base_url"] == ["http://172.18.0.1:4416"]
    assert opts["extractor_args"]["youtube"]["player_client"] == ["mweb", "web"]


def test_audio_resolver_ranks_fallout3_above_new_vegas():
    """
    When target album is 'Fallout 3 (Original Game Soundtrack)',
    official Fallout 3 YouTube track beats Fallout New Vegas (both YouTube and SoundCloud).
    """
    from bot.services.ingestion.audio_resolver import AudioResolver
    from bot.services.ingestion.base import TrackMetadata

    resolver = AudioResolver()
    target = TrackMetadata(
        provider_name="spotify",
        url="https://open.spotify.com/track/123",
        title="Main Title",
        artist="Inon Zur,\xa0Fallout",
        album="Fallout 3 (Original Game Soundtrack)",
        duration=125,
    )

    candidates = [
        {
            "id": "sc1",
            "webpage_url": "https://soundcloud.com/idk/inon-zur-main-title",
            "title": "Inon Zur - Main Title (Fallout New Vegas)",
            "uploader": "idk",
            "duration": 124,
        },
        {
            "id": "QTw6EONlwZU",
            "webpage_url": "https://www.youtube.com/watch?v=QTw6EONlwZU",
            "title": "Main Title",
            "uploader": "Inon Zur",
            "duration": 125,
            "description": "Provided to YouTube by Republic of Music Main Title · Inon Zur · Fallout Fallout New Vegas ℗ Bethesda",
        },
        {
            "id": "zaCdY1mfctw",
            "webpage_url": "https://www.youtube.com/watch?v=zaCdY1mfctw",
            "title": "Main Title",
            "uploader": "Inon Zur",
            "duration": 125,
            "description": "Provided to YouTube by Republic of Music Main Title · Inon Zur · Fallout Fallout 3 ℗ Bethesda",
        },
    ]

    ranked = resolver._rank_candidates(target, candidates, exclude_urls=set())
    assert len(ranked) == 3
    assert ranked[0]["id"] == "zaCdY1mfctw"
    assert ranked[0]["_penalty"] < ranked[1]["_penalty"]
    assert ranked[2]["id"] == "sc1"


def test_audio_resolver_ytmusic_structured_album_and_label_safety():
    """
    1. Structured ytmusicapi candidates rank Fallout 3 above Fallout New Vegas and third-party covers.
    2. Copyright/label text after '℗' in description (e.g. 'Dark Horse Records' for album 'Dark Matter')
       does NOT cause false penalties.
    3. Year/tag parentheticals like '(2024)' or '(Free Download)' are not penalized as mismatched albums.
    """
    from bot.services.ingestion.audio_resolver import AudioResolver
    from bot.services.ingestion.base import TrackMetadata

    resolver = AudioResolver()

    # Case 1: ytmusicapi conversion + ranking
    ytm_raw_f3 = {
        "videoId": "zaCdY1mfctw",
        "resultType": "song",
        "title": "Main Title",
        "artists": [{"name": "Inon Zur"}, {"name": "Fallout"}],
        "album": {"name": "Fallout 3 (Original Game Soundtrack)"},
        "duration_seconds": 125,
        "views": "323K",
    }
    ytm_raw_fnv = {
        "videoId": "QTw6EONlwZU",
        "resultType": "song",
        "title": "Main Title",
        "artists": [{"name": "Inon Zur"}, {"name": "Fallout"}],
        "album": {"name": "Fallout New Vegas (Original Game Soundtrack)"},
        "duration_seconds": 125,
        "views": "500K",
    }
    ytm_raw_cover = {
        "videoId": "cover1",
        "resultType": "song",
        "title": "Main Title",
        "artists": [{"name": "AYDUmusic"}],
        "album": {"name": "Fallout 3 (Original Game Soundtrack)"},
        "duration_seconds": 125,
        "views": "900K",
    }
    c_f3 = resolver._ytm_result_to_candidate(ytm_raw_f3)
    c_fnv = resolver._ytm_result_to_candidate(ytm_raw_fnv)
    c_cov = resolver._ytm_result_to_candidate(ytm_raw_cover)

    target_f3 = TrackMetadata(
        provider_name="spotify",
        url="https://open.spotify.com/track/123",
        title="Main Title",
        artist="Inon Zur",
        album="Fallout 3 (Original Game Soundtrack)",
        duration=125,
    )
    ranked_f3 = resolver._rank_candidates(target_f3, [c_cov, c_fnv, c_f3], exclude_urls=set())
    assert ranked_f3[0]["id"] == "zaCdY1mfctw"
    assert ranked_f3[1]["id"] == "QTw6EONlwZU"
    assert ranked_f3[2]["id"] == "cover1"

    # Case 2: Dark Matter album with 'Dark Horse Records' in copyright tail
    target_dm = TrackMetadata(
        provider_name="spotify",
        url="https://open.spotify.com/track/456",
        title="Dark Matter",
        artist="Some Band",
        album="Dark Matter",
        duration=200,
    )
    c_dm_official = {
        "id": "dm1",
        "webpage_url": "https://www.youtube.com/watch?v=dm1",
        "title": "Dark Matter",
        "uploader": "Some Band - Topic",
        "duration": 200,
        "description": "Provided to YouTube by Distro · Dark Matter · Some Band ℗ 2024 Dark Horse Records",
    }
    c_dm_year = {
        "id": "dm2",
        "webpage_url": "https://soundcloud.com/someband/dark-matter",
        "title": "Dark Matter (2024) [Free Download]",
        "uploader": "Some Band",
        "duration": 200,
    }
    ranked_dm = resolver._rank_candidates(target_dm, [c_dm_year, c_dm_official], exclude_urls=set())
    assert ranked_dm[0]["id"] == "dm1"
    # Official topic should have a strong negative penalty (no false +200 label penalty)
    assert ranked_dm[0]["_penalty"] < -80.0
    # Year/Free Download should not receive +80 parenthetical penalty
    assert ranked_dm[1]["_penalty"] < 0.0



