"""
TG Player API v2 - Albums Router

Album-related endpoints.
Filters out singles (albums with <2 tracks) and shows full tracklist with missing tracks.
"""
import json
import logging
from typing import Optional, List
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy import select, func, desc, asc, or_, and_, delete, String
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from shared.database import get_db
from shared.models import (
    Track, Album, AlbumTrack, AlbumVote, UserLibrary, User, UserChannel,
    TrackTag, TrackEnrichment, utcnow
)
from shared.matching import (
    normalize_artist, normalize_title, fuzzy_match_title,
    normalize_album, fuzzy_match_artist, fuzzy_match_album,
    ARTIST_MATCH_THRESHOLD, TITLE_MATCH_THRESHOLD, ALBUM_MATCH_THRESHOLD
)
from shared.images import crop_image_to_square

from api.routers.auth import get_current_user
from api.utils.bot_helpers import get_bot as _get_bot
from api.utils.responses import streamable_track_filter, album_to_response, track_to_response
from api.schemas.albums import (
    AlbumResponse,
    AlbumDetailResponse,
    AlbumsListResponse,
    AlbumTracklistItem,
    AlbumResolveResponse,
    AlbumAutoDraftRequest,
    AlbumAutoDraftResponse,
    AlbumDraftCandidateTrack,
    AlbumCreateRequest,
    AlbumUpdateRequest,
    GhostTrackCandidate,
    GhostSlotBindRequest,
    GhostSlotAddRequest,
    GhostDiscoverRequest,
    GhostCreateFromDeezerRequest,
)
from api.schemas.common import TelegramUser
from bot.services.albums import album_service
from aiogram.types import BufferedInputFile

logger = logging.getLogger(__name__)

_COVER_MAGIC_BYTES = {
    b"\xff\xd8\xff": "jpg",
    b"\x89PNG\r\n\x1a\n": "png",
    b"GIF87a": "gif",
    b"GIF89a": "gif",
    b"RIFF": "webp",
}


router = APIRouter(tags=["Albums"])

# Minimum tracks in user's library to show album (filters out singles)
MIN_USER_TRACKS_FOR_ALBUM = 2


async def get_albums_tags(
    db: AsyncSession,
    album_ids: list[int],
    limit_per_album: int = 4,
) -> dict[int, list[str]]:
    """
    Get top tags for a list of album IDs.
    Aggregates from TrackTag (user & Last.fm) and TrackEnrichment.genre of album tracks.
    Returns dict mapping album_id -> list of top tags.
    """
    if not album_ids:
        return {}

    tags_by_album: dict[int, list[str]] = defaultdict(list)
    seen_by_album: dict[int, set[str]] = defaultdict(set)

    # 1. Fetch top tags from TrackTag via AlbumTrack
    query = (
        select(AlbumTrack.album_id, TrackTag.tag, func.count(TrackTag.id).label("cnt"))
        .join(TrackTag, TrackTag.track_id == AlbumTrack.track_id)
        .where(AlbumTrack.album_id.in_(album_ids))
        .group_by(AlbumTrack.album_id, TrackTag.tag)
        .order_by(desc("cnt"))
    )
    result = await db.execute(query)
    for album_id, tag, _ in result.all():
        if not album_id or not tag:
            continue
        tag_lower = tag.lower().strip()
        if tag_lower and tag_lower not in seen_by_album[album_id]:
            if len(tags_by_album[album_id]) < limit_per_album:
                seen_by_album[album_id].add(tag_lower)
                tags_by_album[album_id].append(tag)

    # 2. Check TrackEnrichment.genre for albums with room
    missing = [aid for aid in album_ids if len(tags_by_album[aid]) < limit_per_album]
    if missing:
        genre_query = (
            select(AlbumTrack.album_id, TrackEnrichment.genre, func.count(TrackEnrichment.id).label("cnt"))
            .join(TrackEnrichment, TrackEnrichment.track_id == AlbumTrack.track_id)
            .where(AlbumTrack.album_id.in_(missing))
            .where(TrackEnrichment.genre.is_not(None))
            .where(TrackEnrichment.genre != "")
            .group_by(AlbumTrack.album_id, TrackEnrichment.genre)
            .order_by(desc("cnt"))
        )
        genre_result = await db.execute(genre_query)
        for album_id, genre, _ in genre_result.all():
            if not album_id or not genre:
                continue
            g_lower = genre.lower().strip()
            if g_lower and g_lower not in seen_by_album[album_id]:
                if len(tags_by_album[album_id]) < limit_per_album:
                    seen_by_album[album_id].add(g_lower)
                    tags_by_album[album_id].append(genre.lower())

    return dict(tags_by_album)


def _visible_album_filter(viewer_id: Optional[int]):
    """Published/verified albums are visible globally; drafts are visible only to their creator."""
    if viewer_id is not None:
        return or_(Album.status != "draft", Album.creator_id == viewer_id)
    return Album.status != "draft"


async def _get_upvoted_album_ids(db: AsyncSession, user_id: int, album_ids: list[int]) -> set[int]:
    if not album_ids or not user_id:
        return set()
    res = await db.execute(
        select(AlbumVote.album_id).where(
            AlbumVote.user_id == user_id,
            AlbumVote.album_id.in_(album_ids),
        )
    )
    return {row[0] for row in res.all()}


