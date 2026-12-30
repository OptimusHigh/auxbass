"""
Tests for community-curated albums, sequel matching protection, auto-draft builder,
artist curator filtering, voting, and forking.
"""
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from shared.models import Base, User, Track, TrackEnrichment, UserLibrary, Album, LibrarySource
from shared.matching import fuzzy_match_album, normalize_artist, ALBUM_MATCH_THRESHOLD
from api.schemas.common import TelegramUser
from api.schemas.albums import AlbumAutoDraftRequest, AlbumCreateRequest, AlbumUpdateRequest


@pytest_asyncio.fixture
async def community_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async with session_maker() as session:
        u1 = User(id=101, username="curator1", first_name="Curator", last_name="One")
        u2 = User(id=102, username="curator2", first_name="Curator", last_name="Two")
        session.add_all([u1, u2])

        t1 = Track(
            id=1,
            file_id="f1",
            file_unique_id="fu1",
            title="laperouse",
            artist="Kai Angel",
            normalized_artist=normalize_artist("Kai Angel"),
            duration=129,
            uploader_id=101,
            is_public=True,
        )
        t2 = Track(
            id=2,
            file_id="f2",
            file_unique_id="fu2",
            title="aimed u up",
            artist="Kai Angel",
            normalized_artist=normalize_artist("Kai Angel"),
            duration=140,
            uploader_id=101,
            is_public=True,
        )
        t3 = Track(
            id=3,
            file_id="f3",
            file_unique_id="fu3",
            title="RIOT (Live in Moscow)",
            artist="Kai Angel",
            normalized_artist=normalize_artist("Kai Angel"),
            duration=155,
            uploader_id=102,
            is_public=True,
        )
        t4 = Track(
            id=4,
            file_id="f4",
            file_unique_id="fu4",
            title="SPRAY",
            artist="Aarne & Kai Angel & 9mice",
            normalized_artist=normalize_artist("Aarne & Kai Angel & 9mice"),
            duration=160,
            uploader_id=101,
            is_public=True,
        )
        session.add_all([t1, t2, t3, t4])
        await session.flush()

        session.add_all([
            TrackEnrichment(track_id=1, album_name="ANGEL MAY CRY 2", track_number=1, cover_url="https://ex/amc2.jpg"),
            TrackEnrichment(track_id=2, album_name="ANGEL MAY CRY 2", track_number=2, cover_url="https://ex/amc2.jpg"),
            UserLibrary(user_id=101, track_id=1, source=LibrarySource.UPLOADED),
            UserLibrary(user_id=101, track_id=2, source=LibrarySource.UPLOADED),
            UserLibrary(user_id=102, track_id=3, source=LibrarySource.UPLOADED),
        ])
        await session.commit()

    yield session_maker
    await engine.dispose()


def test_fuzzy_match_album_does_not_merge_sequels():
    """Sequels like 'ANGEL MAY CRY' and 'ANGEL MAY CRY 2' must never merge."""
    score = fuzzy_match_album("ANGEL MAY CRY", "ANGEL MAY CRY 2")
    assert score < ALBUM_MATCH_THRESHOLD

    score_roman = fuzzy_match_album("Heavy Metal", "Heavy Metal II")
    assert score_roman < ALBUM_MATCH_THRESHOLD

    # Same album with Deluxe edition still matches
    score_deluxe = fuzzy_match_album("GOD SYSTEM", "GOD SYSTEM (Deluxe)")
    assert score_deluxe >= 0.7