@router.get("", response_model=AlbumsListResponse)
async def get_my_albums(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    search: Optional[str] = None,
    artist: Optional[str] = None,
    kind: Optional[str] = None,
    sort_by: str = Query("name", pattern="^(name|artist|release_date|track_count|upvotes)$"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    min_tracks: int = Query(MIN_USER_TRACKS_FOR_ALBUM, ge=1, description="Minimum tracks in library to show album"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get albums from user's library plus albums curated by the user.
    """
    # Subquery: album IDs with track count >= min_tracks in user's library
    album_track_counts = (
        select(
            AlbumTrack.album_id,
            func.count(AlbumTrack.track_id).label("track_count")
        )
        .join(UserLibrary, UserLibrary.track_id == AlbumTrack.track_id)
        .where(UserLibrary.user_id == user.id)
        .group_by(AlbumTrack.album_id)
        .having(func.count(AlbumTrack.track_id) >= min_tracks)
        .subquery()
    )

    total_assembly_counts = (
        select(
            AlbumTrack.album_id,
            func.count(AlbumTrack.track_id).label("all_track_count")
        )
        .group_by(AlbumTrack.album_id)
        .subquery()
    )
    
    # Include both albums matching user's library tracks AND assemblies created by the user
    query = (
        select(
            Album,
            func.coalesce(album_track_counts.c.track_count, total_assembly_counts.c.all_track_count, 0).label("eff_count")
        )
        .outerjoin(album_track_counts, Album.id == album_track_counts.c.album_id)
        .outerjoin(total_assembly_counts, Album.id == total_assembly_counts.c.album_id)
        .options(selectinload(Album.creator))
        .where(or_(album_track_counts.c.album_id.is_not(None), Album.creator_id == user.id))
    )
    count_query = (
        select(func.count(Album.id))
        .outerjoin(album_track_counts, Album.id == album_track_counts.c.album_id)
        .where(or_(album_track_counts.c.album_id.is_not(None), Album.creator_id == user.id))
    )
    
    # Apply search
    if search:
        search_clean = search.lstrip('#').strip()
        search_term = f"%{search_clean}%"

        tag_album_ids = (
            select(AlbumTrack.album_id)
            .join(TrackTag, TrackTag.track_id == AlbumTrack.track_id)
            .where(TrackTag.tag.ilike(search_term))
        )
        genre_album_ids = (
            select(AlbumTrack.album_id)
            .join(TrackEnrichment, TrackEnrichment.track_id == AlbumTrack.track_id)
            .where(or_(
                TrackEnrichment.genre.ilike(search_term),
                func.cast(TrackEnrichment.tags, String).ilike(search_term)
            ))
        )

        search_filter = or_(
            Album.name.ilike(search_term),
            Album.artist.ilike(search_term),
            Album.description.ilike(search_term),
            Album.id.in_(tag_album_ids),
            Album.id.in_(genre_album_ids),
        )
        query = query.where(search_filter)
        count_query = count_query.where(search_filter)
    
    # Apply artist / kind filters
    if artist:
        query = query.where(Album.artist.ilike(artist))
        count_query = count_query.where(Album.artist.ilike(artist))
    if kind:
        query = query.where(Album.kind == kind)
        count_query = count_query.where(Album.kind == kind)
    
    # Count total
    total = await db.scalar(count_query) or 0
    
    # Sorting - add secondary sort by ID for stable pagination
    if sort_by == "artist":
        sort_column = Album.artist
    elif sort_by == "release_date":
        sort_column = Album.release_date
    elif sort_by == "track_count":
        sort_column = func.coalesce(album_track_counts.c.track_count, total_assembly_counts.c.all_track_count, 0)
    elif sort_by == "upvotes":
        sort_column = Album.upvotes_count
    else:
        sort_column = Album.name
    
    if sort_order == "desc":
        query = query.order_by(desc(sort_column).nullslast(), desc(Album.id))
    else:
        query = query.order_by(asc(sort_column).nullsfirst(), asc(Album.id))
    
    # Pagination
    query = query.offset(offset).limit(limit)
    
    result = await db.execute(query)
    rows = result.all()
    
    # Build response - track counts and tags are included
    album_ids = [album.id for album, _ in rows]
    album_tags_map = await get_albums_tags(db, album_ids)
    upvoted_ids = await _get_upvoted_album_ids(db, user.id, album_ids)
    items = [
        album_to_response(
            album,
            track_count,
            tags=album_tags_map.get(album.id),
            viewer_id=user.id,
            is_upvoted=album.id in upvoted_ids,
        )
        for album, track_count in rows
    ]
    
    return AlbumsListResponse(
        items=items,
        total=total,
        offset=offset,
        limit=limit,
    )


# ============== Global Library ==============

@router.get("/global", response_model=AlbumsListResponse)
async def get_global_albums(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    search: Optional[str] = None,
    artist: Optional[str] = None,
    kind: Optional[str] = None,
    creator_id: Optional[int] = None,
    sort_by: str = Query("upvotes", pattern="^(name|artist|release_date|track_count|upvotes)$"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    min_tracks: int = Query(1, ge=1, description="Minimum tracks to show album"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get published/verified albums from global public library.
    Supports filtering by artist, kind, creator_id, and sorting by upvotes.
    """
    # Subquery: album IDs with public track count >= min_tracks
    album_track_counts = (
        select(
            AlbumTrack.album_id,
            func.count(AlbumTrack.track_id).label("track_count")
        )
        .join(Track, Track.id == AlbumTrack.track_id)
        .where(Track.is_public == True)
        .where(Track.is_unavailable == False)
        .group_by(AlbumTrack.album_id)
        .having(func.count(AlbumTrack.track_id) >= min_tracks)
        .subquery()
    )
    
    # Base query - join with filtered album IDs, exclude drafts from other users
    vis_filter = _visible_album_filter(user.id)
    query = (
        select(Album, album_track_counts.c.track_count)
        .join(album_track_counts, Album.id == album_track_counts.c.album_id)
        .options(selectinload(Album.creator))
        .where(vis_filter)
    )
    count_query = (
        select(func.count(Album.id))
        .join(album_track_counts, Album.id == album_track_counts.c.album_id)
        .where(vis_filter)
    )
    
    # Apply search
    if search:
        search_clean = search.lstrip('#').strip()
        search_term = f"%{search_clean}%"

        tag_album_ids = (
            select(AlbumTrack.album_id)
            .join(TrackTag, TrackTag.track_id == AlbumTrack.track_id)
            .where(TrackTag.tag.ilike(search_term))
        )
        genre_album_ids = (
            select(AlbumTrack.album_id)
            .join(TrackEnrichment, TrackEnrichment.track_id == AlbumTrack.track_id)
            .where(or_(
                TrackEnrichment.genre.ilike(search_term),
                func.cast(TrackEnrichment.tags, String).ilike(search_term)
            ))
        )

        search_filter = or_(
            Album.name.ilike(search_term),
            Album.artist.ilike(search_term),
            Album.description.ilike(search_term),
            Album.id.in_(tag_album_ids),
            Album.id.in_(genre_album_ids),
        )
        query = query.where(search_filter)
        count_query = count_query.where(search_filter)
    
    # Apply artist / kind / creator filters
    if artist:
        norm_art = normalize_artist(artist)
        artist_filter = or_(Album.normalized_artist == norm_art, Album.artist.ilike(f"%{artist}%"))
        query = query.where(artist_filter)
        count_query = count_query.where(artist_filter)
    if kind:
        query = query.where(Album.kind == kind)
        count_query = count_query.where(Album.kind == kind)
    if creator_id is not None:
        query = query.where(Album.creator_id == creator_id)
        count_query = count_query.where(Album.creator_id == creator_id)
    
    # Count total
    total = await db.scalar(count_query) or 0
    
    # Sorting - add secondary sort by ID for stable pagination
    if sort_by == "artist":
        sort_column = Album.artist
    elif sort_by == "release_date":
        sort_column = Album.release_date
    elif sort_by == "track_count":
        sort_column = album_track_counts.c.track_count
    elif sort_by == "upvotes":
        sort_column = Album.upvotes_count
    else:
        sort_column = Album.name
    
    if sort_order == "desc":
        query = query.order_by(desc(Album.is_official), desc(sort_column).nullslast(), desc(Album.id))
    else:
        query = query.order_by(desc(Album.is_official), asc(sort_column).nullsfirst(), asc(Album.id))
    
    # Pagination
    query = query.offset(offset).limit(limit)
    
    result = await db.execute(query)
    rows = result.all()
    
    # Build response
    album_ids = [album.id for album, _ in rows]
    album_tags_map = await get_albums_tags(db, album_ids)
    upvoted_ids = await _get_upvoted_album_ids(db, user.id, album_ids)
    items = [
        album_to_response(
            album,
            track_count,
            tags=album_tags_map.get(album.id),
            viewer_id=user.id,
            is_upvoted=album.id in upvoted_ids,
        )
        for album, track_count in rows
    ]
    
    return AlbumsListResponse(
        items=items,
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/resolve", response_model=AlbumResolveResponse)
async def resolve_album(
    track_id: Optional[int] = Query(None, description="Track ID to resolve album for"),
    album_name: Optional[str] = Query(None, description="Album name"),
    artist: Optional[str] = Query(None, description="Artist name"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Resolve or dynamically create an album for a track or by album name/artist.
    Ensures album navigation always succeeds even if the album was not pre-created or linked.
    """
    if not isinstance(track_id, int):
        track_id = None
    if not isinstance(album_name, str):
        album_name = None
    if not isinstance(artist, str):
        artist = None

    target_track = None
    if track_id:
        # 1. Check if track is already linked to an album
        res = await db.execute(
            select(AlbumTrack.album_id, Album.name, Album.artist)
            .join(Album, Album.id == AlbumTrack.album_id)
            .where(AlbumTrack.track_id == track_id)
        )
        row = res.first()
        if row:
            return AlbumResolveResponse(album_id=row[0], name=row[1], artist=row[2])

        # 2. Try auto_assign_album_from_enrichment
        target_track = await db.scalar(
            select(Track)
            .options(selectinload(Track.enrichment))
            .where(Track.id == track_id)
        )
        if target_track:
            assigned_id = await album_service.auto_assign_album_from_enrichment(track_id)
            if assigned_id:
                album = await db.get(Album, assigned_id)
                if album:
                    return AlbumResolveResponse(album_id=album.id, name=album.name, artist=album.artist)

            if not album_name and target_track.enrichment and target_track.enrichment.album_name:
                album_name = target_track.enrichment.album_name
            if not artist:
                artist = target_track.artist

    if not album_name or not album_name.strip():
        raise HTTPException(status_code=404, detail="Album name not specified or found")

    album_name = album_name.strip()
    norm_album = normalize_album(album_name)

    # 3. Look up existing album by Deezer album ID if available on track
    if target_track and target_track.enrichment and target_track.enrichment.deezer_album_id:
        album_by_dz = await db.scalar(
            select(Album).where(Album.deezer_album_id == target_track.enrichment.deezer_album_id)
        )
        if album_by_dz:
            if track_id:
                await album_service.assign_track_to_album(track_id, album_by_dz.id)
            return AlbumResolveResponse(album_id=album_by_dz.id, name=album_by_dz.name, artist=album_by_dz.artist)

    # 4. Search existing album by normalized name and artist
    query = select(Album).where(Album.normalized_name == norm_album)
    if artist:
        norm_artist = normalize_artist(artist)
        query = query.where(Album.normalized_artist == norm_artist)

    matched_album = await db.scalar(query)

    # 5. If not exact match, try fuzzy matching artist among albums with same normalized_name
    if not matched_album and artist:
        cands = (await db.scalars(select(Album).where(Album.normalized_name == norm_album))).all()
        for cand in cands:
            if fuzzy_match_artist(artist, cand.artist) >= ARTIST_MATCH_THRESHOLD:
                matched_album = cand
                break

    if matched_album:
        if track_id:
            await album_service.assign_track_to_album(track_id, matched_album.id)
        return AlbumResolveResponse(album_id=matched_album.id, name=matched_album.name, artist=matched_album.artist)

    # 6. Create album via album_service
    created_id = await album_service.find_or_create_album(
        album_name=album_name,
        artist_name=artist or "Неизвестный исполнитель"
    )
    if created_id:
        if track_id:
            await album_service.assign_track_to_album(track_id, created_id)
        created_album = await db.get(Album, created_id)
        if created_album:
            return AlbumResolveResponse(album_id=created_album.id, name=created_album.name, artist=created_album.artist)

    raise HTTPException(status_code=404, detail="Album could not be resolved or created")


@router.get("/{album_id}", response_model=AlbumDetailResponse)
async def get_album(
    album_id: int,
    scope: str = Query("library", pattern="^(library|global)$"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get album details with tracks.
    
    scope=library: only user's library tracks (or full assembly tracks if user is creator)
    scope=global: all public tracks from this album
    """
    album = await db.scalar(
        select(Album)
        .options(selectinload(Album.creator))
        .where(Album.id == album_id)
    )
    
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")

    if getattr(album, "status", "published") == "draft" and album.creator_id != user.id:
        raise HTTPException(status_code=404, detail="Album not found")

    # For community-curated albums, default view should show the curated tracklist directly
    is_curated = album.creator_id is not None or bool(album.full_tracklist)
    effective_scope = "global" if (scope == "global" or is_curated) else "library"

    if effective_scope == "global":
        # Get all public tracks from this album
        result = await db.execute(
            select(Track, AlbumTrack)
            .join(AlbumTrack, AlbumTrack.track_id == Track.id)
            .where(
                AlbumTrack.album_id == album_id,
                Track.is_public == True,
                Track.is_unavailable == False
            )
            .options(
                selectinload(Track.enrichment),
                selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
            )
            .order_by(AlbumTrack.track_number.asc().nullslast())
        )
        rows = result.unique().all()
        
        # Get user's library to mark which tracks are in library
        user_lib_result = await db.execute(
            select(UserLibrary.track_id)
            .where(UserLibrary.user_id == user.id)
        )
        user_library_ids = set(row[0] for row in user_lib_result.all())
        
        tracks = [
            track_to_response(track, in_library=track.id in user_library_ids)
            for track, at in rows
        ]
        
        # Build full tracklist for global scope
        full_tracklist = None
        if album.full_tracklist:
            try:
                tracklist_data = json.loads(album.full_tracklist)
                
                # Create lookup by track_number and by exact title
                tracks_by_pos = {}
                tracks_by_exact_title = {}
                for track, at in rows:
                    if at.track_number and at.track_number > 0:
                        tracks_by_pos[at.track_number] = track
                    clean_full = (track.title or "").strip().lower()
                    if clean_full:
                        tracks_by_exact_title[clean_full] = track
                
                full_tracklist = []
                used_track_ids_tl = set()
                for item in tracklist_data:
                    item_title = item.get("title", "")
                    clean_item_title = item_title.strip().lower()
                    item_num = item.get("track_number", 0)
                    
                    # 1) Explicit slot binding by track_number has highest priority
                    matched_track = None
                    if item_num and item_num in tracks_by_pos:
                        matched_track = tracks_by_pos[item_num]
                    elif clean_item_title in tracks_by_exact_title and tracks_by_exact_title[clean_item_title].id not in used_track_ids_tl:
                        matched_track = tracks_by_exact_title[clean_item_title]
                    else:
                        best_match_score = 0.0
                        for track, at in rows:
                            if track.id in used_track_ids_tl:
                                continue
                            score = fuzzy_match_title(item_title, track.title or "")
                            if score >= 0.85 and score > best_match_score:
                                best_match_score = score
                                matched_track = track

                    if matched_track:
                        used_track_ids_tl.add(matched_track.id)
                    
                    effective_duration = (matched_track.duration if matched_track and matched_track.duration else None) or item.get("duration", 0)
                    
                    tracklist_item = AlbumTracklistItem(
                        track_number=item.get("track_number", 0),
                        title=item_title,
                        artist=item.get("artist", ""),
                        duration=effective_duration,
                        deezer_id=item.get("deezer_id"),
                        in_library=matched_track.id in user_library_ids if matched_track else False,
                        track_id=matched_track.id if matched_track else None,
                        track=track_to_response(matched_track, in_library=matched_track.id in user_library_ids) if matched_track else None,
                    )
                    full_tracklist.append(tracklist_item)
            except (json.JSONDecodeError, Exception):
                full_tracklist = None
    else:
        # Library scope: show all album tracks, mark which ones are in user's library
        # First, get ALL tracks from this album (not just user's library)
        all_album_tracks_result = await db.execute(
            select(Track, AlbumTrack)
            .join(AlbumTrack, AlbumTrack.track_id == Track.id)
            .where(
                AlbumTrack.album_id == album_id,
                Track.is_public == True,
                Track.is_unavailable == False
            )
            .options(
                selectinload(Track.enrichment),
                selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
            )
            .order_by(AlbumTrack.track_number.asc().nullslast())
        )
        all_album_rows = all_album_tracks_result.unique().all()
        
        # Get user's library entries for these tracks
        track_ids_in_album = [track.id for track, at in all_album_rows]
        user_lib_result = await db.execute(
            select(UserLibrary)
            .where(
                UserLibrary.user_id == user.id,
                UserLibrary.track_id.in_(track_ids_in_album) if track_ids_in_album else False
            )
        )
        user_lib_entries = {lib.track_id: lib for lib in user_lib_result.scalars().all()}
        
        # Build tracks list - only tracks in user's library for compatibility
        user_tracks = [
            (track, user_lib_entries.get(track.id), at.track_number) 
            for track, at in all_album_rows 
            if track.id in user_lib_entries
        ]
        tracks = [track_to_response(track, lib_entry) for track, lib_entry, _ in user_tracks]
        
        # Build full tracklist with ALL album tracks (playable from global), mark in_library status
        full_tracklist = None
        if album.full_tracklist:
            try:
                tracklist_data = json.loads(album.full_tracklist)
                
                # Use ALL album tracks for matching: lookup by position and normalized title
                all_tracks_by_pos = {}
                all_tracks_by_title = {}
                for track, at in all_album_rows:
                    if at.track_number and at.track_number > 0:
                        all_tracks_by_pos[at.track_number] = track
                    norm_title = normalize_title(track.title or "")
                    all_tracks_by_title[norm_title] = track
                
                full_tracklist = []
                for item in tracklist_data:
                    item_title = item.get("title", "")
                    norm_item_title = normalize_title(item_title)
                    item_num = item.get("track_number", 0)
                    
                    matched_track = None
                    if norm_item_title in all_tracks_by_title:
                        matched_track = all_tracks_by_title[norm_item_title]
                    elif item_num and item_num in all_tracks_by_pos and fuzzy_match_title(all_tracks_by_pos[item_num].title or "", item_title) >= TITLE_MATCH_THRESHOLD:
                        matched_track = all_tracks_by_pos[item_num]
                    else:
                        best_match_score = 0.0
                        for norm_title, track in all_tracks_by_title.items():
                            score = fuzzy_match_title(item_title, track.title or "")
                            if score >= 0.85 and score > best_match_score:
                                best_match_score = score
                                matched_track = track
                    
                    # Check if matched track is in user's library
                    in_library = matched_track.id in user_lib_entries if matched_track else False
                    matched_lib = user_lib_entries.get(matched_track.id) if matched_track else None
                    
                    # For tracks in library, use track_to_response with or without library_entry
                    track_response = None
                    if matched_track:
                        if matched_lib:
                            track_response = track_to_response(matched_track, matched_lib)
                        else:
                            track_response = track_to_response(matched_track, in_library=False)
                    
                    effective_duration = (matched_track.duration if matched_track and matched_track.duration else None) or item.get("duration", 0)
                    
                    tracklist_item = AlbumTracklistItem(
                        track_number=item.get("track_number", 0),
                        title=item_title,
                        artist=item.get("artist", ""),
                        duration=effective_duration,
                        deezer_id=item.get("deezer_id"),
                        in_library=in_library,
                        track_id=matched_track.id if matched_track else None,
                        track=track_response,
                    )
                    full_tracklist.append(tracklist_item)
            except (json.JSONDecodeError, Exception):
                full_tracklist = None
    
    # Collect tags from album tracks (aggregate unique tags from enriched tracks)
    album_tags = None
    try:
        seen_tags = set()
        collected_tags = []
        # Get from all album tracks
        for track, at in (all_album_rows if effective_scope == "library" else rows):
            enrichment = track.__dict__.get('enrichment')
            if enrichment and enrichment.tags:
                for tag in enrichment.tags:
                    tag_lower = tag.lower()
                    if tag_lower not in seen_tags:
                        seen_tags.add(tag_lower)
                        collected_tags.append(tag)
                        if len(collected_tags) >= 5:
                            break
            if len(collected_tags) >= 5:
                break
        if collected_tags:
            album_tags = collected_tags
    except Exception:
        album_tags = None

    if not album_tags:
        db_tags = await get_albums_tags(db, [album.id], limit_per_album=5)
        album_tags = db_tags.get(album.id) or None
    
    # Calculate track_count: count unique album tracks present in the response
    if full_tracklist:
        actual_track_count = sum(1 for it in full_tracklist if it.track)
    else:
        actual_track_count = len(set(t.id for t in tracks))
        if album.total_tracks and actual_track_count > album.total_tracks:
            actual_track_count = album.total_tracks

    upvoted_ids = await _get_upvoted_album_ids(db, user.id, [album.id])
    base = album_to_response(
        album,
        actual_track_count,
        tags=album_tags,
        viewer_id=user.id,
        is_upvoted=album.id in upvoted_ids,
    )
    return AlbumDetailResponse(
        **base.model_dump(),
        tracks=tracks,
        full_tracklist=full_tracklist,
    )


@router.get("/by-artist/{artist_name}", response_model=List[AlbumResponse])
async def get_albums_by_artist(
    artist_name: str,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get all albums by a specific artist in user's library"""
    artist_lower = artist_name.lower()
    
    # Albums by this artist that have tracks in user's library
    user_album_ids = (
        select(AlbumTrack.album_id)
        .distinct()
        .join(UserLibrary, UserLibrary.track_id == AlbumTrack.track_id)
        .where(UserLibrary.user_id == user.id)
        .subquery()
    )
    
    result = await db.execute(
        select(Album)
        .where(
            Album.id.in_(select(user_album_ids)),
            func.lower(Album.artist) == artist_lower
        )
        .order_by(Album.release_date.desc().nullslast())
    )
    albums = result.scalars().all()
    
    return [album_to_response(album) for album in albums]


@router.get("/{album_id}/ids")
async def get_album_track_ids(
    album_id: int,
    shuffle: bool = False,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all track IDs for an album.
    
    Lightweight endpoint for shuffle - returns only IDs.
    """
    album = await db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")
    
    query = (
        select(Track.id)
        .join(AlbumTrack, AlbumTrack.track_id == Track.id)
        .join(UserLibrary, UserLibrary.track_id == Track.id)
        .where(
            AlbumTrack.album_id == album_id,
            UserLibrary.user_id == user.id,
            UserLibrary.is_disliked == False,
        )
        .where(streamable_track_filter())
    )
    
    if shuffle:
        query = query.order_by(func.random())
    else:
        query = query.order_by(AlbumTrack.track_number.asc().nullslast())
    
    result = await db.execute(query)
    track_ids = result.scalars().all()
    
    return {"ids": track_ids, "total": len(track_ids)}


@router.post("/{album_id}/find-track")
async def find_missing_track(
    album_id: int,
    title: str = Query(..., description="Track title to search for"),
    artist: Optional[str] = Query(None, description="Artist name (optional)"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Search for a missing track in the global library.
    
    When user clicks "+" on a missing album track:
    1. First search in global tracks table
    2. If found, return track info so user can add to library
    3. If not found, return instructions to send file to bot
    
    Returns:
        found: bool - whether track was found
        track: optional track data if found in global library
        message: instructions for user
    """
    album = await db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")
    
    # Use album's artist if not provided
    search_artist = artist or album.artist
    
    # Normalize for search
    norm_title = normalize_title(title)
    norm_artist = normalize_artist(search_artist) if search_artist else None
    
    # Search in global tracks
    query = select(Track).options(
        selectinload(Track.enrichment),
        selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
    )
    
    # Try to find by normalized title match
    result = await db.execute(query)
    all_tracks = result.scalars().all()
    
    # Find best match
    best_match = None
    best_score = 0.0
    
    for track in all_tracks:
        if not track.title:
            continue
            
        title_score = fuzzy_match_title(title, track.title or "")
        if title_score < 0.7:
            continue
        
        # Boost exact title match to guarantee it wins over partial/base matches
        if track.title.strip().lower() == title.strip().lower():
            title_score = 1.05
        
        # Check artist match if we have one
        artist_score = 1.0
        if norm_artist and track.artist:
            from shared.matching import fuzzy_match_artist
            artist_score = fuzzy_match_artist(search_artist, track.artist)
            if artist_score < 0.5:
                continue
        
        combined = (title_score * 0.6) + (artist_score * 0.4)
        if combined > best_score:
            best_score = combined
            best_match = track
    
    if best_match and best_score >= 0.6:
        # Check if already in user's library
        in_library = await db.scalar(
            select(UserLibrary.id)
            .where(
                UserLibrary.user_id == user.id,
                UserLibrary.track_id == best_match.id
            )
        )
        

        
        return {
            "found": True,
            "in_library": in_library is not None,
            "track_id": best_match.id,
            "track": track_to_response(best_match, None),
            "message": "Трек найден в библиотеке!" if in_library else "Трек найден! Добавить в библиотеку?"
        }
    
    # Not found - suggest sending to bot
    return {
        "found": False,
        "in_library": False,
        "track_id": None,
        "track": None,
        "message": f"Трек не найден. Отправь файл «{title}» боту, чтобы добавить его."
    }


@router.post("/{album_id}/add-track/{track_id}")
async def add_track_to_album_and_library(
    album_id: int,
    track_id: int,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Add an existing track to user's library and associate with album.
    
    Used when user finds a missing track in global library and wants to add it.
    """
    album = await db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")
    
    track = await db.get(Track, track_id)
    if not track:
        raise HTTPException(status_code=404, detail="Track not found")
    
    # Check if already in user's library
    existing_lib = await db.scalar(
        select(UserLibrary.id)
        .where(
            UserLibrary.user_id == user.id,
            UserLibrary.track_id == track_id
        )
    )
    
    if not existing_lib:
        # Add to user's library
        from shared.models import LibrarySource
        lib_entry = UserLibrary(
            user_id=user.id,
            track_id=track_id,
            source=LibrarySource.ADDED,  # User explicitly added
        )
        db.add(lib_entry)
    
    # Check if track is already in album
    existing_album_track = await db.scalar(
        select(AlbumTrack.id)
        .where(
            AlbumTrack.album_id == album_id,
            AlbumTrack.track_id == track_id
        )
    )
    
    if not existing_album_track:
        # Determine track number from enrichment or tracklist
        track_number = 0
        if track.enrichment and track.enrichment.track_number:
            track_number = track.enrichment.track_number
        
        album_track = AlbumTrack(
            album_id=album_id,
            track_id=track_id,
            track_number=track_number,
        )
        db.add(album_track)
    
    await db.commit()
    
    return {
        "success": True,
        "message": "Трек добавлен в библиотеку и альбом!",
        "added_to_library": not existing_lib,
        "added_to_album": not existing_album_track,
    }


# ============== Community Album Curations & Auto-Draft Builder ==============

@router.post("/auto-draft", response_model=AlbumAutoDraftResponse)
async def build_album_auto_draft(
    data: AlbumAutoDraftRequest,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Build a draft album assembly with smart auto-matching (non-persistent).
    Searches tracks in user's library + global public tracks for the artist,
    optionally aligns against Deezer/Last.fm tracklist if album name is provided,
    and returns suggested tracks + full available artist track pool for manual adjustment.
    """
    from api.routers.artists import find_artist_track_ids

    artist_clean = data.artist.strip()
    norm_artist = normalize_artist(artist_clean)
    album_name_clean = (data.name or "").strip()

    # Gather candidate tracks: user's library + global public tracks for this artist
    lib_ids = await find_artist_track_ids(db, norm_artist, user.id, scope="library")
    global_ids = await find_artist_track_ids(db, norm_artist, user.id, scope="global")
    all_ids = lib_ids | global_ids

    available_tracks: list[Track] = []
    if all_ids:
        res = await db.execute(
            select(Track)
            .where(Track.id.in_(all_ids))
            .where(Track.is_unavailable == False)
            .options(selectinload(Track.enrichment))
            .order_by(Track.play_count.desc(), Track.title.asc())
        )
        available_tracks = list(res.unique().scalars().all())

    # Map tracks with library status
    user_lib_res = await db.execute(
        select(UserLibrary).where(UserLibrary.user_id == user.id, UserLibrary.track_id.in_(all_ids) if all_ids else False)
    )
    lib_map = {entry.track_id: entry for entry in user_lib_res.scalars().all()}

    suggested: list[AlbumDraftCandidateTrack] = []
    used_track_ids: set[int] = set()
    suggested_cover: Optional[str] = None
    suggested_date: Optional[str] = data.release_date
    suggested_deezer_id: Optional[int] = None
    external_tracklist: Optional[list[dict]] = None

    # 1. If album name provided & external tracklist allowed, try Deezer album search / Last.fm
    if album_name_clean and data.use_external_tracklist and data.kind in ("album", "ep", "single", "compilation"):
        try:
            from bot.services.enrichment.deezer import deezer_client
            dz_res = await deezer_client._request("search/album", {"q": f"{artist_clean} {album_name_clean}", "limit": 5})
            candidates = dz_res.get("data", []) if isinstance(dz_res, dict) else []
            for cand in candidates:
                cand_title = cand.get("title", "")
                cand_artist = cand.get("artist", {}).get("name", "")
                if (
                    fuzzy_match_album(album_name_clean, cand_title) >= ALBUM_MATCH_THRESHOLD
                    and fuzzy_match_artist(artist_clean, cand_artist) >= ARTIST_MATCH_THRESHOLD
                ):
                    suggested_deezer_id = cand.get("id")
                    suggested_cover = cand.get("cover_xl") or cand.get("cover_big") or cand.get("cover_medium")
                    full_dz = await deezer_client.get_album(suggested_deezer_id)
                    if full_dz:
                        suggested_date = suggested_date or full_dz.get("release_date")
                    dz_tracks = await deezer_client.get_album_tracks(suggested_deezer_id)
                    if dz_tracks:
                        external_tracklist = [
                            {"track_number": i, "title": t.get("title", "")}
                            for i, t in enumerate(dz_tracks, 1)
                        ]
                    break
        except Exception as e:
            logger.debug(f"Auto-draft Deezer lookup skipped: {e}")

        if not external_tracklist:
            try:
                external_tracklist = await album_service._fetch_album_tracklist_lastfm(
                    album_name=album_name_clean,
                    artist_name=artist_clean,
                )
            except Exception:
                external_tracklist = None

    # Helper to prefer streamable & in-library tracks when multiple copies of the same song exist
    from shared.utils import is_streamable_format

    def _track_quality_key(t: Track) -> tuple:
        streamable = 1 if (is_streamable_format(t.mime_type, t.file_size) and not t.is_unavailable) else 0
        in_lib = 1 if t.id in lib_map else 0
        plays = t.play_count or 0
        return (streamable, in_lib, plays, -t.id)

    def _is_duplicate_title(candidate_title: str, existing_norm_titles: set[str], existing_raw_titles: list[str]) -> bool:
        norm_c = normalize_title(candidate_title or "")
        if norm_c and norm_c in existing_norm_titles:
            return True
        for rt in existing_raw_titles:
            if fuzzy_match_title(candidate_title or "", rt) >= 0.85:
                return True
        return False

    used_norm_titles: set[str] = set()
    used_raw_titles: list[str] = []

    # 2. Match against external tracklist if found (strictly 1 best track per position)
    if external_tracklist:
        for idx, item in enumerate(external_tracklist, 1):
            item_title = item.get("title", "")
            best_t = None
            best_rank = (-1.0, 0, 0, 0, 0)
            for t in available_tracks:
                if t.id in used_track_ids:
                    continue
                score = fuzzy_match_title(item_title, t.title or "")
                if (t.title or "").strip().lower() == item_title.strip().lower():
                    score = 1.0
                if score < 0.80:
                    continue
                rank = (round(score, 2), *_track_quality_key(t))
                if rank > best_rank:
                    best_rank = rank
                    best_t = t
            if best_t:
                used_track_ids.add(best_t.id)
                nt = normalize_title(best_t.title or "")
                if nt:
                    used_norm_titles.add(nt)
                ni = normalize_title(item_title)
                if ni:
                    used_norm_titles.add(ni)
                used_raw_titles.append(best_t.title or item_title)
                suggested.append(
                    AlbumDraftCandidateTrack(
                        track_id=best_t.id,
                        track_number=item.get("track_number") or idx,
                        track=track_to_response(best_t, lib_map.get(best_t.id)),
                        match_reason="tracklist",
                    )
                )

    # 3. Match by enrichment.album_name / deezer_album_id (deduplicated: max 1 copy per song)
    if album_name_clean:
        enrichment_matches: list[tuple[int, Track]] = []
        for t in available_tracks:
            if t.id in used_track_ids:
                continue
            enr = t.__dict__.get("enrichment")
            if enr and enr.album_name and fuzzy_match_album(album_name_clean, enr.album_name) >= ALBUM_MATCH_THRESHOLD:
                enrichment_matches.append((enr.track_number or 999, t))
                if not suggested_cover and enr.cover_url:
                    suggested_cover = enr.cover_url
                if not suggested_date and enr.release_date:
                    suggested_date = enr.release_date

        # Sort so best playable/in-library copy comes first when deduplicating clones
        enrichment_matches.sort(
            key=lambda pair: (
                pair[0],
                -_track_quality_key(pair[1])[0],
                -_track_quality_key(pair[1])[1],
                -_track_quality_key(pair[1])[2],
                (pair[1].title or "").lower(),
            )
        )
        next_pos = len(suggested) + 1
        for tn, t in enrichment_matches:
            t_title = t.title or ""
            if _is_duplicate_title(t_title, used_norm_titles, used_raw_titles):
                continue
            used_track_ids.add(t.id)
            nt = normalize_title(t_title)
            if nt:
                used_norm_titles.add(nt)
            used_raw_titles.append(t_title)
            suggested.append(
                AlbumDraftCandidateTrack(
                    track_id=t.id,
                    track_number=tn if tn < 999 else next_pos,
                    track=track_to_response(t, lib_map.get(t.id)),
                    match_reason="enrichment",
                )
            )
            next_pos += 1

    # 4. If kind == 'live' or 'unreleased' and still empty, pick tracks with matching keywords (deduplicated)
    if not suggested and data.kind in ("live", "unreleased"):
        keywords = ("live", "концерт", "фест", "fest", "session", "acoustic") if data.kind == "live" else ("demo", "unreleased", "snippet", "leak", "слив", "демка")
        kw_candidates = [
            t for t in available_tracks
            if any(kw in (t.title or "").lower() for kw in keywords)
        ]
        kw_candidates.sort(key=lambda t: (-_track_quality_key(t)[0], -_track_quality_key(t)[1], -_track_quality_key(t)[2]))
        pos = 1
        for t in kw_candidates:
            t_title = t.title or ""
            if _is_duplicate_title(t_title, used_norm_titles, used_raw_titles):
                continue
            used_track_ids.add(t.id)
            nt = normalize_title(t_title)
            if nt:
                used_norm_titles.add(nt)
            used_raw_titles.append(t_title)
            suggested.append(
                AlbumDraftCandidateTrack(
                    track_id=t.id,
                    track_number=pos,
                    track=track_to_response(t, lib_map.get(t.id)),
                    match_reason=f"keyword:{data.kind}",
                )
            )
            pos += 1

    # Fallback cover from first suggested track
    if not suggested_cover and suggested:
        suggested_cover = suggested[0].track.cover_url

    # Re-number cleanly 1..N
    suggested.sort(key=lambda s: s.track_number)
    for i, s in enumerate(suggested, 1):
        s.track_number = i

    default_name = album_name_clean or (
        f"{artist_clean} — Live Сборка" if data.kind == "live"
        else f"{artist_clean} — Unreleased" if data.kind == "unreleased"
        else f"{artist_clean} — Сборка"
    )

    available_resp = [track_to_response(t, lib_map.get(t.id)) for t in available_tracks]

    return AlbumAutoDraftResponse(
        name=default_name,
        artist=artist_clean,
        kind=data.kind,
        cover_url=suggested_cover,
        release_date=suggested_date,
        description=None,
        deezer_album_id=suggested_deezer_id,
        tracks=suggested,
        available_artist_tracks=available_resp,
    )


@router.post("", response_model=AlbumDetailResponse)
async def create_community_album(
    data: AlbumCreateRequest,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new community-curated album assembly (draft or published)."""
    name = data.name.strip()
    artist = data.artist.strip()
    if not name or not artist:
        raise HTTPException(status_code=400, detail="Название и артист обязательны")

    unique_track_ids: list[int] = []
    seen_ids: set[int] = set()
    for tid in data.track_ids:
        if tid not in seen_ids:
            seen_ids.add(tid)
            unique_track_ids.append(tid)

    if data.status == "published" and len(unique_track_ids) == 0:
        raise HTTPException(status_code=400, detail="Добавьте хотя бы 1 трек для публикации сборки")

    # Validate tracks exist
    tracks_by_id: dict[int, Track] = {}
    if unique_track_ids:
        res = await db.execute(
            select(Track)
            .where(Track.id.in_(unique_track_ids))
            .options(selectinload(Track.enrichment))
        )
        for tr in res.scalars().all():
            tracks_by_id[tr.id] = tr

    ordered_tracks = [tracks_by_id[tid] for tid in unique_track_ids if tid in tracks_by_id]

    cover_url = data.cover_url.strip() if data.cover_url and data.cover_url.strip() else None
    if not cover_url:
        for tr in ordered_tracks:
            if tr.enrichment and tr.enrichment.cover_url:
                cover_url = tr.enrichment.cover_url
                break

    full_tracklist_json = None
    if data.full_tracklist is not None:
        clean_tl = []
        for idx, slot in enumerate(data.full_tracklist, 1):
            clean_tl.append({
                "track_number": int(slot.get("track_number") or idx),
                "title": str(slot.get("title") or "").strip(),
                "artist": str(slot.get("artist") or artist).strip(),
                "duration": int(slot.get("duration") or 0),
                "deezer_id": slot.get("deezer_id"),
            })
        full_tracklist_json = json.dumps(clean_tl, ensure_ascii=False)

    album = Album(
        name=name,
        artist=artist,
        normalized_name=normalize_album(name),
        normalized_artist=normalize_artist(artist),
        cover_url=cover_url,
        release_date=data.release_date.strip() if data.release_date else None,
        total_tracks=len(data.full_tracklist) if data.full_tracklist else (len(ordered_tracks) if ordered_tracks else None),
        full_tracklist=full_tracklist_json,
        deezer_album_id=data.deezer_album_id,
        creator_id=user.id,
        kind=data.kind,
        status=data.status,
        description=data.description.strip() if data.description and data.description.strip() else None,
        forked_from_id=data.forked_from_id,
    )
    db.add(album)
    await db.flush()

    for idx, tr in enumerate(ordered_tracks, 1):
        db.add(AlbumTrack(album_id=album.id, track_id=tr.id, track_number=idx))

    await db.commit()
    return await get_album(album.id, scope="global", user=user, db=db)


@router.patch("/{album_id}", response_model=AlbumDetailResponse)
async def update_community_album(
    album_id: int,
    data: AlbumUpdateRequest,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a community album assembly (only creator can edit)."""
    album = await db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")
    if album.creator_id != user.id:
        raise HTTPException(status_code=403, detail="Редактировать сборку может только её автор")

    if data.name is not None:
        clean_name = data.name.strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Название не может быть пустым")
        album.name = clean_name
        album.normalized_name = normalize_album(clean_name)

    if data.artist is not None:
        clean_artist = data.artist.strip()
        if not clean_artist:
            raise HTTPException(status_code=400, detail="Артист не может быть пустым")
        album.artist = clean_artist
        album.normalized_artist = normalize_artist(clean_artist)

    if data.kind is not None:
        album.kind = data.kind
    if data.description is not None:
        album.description = data.description.strip() or None
    if data.cover_url is not None:
        album.cover_url = data.cover_url.strip() or None
    if data.release_date is not None:
        album.release_date = data.release_date.strip() or None
    if data.full_tracklist is not None:
        clean_tl = []
        for idx, slot in enumerate(data.full_tracklist, 1):
            clean_tl.append({
                "track_number": int(slot.get("track_number") or idx),
                "title": str(slot.get("title") or "").strip(),
                "artist": str(slot.get("artist") or album.artist).strip(),
                "duration": int(slot.get("duration") or 0),
                "deezer_id": slot.get("deezer_id"),
            })
        album.full_tracklist = json.dumps(clean_tl, ensure_ascii=False)
        album.total_tracks = len(clean_tl)

    if data.track_ids is not None:
        unique_ids: list[int] = []
        seen: set[int] = set()
        for tid in data.track_ids:
            if tid not in seen:
                seen.add(tid)
                unique_ids.append(tid)

        await db.execute(delete(AlbumTrack).where(AlbumTrack.album_id == album.id))
        if unique_ids:
            valid_res = await db.execute(select(Track.id).where(Track.id.in_(unique_ids)))
            valid_set = {row[0] for row in valid_res.all()}
            pos = 1
            for tid in unique_ids:
                if tid in valid_set:
                    db.add(AlbumTrack(album_id=album.id, track_id=tid, track_number=pos))
                    pos += 1
            album.total_tracks = pos - 1
        else:
            album.total_tracks = 0

    if data.status is not None:
        if data.status == "published":
            cnt = await db.scalar(select(func.count(AlbumTrack.id)).where(AlbumTrack.album_id == album.id)) or 0
            if cnt == 0:
                raise HTTPException(status_code=400, detail="Добавьте хотя бы 1 трек перед публикацией")
        album.status = data.status

    album.updated_at = utcnow()
    await db.commit()
    return await get_album(album.id, scope="global", user=user, db=db)


@router.delete("/{album_id}")
async def delete_community_album(
    album_id: int,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a user-created album assembly."""
    album = await db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")
    if album.creator_id != user.id:
        raise HTTPException(status_code=403, detail="Удалить сборку может только её автор")

    await db.delete(album)
    await db.commit()
    return {"status": "deleted", "album_id": album_id}


@router.post("/{album_id}/cover")
async def upload_album_cover(
    album_id: int,
    file: UploadFile = File(...),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload custom album cover to Telegram storage (zero local file storage)."""
    album = await db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")
    if album.creator_id != user.id:
        raise HTTPException(status_code=403, detail="Менять обложку может только автор сборки")

    content_type = file.content_type or ""
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image files are allowed")

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image size exceeds 10MB limit")
    if len(content) < 12:
        raise HTTPException(status_code=400, detail="File too small to be a valid image")

    header = content[:12]
    detected_ext = None
    for magic, ext in _COVER_MAGIC_BYTES.items():
        if header.startswith(magic):
            if magic == b"RIFF" and header[8:12] != b"WEBP":
                continue
            detected_ext = ext
            break
    if not detected_ext:
        raise HTTPException(status_code=400, detail="Invalid image file. Only JPEG, PNG, GIF, WebP are allowed.")

    content, detected_ext = crop_image_to_square(content)
    safe_filename = f"album_cover_{album_id}.{detected_ext}"

    bot = _get_bot()
    caption = f"💿 <b>Обложка сборки</b>: {album.artist} — {album.name}\n\n#album_{album.id} #cover"

    user_channel = await db.scalar(
        select(UserChannel).where(UserChannel.user_id == user.id, UserChannel.is_active == True)
    )
    target_chat_id = user_channel.channel_id if user_channel else user.id

    try:
        sent_msg = await bot.send_photo(
            chat_id=target_chat_id,
            photo=BufferedInputFile(file=content, filename=safe_filename),
            caption=caption,
        )
    except Exception as e:
        logger.warning(f"Failed to upload album cover to channel {target_chat_id}: {e}")
        if user_channel and target_chat_id != user.id:
            try:
                sent_msg = await bot.send_photo(
                    chat_id=user.id,
                    photo=BufferedInputFile(file=content, filename=safe_filename),
                    caption=caption,
                )
            except Exception as err:
                logger.error(f"Failed to upload album cover to PM fallback: {err}")
                raise HTTPException(status_code=502, detail="Не удалось загрузить обложку в Telegram")
        else:
            raise HTTPException(status_code=502, detail="Не удалось загрузить обложку в Telegram")

    photos = sent_msg.photo or []
    if not photos:
        raise HTTPException(status_code=502, detail="Telegram не вернул файл обложки")

    file_id = photos[-1].file_id
    album.cover_url = f"/api/images/{file_id}"
    album.updated_at = utcnow()
    await db.commit()

    return {"status": "success", "cover_url": album.cover_url}


@router.post("/{album_id}/vote")
async def toggle_album_vote(
    album_id: int,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Toggle upvote for a community album assembly."""
    album = await db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")
    if getattr(album, "status", "published") == "draft":
        raise HTTPException(status_code=400, detail="Нельзя голосовать за черновик")

    existing = await db.scalar(
        select(AlbumVote).where(AlbumVote.album_id == album_id, AlbumVote.user_id == user.id)
    )
    if existing:
        await db.delete(existing)
        album.upvotes_count = max(0, (album.upvotes_count or 0) - 1)
        is_upvoted = False
    else:
        db.add(AlbumVote(album_id=album_id, user_id=user.id))
        album.upvotes_count = (album.upvotes_count or 0) + 1
        is_upvoted = True

    await db.commit()
    return {
        "album_id": album_id,
        "upvotes_count": album.upvotes_count,
        "is_upvoted": is_upvoted,
    }


@router.post("/{album_id}/fork", response_model=AlbumDetailResponse)
async def fork_community_album(
    album_id: int,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fork an existing album assembly as a draft owned by the current user."""
    source = await db.scalar(
        select(Album)
        .options(selectinload(Album.tracks))
        .where(Album.id == album_id)
    )
    if not source:
        raise HTTPException(status_code=404, detail="Album not found")
    if getattr(source, "status", "published") == "draft" and source.creator_id != user.id:
        raise HTTPException(status_code=404, detail="Album not found")

    forked = Album(
        name=source.name,
        artist=source.artist,
        normalized_name=source.normalized_name,
        normalized_artist=source.normalized_artist,
        cover_url=source.cover_url,
        release_date=source.release_date,
        total_tracks=source.total_tracks or len(source.tracks),
        full_tracklist=source.full_tracklist,
        deezer_album_id=source.deezer_album_id,
        creator_id=user.id,
        kind=getattr(source, "kind", "album") or "album",
        status="published",
        description=source.description,
        forked_from_id=source.id,
    )
    db.add(forked)
    await db.flush()

    for idx, at in enumerate(sorted(source.tracks, key=lambda x: x.track_number or 0), 1):
        db.add(AlbumTrack(album_id=forked.id, track_id=at.track_id, track_number=at.track_number or idx))

    await db.commit()
    return await get_album(forked.id, scope="global", user=user, db=db)


# ============== Ghost Albums & Ghost Slot Curation ==============

async def _auto_match_ghost_tracklist(
    db: AsyncSession,
    artist_name: str,
    tracklist: list[dict],
) -> list[tuple[int, int]]:
    """
    Auto-match tracks in DB for each ghost slot of an artist's release.
    Returns list of (track_id, track_number) pairs.
    """
    from api.routers.artists import find_artist_track_ids

    norm_art = normalize_artist(artist_name)
    if not norm_art or not tracklist:
        return []

    candidate_ids = await find_artist_track_ids(db, norm_art, user_id=None, scope="global")
    if not candidate_ids:
        return []

    res = await db.execute(
        select(Track)
        .where(Track.id.in_(candidate_ids))
        .where(Track.is_unavailable == False)
        .options(selectinload(Track.enrichment))
    )
    candidates = list(res.scalars().all())
    if not candidates:
        return []

    pairs: list[tuple[int, int]] = []
    used_ids: set[int] = set()
    for idx, slot in enumerate(tracklist, 1):
        slot_num = int(slot.get("track_number") or idx)
        slot_title = slot.get("title", "")
        if not slot_title:
            continue
        best_t = None
        best_score = 0.0
        for tr in candidates:
            if tr.id in used_ids:
                continue
            sc = fuzzy_match_title(slot_title, tr.title or "")
            if (tr.title or "").strip().lower() == slot_title.strip().lower():
                sc = max(sc, 1.0)
            if sc >= 0.82 and sc > best_score:
                best_score = sc
                best_t = tr
        if best_t:
            used_ids.add(best_t.id)
            pairs.append((best_t.id, slot_num))

    return pairs


async def _materialize_deezer_ghost_album(
    db: AsyncSession,
    deezer_album_id: int,
    artist_hint: str,
) -> Album:
    """
    Fetch album metadata + full tracklist from Deezer and save as a ghost Album
    (creator_id=None, full_tracklist populated, matched tracks bound to AlbumTrack).
    """
    existing = await db.scalar(
        select(Album).where(Album.deezer_album_id == deezer_album_id, Album.creator_id.is_(None))
    )
    if existing:
        return existing

    from bot.services.enrichment.deezer import deezer_client
    dz_album = await deezer_client.get_album(deezer_album_id)
    if not dz_album or dz_album.get("error"):
        raise HTTPException(status_code=404, detail="Релиз не найден во внешней базе")

    title = dz_album.get("title") or "Без названия"
    artist_name = (dz_album.get("artist") or {}).get("name") or artist_hint
    cover_url = dz_album.get("cover_xl") or dz_album.get("cover_big") or dz_album.get("cover_medium")
    release_date = dz_album.get("release_date")
    record_type = (dz_album.get("record_type") or "album").lower()
    kind_val = "ep" if record_type == "ep" else "single" if record_type == "single" else "compilation" if record_type == "compile" else "album"

    dz_tracks = await deezer_client.get_album_tracks(deezer_album_id)
    tracklist = []
    for i, t in enumerate(dz_tracks or [], 1):
        tracklist.append({
            "track_number": i,
            "title": t.get("title", ""),
            "artist": (t.get("artist") or {}).get("name") or artist_name,
            "duration": t.get("duration", 0),
            "deezer_id": t.get("id"),
        })

    ghost = Album(
        name=title,
        artist=artist_name,
        normalized_name=normalize_album(title),
        normalized_artist=normalize_artist(artist_name),
        cover_url=cover_url,
        release_date=release_date,
        total_tracks=len(tracklist) if tracklist else dz_album.get("nb_tracks"),
        full_tracklist=json.dumps(tracklist, ensure_ascii=False) if tracklist else None,
        deezer_album_id=deezer_album_id,
        creator_id=None,
        kind=kind_val,
        status="published",
        is_official=True,
    )
    db.add(ghost)
    await db.flush()

    matched_pairs = await _auto_match_ghost_tracklist(db, artist_name, tracklist)
    for tid, pos in matched_pairs:
        db.add(AlbumTrack(album_id=ghost.id, track_id=tid, track_number=pos))

    await db.commit()
    return ghost


@router.post("/ghost/from-deezer", response_model=AlbumDetailResponse)
async def open_or_create_ghost_album(
    data: GhostCreateFromDeezerRequest,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Open an existing ghost album by deezer_album_id or materialize it on demand."""
    ghost = await _materialize_deezer_ghost_album(db, data.deezer_album_id, data.artist)
    return await get_album(ghost.id, scope="global", user=user, db=db)


@router.post("/ghost/discover")
async def discover_artist_ghost_albums(
    data: GhostDiscoverRequest,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Discover real discography releases (albums/EPs) for an artist from Deezer
    and materialize missing ones as ghost albums with pre-matched tracks from DB.
    """
    from bot.services.enrichment.deezer import deezer_client

    artist_clean = data.artist.strip()
    norm_search = normalize_artist(artist_clean)
    dz_search = await deezer_client._request("search/artist", {"q": artist_clean, "limit": 5})
    artists = dz_search.get("data", []) if isinstance(dz_search, dict) else []

    matched_dz_artist = None
    for a in artists:
        if fuzzy_match_artist(artist_clean, a.get("name", "")) >= ARTIST_MATCH_THRESHOLD:
            matched_dz_artist = a
            break
    if not matched_dz_artist and artists:
        # fallback only if exact normalized match
        for a in artists:
            if normalize_artist(a.get("name", "")) == norm_search:
                matched_dz_artist = a
                break

    if not matched_dz_artist:
        return {"created": 0, "albums": []}

    dz_albums = await deezer_client.get_artist_top_albums(matched_dz_artist["id"], limit=30)
    created_ids = []
    for item in dz_albums:
        rtype = (item.get("record_type") or "").lower()
        if rtype == "single":
            continue
        dz_id = item.get("id")
        if not dz_id:
            continue
        existing = await db.scalar(select(Album.id).where(Album.deezer_album_id == dz_id))
        if existing:
            continue
        try:
            ghost = await _materialize_deezer_ghost_album(db, dz_id, artist_clean)
            created_ids.append(ghost.id)
            if len(created_ids) >= data.limit:
                break
        except Exception as e:
            logger.debug(f"Skip ghost album {dz_id}: {e}")

    return {"created": len(created_ids), "album_ids": created_ids}


@router.get("/{album_id}/slot-candidates", response_model=List[GhostTrackCandidate])
async def get_slot_candidates(
    album_id: int,
    track_number: Optional[int] = Query(None, ge=1),
    title: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(25, ge=1, le=60),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Search suitable tracks in user's library & global public tracks for a ghost slot.
    Ranks artist tracks matching the slot title first; supports live search `q`.
    """
    album = await db.get(Album, album_id)
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")

    slot_title = (title or "").strip()
    if not slot_title and track_number and album.full_tracklist:
        try:
            for item in json.loads(album.full_tracklist):
                if int(item.get("track_number") or 0) == track_number:
                    slot_title = str(item.get("title") or "").strip()
                    break
        except Exception:
            pass

    from api.routers.artists import find_artist_track_ids

    search_q = (q or "").strip()
    pool_tracks: list[Track] = []
    seen_ids: set[int] = set()

    if search_q:
        from api.utils.responses import build_track_search_filter
        sf = build_track_search_filter(search_q)
        res = await db.execute(
            select(Track)
            .where(sf)
            .where(Track.is_unavailable == False)
            .where(or_(Track.is_public == True, Track.uploader_id == user.id))
            .options(selectinload(Track.enrichment))
            .limit(80)
        )
        for tr in res.scalars().all():
            if tr.id not in seen_ids:
                seen_ids.add(tr.id)
                pool_tracks.append(tr)
    else:
        norm_art = normalize_artist(album.artist)
        lib_ids = await find_artist_track_ids(db, norm_art, user.id, scope="library")
        glob_ids = await find_artist_track_ids(db, norm_art, user.id, scope="global")
        all_ids = lib_ids | glob_ids
        if all_ids:
            res = await db.execute(
                select(Track)
                .where(Track.id.in_(all_ids))
                .where(Track.is_unavailable == False)
                .options(selectinload(Track.enrichment))
            )
            for tr in res.scalars().all():
                if tr.id not in seen_ids:
                    seen_ids.add(tr.id)
                    pool_tracks.append(tr)

        # Also search by slot title globally in case artist tags differ
        if slot_title and len(slot_title) >= 2:
            norm_slot = normalize_title(slot_title)
            title_token = max(norm_slot.split(), key=len) if norm_slot.split() else slot_title
            if len(title_token) >= 2:
                res_t = await db.execute(
                    select(Track)
                    .where(Track.title.ilike(f"%{title_token}%"))
                    .where(Track.is_unavailable == False)
                    .where(or_(Track.is_public == True, Track.uploader_id == user.id))
                    .options(selectinload(Track.enrichment))
                    .limit(40)
                )
                for tr in res_t.scalars().all():
                    if tr.id not in seen_ids:
                        seen_ids.add(tr.id)
                        pool_tracks.append(tr)

    if not pool_tracks:
        return []

    user_lib_res = await db.execute(
        select(UserLibrary).where(
            UserLibrary.user_id == user.id,
            UserLibrary.track_id.in_([t.id for t in pool_tracks]),
        )
    )
    lib_map = {e.track_id: e for e in user_lib_res.scalars().all()}

    scored: list[GhostTrackCandidate] = []
    for tr in pool_tracks:
        score = 0.0
        reason = "artist"
        if slot_title:
            ts = fuzzy_match_title(slot_title, tr.title or "")
            if (tr.title or "").strip().lower() == slot_title.lower():
                ts = 1.0
            score = ts
            if ts >= 0.8:
                reason = "exact_title"
            elif ts >= 0.55:
                reason = "similar_title"
        if search_q:
            qs = fuzzy_match_title(search_q, tr.title or "")
            score = max(score, qs)
            reason = "search"
        if tr.id in lib_map:
            score += 0.05
        if normalize_artist(tr.artist or "") == normalize_artist(album.artist):
            score += 0.03

        scored.append(
            GhostTrackCandidate(
                track=track_to_response(tr, lib_map.get(tr.id)),
                score=round(min(score, 1.2), 3),
                match_reason=reason,
            )
        )

    scored.sort(key=lambda c: (-c.score, (c.track.title or "").lower()))
    return scored[:limit]


@router.post("/{album_id}/slots/bind", response_model=AlbumDetailResponse)
async def bind_album_slot(
    album_id: int,
    data: GhostSlotBindRequest,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Bind a track (or unbind with track_id=None) to a specific ghost slot position.
    If the album is an unowned ghost album (creator_id is None), automatically forks
    it into a community assembly owned by the user so the base ghost stays intact for others!
    """
    source = await db.scalar(
        select(Album).options(selectinload(Album.tracks)).where(Album.id == album_id)
    )
    if not source:
        raise HTTPException(status_code=404, detail="Album not found")

    # If user edits an unowned ghost album or another user's album -> auto-fork into their own assembly
    target_album = source
    if source.creator_id != user.id:
        # Reuse existing fork by this user from this source if already created
        existing_fork = await db.scalar(
            select(Album)
            .options(selectinload(Album.tracks))
            .where(Album.forked_from_id == source.id, Album.creator_id == user.id)
            .order_by(desc(Album.id))
            .limit(1)
        )
        if existing_fork:
            target_album = existing_fork
        else:
            target_album = Album(
                name=source.name,
                artist=source.artist,
                normalized_name=source.normalized_name,
                normalized_artist=source.normalized_artist,
                cover_url=source.cover_url,
                release_date=source.release_date,
                total_tracks=source.total_tracks or len(source.tracks),
                full_tracklist=source.full_tracklist,
                deezer_album_id=source.deezer_album_id,
                creator_id=user.id,
                kind=getattr(source, "kind", "album") or "album",
                status="published",
                description=source.description,
                forked_from_id=source.id,
            )
            db.add(target_album)
            await db.flush()
            for idx, at in enumerate(sorted(source.tracks, key=lambda x: x.track_number or 0), 1):
                db.add(AlbumTrack(album_id=target_album.id, track_id=at.track_id, track_number=at.track_number or idx))
            await db.flush()

    # Remove previous track at this slot position
    await db.execute(
        delete(AlbumTrack).where(
            AlbumTrack.album_id == target_album.id,
            AlbumTrack.track_number == data.track_number,
        )
    )

    if data.track_id is not None:
        tr = await db.get(Track, data.track_id)
        if not tr:
            raise HTTPException(status_code=404, detail="Track not found")
        # Ensure track isn't bound twice on another slot
        await db.execute(
            delete(AlbumTrack).where(
                AlbumTrack.album_id == target_album.id,
                AlbumTrack.track_id == data.track_id,
            )
        )
        db.add(AlbumTrack(album_id=target_album.id, track_id=data.track_id, track_number=data.track_number))

    # Optionally update slot title/artist/duration inside full_tracklist JSON
    if data.title is not None or data.artist is not None or data.duration is not None:
        try:
            tl = json.loads(target_album.full_tracklist) if target_album.full_tracklist else []
        except Exception:
            tl = []
        found_slot = False
        for item in tl:
            if int(item.get("track_number") or 0) == data.track_number:
                if data.title is not None:
                    item["title"] = data.title.strip()
                if data.artist is not None:
                    item["artist"] = data.artist.strip()
                if data.duration is not None:
                    item["duration"] = data.duration
                found_slot = True
                break
        if not found_slot and data.title:
            tl.append({
                "track_number": data.track_number,
                "title": data.title.strip(),
                "artist": (data.artist or target_album.artist).strip(),
                "duration": data.duration or 0,
            })
            tl.sort(key=lambda x: int(x.get("track_number") or 0))
        target_album.full_tracklist = json.dumps(tl, ensure_ascii=False)
        target_album.total_tracks = len(tl)

    target_album.updated_at = utcnow()
    await db.commit()
    return await get_album(target_album.id, scope="global", user=user, db=db)


@router.post("/{album_id}/slots/add", response_model=AlbumDetailResponse)
async def add_ghost_slot(
    album_id: int,
    data: GhostSlotAddRequest,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Append a new ghost slot position to an album (auto-forks if not owner)."""
    source = await db.scalar(
        select(Album).options(selectinload(Album.tracks)).where(Album.id == album_id)
    )
    if not source:
        raise HTTPException(status_code=404, detail="Album not found")

    target_album = source
    if source.creator_id != user.id:
        existing_fork = await db.scalar(
            select(Album)
            .where(Album.forked_from_id == source.id, Album.creator_id == user.id)
            .order_by(desc(Album.id))
            .limit(1)
        )
        if existing_fork:
            target_album = existing_fork
        else:
            target_album = Album(
                name=source.name,
                artist=source.artist,
                normalized_name=source.normalized_name,
                normalized_artist=source.normalized_artist,
                cover_url=source.cover_url,
                release_date=source.release_date,
                total_tracks=source.total_tracks or len(source.tracks),
                full_tracklist=source.full_tracklist,
                deezer_album_id=source.deezer_album_id,
                creator_id=user.id,
                kind=getattr(source, "kind", "album") or "album",
                status="published",
                description=source.description,
                forked_from_id=source.id,
            )
            db.add(target_album)
            await db.flush()
            for idx, at in enumerate(sorted(source.tracks, key=lambda x: x.track_number or 0), 1):
                db.add(AlbumTrack(album_id=target_album.id, track_id=at.track_id, track_number=at.track_number or idx))
            await db.flush()

    try:
        tl = json.loads(target_album.full_tracklist) if target_album.full_tracklist else []
    except Exception:
        tl = []

    if not tl and source.tracks:
        # Convert existing bound tracks into ghost tracklist first so order isn't lost
        tr_rows = (await db.execute(
            select(Track, AlbumTrack)
            .join(AlbumTrack, AlbumTrack.track_id == Track.id)
            .where(AlbumTrack.album_id == target_album.id)
            .order_by(AlbumTrack.track_number.asc())
        )).all()
        for idx, (tr, at) in enumerate(tr_rows, 1):
            tl.append({
                "track_number": at.track_number or idx,
                "title": tr.title or tr.file_name or f"Track {idx}",
                "artist": tr.artist or target_album.artist,
                "duration": tr.duration or 0,
            })

    next_num = max([int(x.get("track_number") or 0) for x in tl], default=0) + 1
    tl.append({
        "track_number": next_num,
        "title": data.title.strip(),
        "artist": (data.artist or target_album.artist).strip(),
        "duration": data.duration,
    })
    target_album.full_tracklist = json.dumps(tl, ensure_ascii=False)
    target_album.total_tracks = len(tl)
    target_album.updated_at = utcnow()
    await db.commit()
    return await get_album(target_album.id, scope="global", user=user, db=db)