@pytest.mark.asyncio
async def test_community_album_auto_draft_create_vote_fork_and_artist_filter(community_db):
    from api.routers.albums import (
        build_album_auto_draft,
        create_community_album,
        update_community_album,
        toggle_album_vote,
        fork_community_album,
    )
    from api.routers.artists import get_artist_info

    u1 = TelegramUser(id=101, first_name="Curator", username="curator1")
    u2 = TelegramUser(id=102, first_name="Curator2", username="curator2")

    async with community_db() as session:
        # 1. Auto-draft by enrichment tags (external tracklist mocked empty)
        draft = await build_album_auto_draft(
            AlbumAutoDraftRequest(
                artist="Kai Angel",
                name="ANGEL MAY CRY 2",
                kind="album",
                use_external_tracklist=False,
            ),
            user=u1,
            db=session,
        )
        assert [t.track_id for t in draft.tracks] == [1, 2]
        assert len(draft.available_artist_tracks) >= 3

        # 2. Auto-draft for live compilation picks live tracks
        live_draft = await build_album_auto_draft(
            AlbumAutoDraftRequest(
                artist="Kai Angel",
                kind="live",
                use_external_tracklist=False,
            ),
            user=u2,
            db=session,
        )
        assert [t.track_id for t in live_draft.tracks] == [3]

        # 3. Curator 1 publishes AMC2, Curator 2 publishes Live compilation
        alb1 = await create_community_album(
            AlbumCreateRequest(
                name="ANGEL MAY CRY 2",
                artist="Kai Angel",
                kind="album",
                status="published",
                description="Полная чистая сборка",
                release_date="2023-07-07",
                track_ids=[1, 2],
            ),
            user=u1,
            db=session,
        )
        assert alb1.creator_id == 101
        assert alb1.description == "Полная чистая сборка"
        assert alb1.track_count == 2

        alb2 = await create_community_album(
            AlbumCreateRequest(
                name="Moscow Live Tape",
                artist="Kai Angel",
                kind="live",
                status="published",
                description="Запись концерта",
                track_ids=[3],
            ),
            user=u2,
            db=session,
        )
        assert alb2.kind == "live"

        # 4. Feature album by Aarne should land in appears_on_albums, NOT primary albums
        feature_alb = await create_community_album(
            AlbumCreateRequest(
                name="AA LANGUAGE 2",
                artist="Aarne",
                kind="album",
                status="published",
                track_ids=[4],
            ),
            user=u1,
            db=session,
        )
        assert feature_alb.id > 0

        # 5. Upvote and check curator switching on artist page
        vote_res = await toggle_album_vote(alb2.id, user=u1, db=session)
        assert vote_res["upvotes_count"] == 1
        assert vote_res["is_upvoted"] is True

        with patch("api.routers.artists.lastfm_client.get_artist_top_tags", new=AsyncMock(return_value=[])):
            info_all = await get_artist_info("Kai Angel", scope="global", user=u1, db=session)
            assert len(info_all.albums) == 2
            assert len(info_all.curators) == 2
            assert [a.id for a in info_all.appears_on_albums] == [feature_alb.id]

            info_u2 = await get_artist_info("Kai Angel", scope="global", curator_id=102, user=u1, db=session)
            assert len(info_u2.albums) == 1
            assert info_u2.albums[0].id == alb2.id

            info_live = await get_artist_info("Kai Angel", scope="global", kind="live", user=u1, db=session)
            assert len(info_live.albums) == 1
            assert info_live.albums[0].id == alb2.id

        # 6. Fork and publish edited copy by Curator 1
        forked = await fork_community_album(alb2.id, user=u1, db=session)
        assert forked.status == "published"
        assert forked.forked_from_id == alb2.id
        assert forked.creator_id == 101

        updated = await update_community_album(
            forked.id,
            AlbumUpdateRequest(
                name="Moscow Live Tape (Remaster)",
                status="published",
                track_ids=[3, 1],
            ),
            user=u1,
            db=session,
        )
        assert updated.status == "published"
        assert updated.track_count == 2


@pytest.mark.asyncio
async def test_ghost_album_slot_candidates_and_auto_fork_bind(community_db):
    """
    Clicking a ghost slot finds matching tracks from DB (and supports search q),
    and binding a track to a slot on an unowned ghost album auto-forks it into
    the user's own community assembly without mutating the base ghost album.
    """
    from api.routers.albums import (
        get_slot_candidates,
        bind_album_slot,
        add_ghost_slot,
        get_album,
    )
    from api.schemas.albums import GhostSlotBindRequest, GhostSlotAddRequest

    u1 = TelegramUser(id=101, first_name="Curator", username="curator1")
    u2 = TelegramUser(id=102, first_name="Curator2", username="curator2")

    async with community_db() as session:
        import json
        ghost = Album(
            name="ANGEL MAY CRY 2",
            artist="Kai Angel",
            normalized_name="angel may cry 2",
            normalized_artist="kai angel",
            creator_id=None,
            status="published",
            is_official=True,
            total_tracks=2,
            full_tracklist=json.dumps([
                {"track_number": 1, "title": "laperouse", "artist": "Kai Angel", "duration": 129},
                {"track_number": 2, "title": "aimed u up", "artist": "Kai Angel", "duration": 140},
            ]),
        )
        session.add(ghost)
        await session.commit()
        ghost_id = ghost.id

        # 1. Candidates for ghost slot #1 rank 'laperouse' (id=1) first
        cands = await get_slot_candidates(ghost_id, track_number=1, title="laperouse", q=None, limit=20, user=u1, db=session)
        assert len(cands) >= 1
        assert cands[0].track.id == 1
        assert cands[0].match_reason == "exact_title"

        # 2. Live search q finds track #3 ('RIOT (Live in Moscow)')
        q_cands = await get_slot_candidates(ghost_id, track_number=2, title=None, q="RIOT", limit=20, user=u2, db=session)
        assert any(c.track.id == 3 for c in q_cands)

        # 3. User 2 binds track #1 to slot #1 -> auto-forks into User 2's assembly
        bound = await bind_album_slot(
            ghost_id,
            GhostSlotBindRequest(track_number=1, track_id=1),
            user=u2,
            db=session,
        )
        assert bound.id != ghost_id
        assert bound.creator_id == 102
        assert bound.forked_from_id == ghost_id
        assert bound.full_tracklist[0].track_id == 1
        assert bound.full_tracklist[1].track_id is None

        # Base ghost album remains untouched (still creator_id=None and 0 bound tracks)
        base_ghost = await get_album(ghost_id, scope="global", user=u1, db=session)
        assert base_ghost.creator_id is None
        assert base_ghost.full_tracklist[0].track_id is None

        # 4. Adding a new ghost slot appends position #3 on user 2's assembly
        extended = await add_ghost_slot(
            bound.id,
            GhostSlotAddRequest(title="Bonus Live Track"),
            user=u2,
            db=session,
        )
        assert len(extended.full_tracklist) == 3
        assert extended.full_tracklist[2].title == "Bonus Live Track"


@pytest.mark.asyncio
async def test_auto_draft_deduplicates_track_clones_and_prefers_streamable(community_db):
    """
    Auto-draft must pick only ONE copy per song (never dumping duplicate uploads
    like 'DG Jeans' + 'DG JEANS') and prefer streamable MP3 over non-streamable FLAC.
    """
    from api.routers.albums import build_album_auto_draft

    u1 = TelegramUser(id=101, first_name="Curator", username="curator1")

    async with community_db() as session:
        t_flac = Track(
            id=201,
            file_id="f201",
            file_unique_id="fu201",
            title="DG JEANS",
            artist="Bladee",
            normalized_artist="bladee",
            mime_type="audio/flac",
            file_size=35 * 1024 * 1024,
            duration=104,
            uploader_id=101,
            is_public=True,
        )
        t_mp3 = Track(
            id=202,
            file_id="f202",
            file_unique_id="fu202",
            title="DG Jeans",
            artist="Bladee",
            normalized_artist="bladee",
            mime_type="audio/mpeg",
            file_size=4 * 1024 * 1024,
            duration=103,
            uploader_id=101,
            is_public=True,
        )
        t_clone2 = Track(
            id=203,
            file_id="f203",
            file_unique_id="fu203",
            title="Feel Like",
            artist="Bladee",
            normalized_artist="bladee",
            mime_type="audio/mpeg",
            file_size=3 * 1024 * 1024,
            duration=94,
            uploader_id=101,
            is_public=True,
        )
        t_clone2_dup = Track(
            id=204,
            file_id="f204",
            file_unique_id="fu204",
            title="FEEL LIKE",
            artist="Bladee",
            normalized_artist="bladee",
            mime_type="audio/mpeg",
            file_size=3 * 1024 * 1024,
            duration=94,
            uploader_id=101,
            is_public=True,
        )
        session.add_all([t_flac, t_mp3, t_clone2, t_clone2_dup])
        await session.flush()
        session.add_all([
            TrackEnrichment(track_id=201, album_name="ICEDANCER", track_number=1),
            TrackEnrichment(track_id=202, album_name="ICEDANCER", track_number=1),
            TrackEnrichment(track_id=203, album_name="ICEDANCER", track_number=2),
            TrackEnrichment(track_id=204, album_name="ICEDANCER", track_number=2),
        ])
        await session.commit()

        draft = await build_album_auto_draft(
            AlbumAutoDraftRequest(
                artist="Bladee",
                name="ICEDANCER",
                kind="album",
                use_external_tracklist=False,
            ),
            user=u1,
            db=session,
        )
        picked_ids = [item.track_id for item in draft.tracks]
        assert len(picked_ids) == 2
        assert 202 in picked_ids  # streamable MP3 preferred over FLAC 201
        assert 201 not in picked_ids
        assert sum(1 for tid in picked_ids if tid in (203, 204)) == 1
