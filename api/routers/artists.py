"""
TG Player API v2 - Artists Router

Artist-related endpoints.
Artists are not stored separately - derived from tracks.
Uses normalization to group variations (BLADEE, Bladee, Bladee & Ecco2k -> Bladee)
"""
import logging
import re
from typing import Optional, List
from collections import defaultdict
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select, func, desc, asc, or_, String
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from shared.database import get_db
from shared.models import (
    Track, Album, AlbumTrack, AlbumVote, UserLibrary, User, TrackTag, TrackEnrichment
)
from shared.matching import normalize_artist, normalize_artist_display, extract_featured_artists, get_all_track_artists, extract_artists_from_filename

# NOTE: Cross-layer dependency — enrichment clients are pure API clients
# but live inside bot/services/. TODO: Extract to shared/services/
from bot.services.enrichment.lastfm import lastfm_client
from bot.services.enrichment.deezer import deezer_client

from api.routers.auth import get_current_user
from api.utils.responses import track_to_response, streamable_track_filter, album_to_response
from api.schemas.artists import (
    ArtistResponse,
    ArtistDetailResponse,
    ArtistInfoResponse,
    ArtistTracksResponse,
    ArtistsListResponse,
)
from api.schemas.common import TelegramUser


logger = logging.getLogger(__name__)

router = APIRouter(tags=["Artists"])


def artist_matches_track(track_artist: str, normalized_search: str, track_title: str = None, track_file_name: str = None) -> bool:
    """
    Check if normalized search artist is present in track artist string, title, or filename.
    Handles 'Artist A feat. Artist B', 'Artist A & Artist C', etc.
    Also checks file_name for tracks without metadata.
    """
    # 1. Check artist field
    if track_artist:
        # Quick check using standard normalization
        if normalize_artist(track_artist) == normalized_search:
            return True
            
        # Check parts: split by common separators
        parts = re.split(r'\s*(?:,|&|\+|\bx\b|\band\b|\bwith\b|feat\.?|ft\.?|featuring|prod\.?|produced\s+by|vs\.?)\s*', track_artist, flags=re.IGNORECASE)
        
        for part in parts:
            if part and normalize_artist(part) == normalized_search:
                return True

    # 2. Check title field for featuring/prod/remix
    if track_title:
        extracted = extract_featured_artists(track_title)
        for artist in extracted:
            if normalize_artist(artist) == normalized_search:
                return True
    
    # 3. Check file_name for tracks without metadata (or as fallback)
    if track_file_name:
        extracted = extract_artists_from_filename(track_file_name)
        for artist in extracted:
            if normalize_artist(artist) == normalized_search:
                return True
                
    return False


async def find_artist_track_ids(
    db: AsyncSession,
    normalized_search: str,
    user_id: int = None,
    scope: str = "library",
    primary_only: bool = False,
) -> set[int]:
    """
    Find all track IDs where an artist appears — as primary artist, featured,
    collaborator, remix artist, or producer.

    Two-phase search:
    1. Fast indexed SQL on normalized_artist column (primary artist)
    2. SQL ILIKE pre-filter + Python-level matching for feat/collab appearances
       (skipped when primary_only=True)
    """
    found_ids = set()

    # Phase 1: Fast indexed match on normalized_artist (primary artist)
    if scope == "global":
        primary = await db.execute(
            select(Track.id)
            .join(User, User.id == Track.uploader_id)
            .where(Track.is_public == True)
            .where(Track.is_unavailable == False)
            .where(User.hide_profile == False)
            .where(Track.normalized_artist == normalized_search)
        )
    else:
        primary = await db.execute(
            select(Track.id)
            .join(UserLibrary, UserLibrary.track_id == Track.id)
            .where(UserLibrary.user_id == user_id)
            .where(Track.normalized_artist == normalized_search)
        )
    found_ids.update(row[0] for row in primary.all())

    # If primary_only, skip Phase 2 (featured/collab/remix/prod)
    if primary_only:
        return found_ids

    # Phase 2: Broad SQL pre-filter + precise Python matching for featured appearances
    search_words = [w for w in normalized_search.split() if len(w) >= 2]
    longest_word = max(search_words, key=len) if search_words else normalized_search

    if len(longest_word) < 2:
        return found_ids

    broad_conditions = [
        Track.artist.ilike(f'%{longest_word}%'),
        Track.title.ilike(f'%{longest_word}%'),
    ]
    if len(longest_word) >= 3:
        broad_conditions.append(Track.file_name.ilike(f'%{longest_word}%'))
    broad_filter = or_(*broad_conditions)

    # Limit phase 2 candidates to avoid scanning too many rows
    PHASE2_CANDIDATE_LIMIT = 2000

    if scope == "global":
        broad = await db.execute(
            select(Track.id, Track.artist, Track.title, Track.file_name)
            .join(User, User.id == Track.uploader_id)
            .where(Track.is_public == True)
            .where(Track.is_unavailable == False)
            .where(User.hide_profile == False)
            .where(or_(Track.normalized_artist != normalized_search, Track.normalized_artist.is_(None)))
            .where(broad_filter)
            .limit(PHASE2_CANDIDATE_LIMIT)
        )
    else:
        broad = await db.execute(
            select(Track.id, Track.artist, Track.title, Track.file_name)
            .join(UserLibrary, UserLibrary.track_id == Track.id)
            .where(UserLibrary.user_id == user_id)
            .where(or_(Track.normalized_artist != normalized_search, Track.normalized_artist.is_(None)))
            .where(broad_filter)
            .limit(PHASE2_CANDIDATE_LIMIT)
        )

    for track_id, track_artist, track_title, track_file_name in broad.all():
        if artist_matches_track(track_artist, normalized_search, track_title, track_file_name):
            found_ids.add(track_id)

    return found_ids


def get_best_display_name(artist_names: list[str]) -> str:
    """
    Choose the best display name from a list of artist name variations.
    Prefers: Title case, no collaborations, shorter names.
    Returns only the first artist (no collaborators).
    """
    if not artist_names:
        return ""
    
    best = artist_names[0]
    best_priority = 0
    
    for name in artist_names:
        priority = 0
        
        # Prefer title case (first letter uppercase)
        if name and name[0].isupper():
            priority += 2
        
        # Prefer names without collaboration markers
        has_collab = any(sep in name.lower() for sep in [' & ', ' + ', ' x ', ', ', ' feat', ' ft.'])
        if not has_collab:
            priority += 3
        
        # Prefer shorter names
        if len(name) < len(best):
            priority += 1
            
        if priority > best_priority:
            best = name
            best_priority = priority
    
    # Always return only the first artist (strip collaborations)
    return normalize_artist_display(best)


async def get_artists_tags(
    db: AsyncSession,
    normalized_artists: list[str],
    limit_per_artist: int = 4,
) -> dict[str, list[str]]:
    """
    Get top tags for a list of normalized artists.
    Aggregates from TrackTag (user & Last.fm) and TrackEnrichment.genre.
    Returns dict mapping normalized_artist -> list of top tags.
    """
    if not normalized_artists:
        return {}

    tags_by_artist: dict[str, list[str]] = defaultdict(list)
    seen_by_artist: dict[str, set[str]] = defaultdict(set)

    # 1. Fetch top tags from TrackTag
    query = (
        select(Track.normalized_artist, TrackTag.tag, func.count(TrackTag.id).label("cnt"))
        .join(TrackTag, TrackTag.track_id == Track.id)
        .where(Track.normalized_artist.in_(normalized_artists))
        .group_by(Track.normalized_artist, TrackTag.tag)
        .order_by(desc("cnt"))
    )
    result = await db.execute(query)
    for norm_artist, tag, _ in result.all():
        if not norm_artist or not tag:
            continue
        tag_lower = tag.lower().strip()
        if tag_lower and tag_lower not in seen_by_artist[norm_artist]:
            if len(tags_by_artist[norm_artist]) < limit_per_artist:
                seen_by_artist[norm_artist].add(tag_lower)
                tags_by_artist[norm_artist].append(tag)

    # 2. For artists that still have room for tags, check TrackEnrichment.genre
    missing = [a for a in normalized_artists if len(tags_by_artist[a]) < limit_per_artist]
    if missing:
        genre_query = (
            select(Track.normalized_artist, TrackEnrichment.genre, func.count(TrackEnrichment.id).label("cnt"))
            .join(TrackEnrichment, TrackEnrichment.track_id == Track.id)
            .where(Track.normalized_artist.in_(missing))
            .where(TrackEnrichment.genre.is_not(None))
            .where(TrackEnrichment.genre != "")
            .group_by(Track.normalized_artist, TrackEnrichment.genre)
            .order_by(desc("cnt"))
        )
        genre_result = await db.execute(genre_query)
        for norm_artist, genre, _ in genre_result.all():
            if not norm_artist or not genre:
                continue
            g_lower = genre.lower().strip()
            if g_lower and g_lower not in seen_by_artist[norm_artist]:
                if len(tags_by_artist[norm_artist]) < limit_per_artist:
                    seen_by_artist[norm_artist].add(g_lower)
                    tags_by_artist[norm_artist].append(genre.lower())

    return dict(tags_by_artist)


@router.get("", response_model=ArtistsListResponse)
async def get_my_artists(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    search: Optional[str] = None,
    sort_by: str = Query("name", pattern="^(name|track_count|album_count|latest_release)$"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get artists from user's library with normalization.
    
    Artists are grouped by normalized name (case-insensitive, first artist from collabs).
    Example: "BLADEE", "Bladee", "Bladee & Ecco2k" -> one "Bladee" artist
    
    Optimized: album data is loaded only when needed for sorting/display.
    
    Sort options:
    - name: alphabetically
    - track_count: by number of tracks
    - album_count: by number of albums  
    - latest_release: by latest album release date
    """
    # Get all tracks from user's library (lightweight query)
    query = (
        select(Track.artist, Track.title, Track.file_name)
        .join(UserLibrary, UserLibrary.track_id == Track.id)
        .where(UserLibrary.user_id == user.id)
    )
    
    result = await db.execute(query)
    all_tracks_data = result.all()
    
    # Group by normalized name
    artist_groups: dict[str, list[str]] = defaultdict(list)
    
    for track_artist, track_title, track_file_name in all_tracks_data:
        all_artists = get_all_track_artists(track_artist, track_title, track_file_name)
        
        for artist in all_artists:
            normalized = normalize_artist(artist)
            if normalized:
                artist_groups[normalized].append(artist)
    
    # Build basic aggregated list
    aggregated = []
    for normalized, names in artist_groups.items():
        display_name = get_best_display_name(names)
        track_count = len(names)
        
        aggregated.append({
            "normalized": normalized,
            "name": display_name,
            "track_count": track_count,
            "album_count": 0,  # Lazy loaded
            "latest_release_date": None,  # Lazy loaded
            "albums": [],  # Lazy loaded
        })
    
    # Apply search filter early (before expensive album lookups)
    if search:
        search_clean = search.lstrip('#').strip().lower()
        search_lower = search_clean
        tag_term = f"%{search_clean}%"

        # Find artists whose tracks match this tag/genre in user's library
        tag_matched_artists = set()
        if search_clean:
            tt_query = (
                select(Track.normalized_artist)
                .join(TrackTag, TrackTag.track_id == Track.id)
                .join(UserLibrary, UserLibrary.track_id == Track.id)
                .where(UserLibrary.user_id == user.id)
                .where(TrackTag.tag.ilike(tag_term))
                .where(Track.normalized_artist.is_not(None))
            )
            tt_res = await db.execute(tt_query.distinct())
            tag_matched_artists.update(row[0] for row in tt_res.all() if row[0])

            te_query = (
                select(Track.normalized_artist)
                .join(TrackEnrichment, TrackEnrichment.track_id == Track.id)
                .join(UserLibrary, UserLibrary.track_id == Track.id)
                .where(UserLibrary.user_id == user.id)
                .where(Track.normalized_artist.is_not(None))
                .where(or_(
                    TrackEnrichment.genre.ilike(tag_term),
                    func.cast(TrackEnrichment.tags, String).ilike(tag_term)
                ))
            )
            te_res = await db.execute(te_query.distinct())
            tag_matched_artists.update(row[0] for row in te_res.all() if row[0])

        aggregated = [
            a for a in aggregated 
            if search_lower in a["normalized"] or search_lower in a["name"].lower() or a["normalized"] in tag_matched_artists
        ]
    
    total = len(aggregated)
    
    # Always sort first to determine which artists are on this page
    # Use secondary sort by name for stable pagination
    reverse = (sort_order == "desc")
    if sort_by == "album_count":
        aggregated.sort(key=lambda x: (x["album_count"], x["name"].lower()), reverse=reverse)
    elif sort_by == "latest_release":
        aggregated.sort(key=lambda x: (x["latest_release_date"] or "", x["name"].lower()), reverse=reverse)
    elif sort_by == "track_count":
        aggregated.sort(key=lambda x: (x["track_count"], x["name"].lower()), reverse=reverse)
    else:  # name
        aggregated.sort(key=lambda x: x["name"].lower(), reverse=reverse)
    
    # Determine which artists are on this page
    page_items_presort = aggregated[offset:offset + limit]
    normalized_artists = [a["normalized"] for a in page_items_presort]
    
    # Load albums for artists we'll display (needed for cover_url and album counts)
    if normalized_artists:
        albums_result = await db.execute(
            select(Album)
            .where(Album.artist.isnot(None))
            .where(or_(Album.status != "draft", Album.creator_id == user.id))
        )
        all_albums = albums_result.scalars().all()
        
        # Build album lookup
        albums_by_artist: dict[str, list] = defaultdict(list)
        for album in all_albums:
            norm = normalize_artist(album.artist)
            if norm in normalized_artists:
                albums_by_artist[norm].append(album)
        
        # Update page items with album data
        for item in page_items_presort:
            artist_albums = albums_by_artist.get(item["normalized"], [])
            item["album_count"] = len(artist_albums)
            item["albums"] = artist_albums
            
            # Get latest release date
            for album in sorted(artist_albums, key=lambda a: a.release_date or "", reverse=True):
                if album.release_date:
                    item["latest_release_date"] = album.release_date
                    break
    
    # Paginate
    page_items = aggregated[offset:offset + limit]
    page = (offset // limit) + 1 if limit > 0 else 1

    # Load tags for artists on this page
    page_norm_artists = [a["normalized"] for a in page_items]
    artist_tags_map = await get_artists_tags(db, page_norm_artists)
    
    # Build response
    items = []
    for artist_data in page_items:
        cover_url = None
        for album in sorted(artist_data["albums"], key=lambda a: a.release_date or "", reverse=True):
            if album.cover_url:
                cover_url = album.cover_url
                break
        
        items.append(ArtistResponse(
            name=artist_data["name"],
            track_count=artist_data["track_count"],
            album_count=artist_data["album_count"],
            cover_url=cover_url,
            image_url=cover_url,
            tags=artist_tags_map.get(artist_data["normalized"]) or None,
            latest_release_date=artist_data["latest_release_date"],
        ))
    
    return ArtistsListResponse(
        items=items,
        total=total,
        page=page,
        per_page=limit,
    )


# ============== Global Library ==============

@router.get("/global", response_model=ArtistsListResponse)
async def get_global_artists(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    search: Optional[str] = None,
    sort_by: str = Query("name", pattern="^(name|track_count|album_count|latest_release)$"),
    sort_order: str = Query("asc", pattern="^(asc|desc)$"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get artists from global public library.
    
    Shows all artists that have public tracks in the system.
    Also includes artists extracted from track titles and filenames.
    """
    # Get all tracks from public library (excluding hidden profiles)
    query = (
        select(Track.artist, Track.title, Track.file_name)
        .join(User, User.id == Track.uploader_id)
        .where(Track.is_public == True)
        .where(Track.is_unavailable == False)
        .where(User.hide_profile == False)
    )
    
    result = await db.execute(query)
    all_tracks_data = result.all()
    
    # Group by normalized name
    artist_groups: dict[str, list[str]] = defaultdict(list)
    
    for track_artist, track_title, track_file_name in all_tracks_data:
        # Get all artists from this track (from artist, title, file_name)
        all_artists = get_all_track_artists(track_artist, track_title, track_file_name)
        
        for artist in all_artists:
            normalized = normalize_artist(artist)
            if normalized:
                artist_groups[normalized].append(artist)
    
    # Pre-fetch all published albums for counting and getting release dates
    albums_result = await db.execute(
        select(Album)
        .where(Album.artist.isnot(None))
        .where(Album.status != "draft")
    )
    all_albums = albums_result.scalars().all()
    
    # Build album lookup by normalized artist
    albums_by_artist: dict[str, list] = defaultdict(list)
    for album in all_albums:
        norm = normalize_artist(album.artist)
        if norm:
            albums_by_artist[norm].append(album)
    
    # Build aggregated list with album info
    aggregated = []
    for normalized, names in artist_groups.items():
        display_name = get_best_display_name(names)
        track_count = len(names)
        
        artist_albums = albums_by_artist.get(normalized, [])
        album_count = len(artist_albums)
        
        latest_release = None
        for album in sorted(artist_albums, key=lambda a: a.release_date or "", reverse=True):
            if album.release_date:
                latest_release = album.release_date
                break
        
        aggregated.append({
            "normalized": normalized,
            "name": display_name,
            "track_count": track_count,
            "album_count": album_count,
            "latest_release_date": latest_release,
            "albums": artist_albums,
        })
    
    # Apply search filter
    if search:
        search_clean = search.lstrip('#').strip().lower()
        search_lower = search_clean
        tag_term = f"%{search_clean}%"

        # Find artists whose public tracks match this tag/genre
        tag_matched_artists = set()
        if search_clean:
            tt_query = (
                select(Track.normalized_artist)
                .join(TrackTag, TrackTag.track_id == Track.id)
                .join(User, User.id == Track.uploader_id)
                .where(Track.is_public == True, Track.is_unavailable == False, User.hide_profile == False)
                .where(TrackTag.tag.ilike(tag_term))
                .where(Track.normalized_artist.is_not(None))
            )
            tt_res = await db.execute(tt_query.distinct())
            tag_matched_artists.update(row[0] for row in tt_res.all() if row[0])

            te_query = (
                select(Track.normalized_artist)
                .join(TrackEnrichment, TrackEnrichment.track_id == Track.id)
                .join(User, User.id == Track.uploader_id)
                .where(Track.is_public == True, Track.is_unavailable == False, User.hide_profile == False)
                .where(Track.normalized_artist.is_not(None))
                .where(or_(
                    TrackEnrichment.genre.ilike(tag_term),
                    func.cast(TrackEnrichment.tags, String).ilike(tag_term)
                ))
            )
            te_res = await db.execute(te_query.distinct())
            tag_matched_artists.update(row[0] for row in te_res.all() if row[0])

        aggregated = [
            a for a in aggregated 
            if search_lower in a["normalized"] or search_lower in a["name"].lower() or a["normalized"] in tag_matched_artists
        ]
    
    total = len(aggregated)
    
    # Sort - use secondary sort by name for stable pagination
    reverse = (sort_order == "desc")
    if sort_by == "track_count":
        aggregated.sort(key=lambda x: (x["track_count"], x["name"].lower()), reverse=reverse)
    elif sort_by == "album_count":
        aggregated.sort(key=lambda x: (x["album_count"], x["name"].lower()), reverse=reverse)
    elif sort_by == "latest_release":
        aggregated.sort(
            key=lambda x: (x["latest_release_date"] or "", x["name"].lower()),
            reverse=reverse
        )
    else:  # name
        aggregated.sort(key=lambda x: x["name"].lower(), reverse=reverse)
    
    # Paginate
    page_items = aggregated[offset:offset + limit]
    page = (offset // limit) + 1 if limit > 0 else 1

    # Load tags for artists on this page
    page_norm_artists = [a["normalized"] for a in page_items]
    artist_tags_map = await get_artists_tags(db, page_norm_artists)
    
    # Build response items
    items = []
    for artist_data in page_items:
        cover_url = None
        for album in sorted(artist_data["albums"], key=lambda a: a.release_date or "", reverse=True):
            if album.cover_url:
                cover_url = cover_url or album.cover_url
                break
        
        items.append(ArtistResponse(
            name=artist_data["name"],
            track_count=artist_data["track_count"],
            album_count=artist_data["album_count"],
            cover_url=cover_url,
            image_url=cover_url,
            tags=artist_tags_map.get(artist_data["normalized"]) or None,
            latest_release_date=artist_data["latest_release_date"],
        ))
    
    return ArtistsListResponse(
        items=items,
        total=total,
        page=page,
        per_page=limit,
    )


@router.get("/{artist_name}/info", response_model=ArtistInfoResponse)
async def get_artist_info(
    artist_name: str,
    scope: str = Query("library", pattern="^(library|global)$"),
    curator_id: Optional[int] = Query(None, description="Filter community albums by creator user ID"),
    kind: Optional[str] = Query(None, description="Filter albums by kind (album|ep|single|live|compilation|unreleased)"),
    include_drafts: bool = Query(False, description="Include current user's draft assemblies"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get artist info WITHOUT tracks (lightweight endpoint for initial page load).
    
    Returns artist metadata, primary/community album assemblies, appears-on albums,
    available curators for switching, and track count.
    """
    # Normalize default FastAPI Query(...) values when called directly in unit tests
    if not isinstance(curator_id, int):
        curator_id = None
    if not isinstance(kind, str):
        kind = None
    if not isinstance(include_drafts, bool):
        include_drafts = False

    artist_name = unquote(artist_name)
    normalized_search = normalize_artist(artist_name)
    
    # Find ALL tracks where this artist appears (primary + featured/collab/remix/prod)
    album_track_ids = await find_artist_track_ids(db, normalized_search, user.id, scope)
    track_count = len(album_track_ids)
    
    # Get sample artist name for display (prefer primary artist match)
    if album_track_ids:
        sample_result = await db.execute(
            select(Track.artist)
            .where(Track.id.in_(album_track_ids))
            .where(Track.normalized_artist == normalized_search)
            .where(Track.artist.isnot(None))
            .limit(1)
        )
        sample_artist = sample_result.scalar()
        if not sample_artist:
            sample_result = await db.execute(
                select(Track.artist)
                .where(Track.id.in_(album_track_ids))
                .where(Track.artist.isnot(None))
                .limit(1)
            )
            sample_artist = sample_result.scalar()
    else:
        sample_artist = None
    
    if track_count == 0:
        # Also allow artist pages if curated albums exist for this artist
        has_curated = await db.scalar(
            select(Album.id)
            .where(Album.normalized_artist == normalized_search)
            .where(or_(Album.status != "draft", Album.creator_id == user.id))
            .limit(1)
        )
        if not has_curated:
            detail = "Artist not found" if scope == "global" else "Artist not found in your library"
            raise HTTPException(status_code=404, detail=detail)
    
    actual_name = normalize_artist_display(sample_artist) if sample_artist else artist_name

    # Fetch all visible candidate albums:
    # 1) Albums whose primary normalized_artist matches (community assemblies live here regardless of library)
    # 2) Albums linked to artist's tracks (for Appears On / features)
    scope_album_counts = {}
    if album_track_ids:
        album_tracks_result = await db.execute(
            select(AlbumTrack.album_id, func.count(AlbumTrack.track_id))
            .where(AlbumTrack.track_id.in_(album_track_ids))
            .group_by(AlbumTrack.album_id)
        )
        scope_album_counts = {row[0]: row[1] for row in album_tracks_result.all()}

    vis_filter = or_(Album.status != "draft", Album.creator_id == user.id) if include_drafts or curator_id == user.id else (Album.status != "draft")
    if include_drafts:
        vis_filter = or_(Album.status != "draft", Album.creator_id == user.id)
    else:
        # Still show user's own drafts on artist page when no specific curator is selected or when curator_id == user.id
        vis_filter = or_(Album.status != "draft", Album.creator_id == user.id)

    candidate_cond = [Album.normalized_artist == normalized_search]
    if scope_album_counts:
        candidate_cond.append(Album.id.in_(scope_album_counts.keys()))

    albums_result = await db.execute(
        select(Album)
        .options(selectinload(Album.creator))
        .where(vis_filter)
        .where(or_(*candidate_cond))
        .order_by(desc(Album.is_official), desc(Album.upvotes_count), Album.release_date.desc().nullslast(), desc(Album.id))
    )
    all_candidate_albums = list(albums_result.scalars().all())

    # Get total track count per album for curated assemblies
    cand_ids = [a.id for a in all_candidate_albums]
    total_counts_map = {}
    upvoted_ids = set()
    if cand_ids:
        tc_res = await db.execute(
            select(AlbumTrack.album_id, func.count(AlbumTrack.id))
            .where(AlbumTrack.album_id.in_(cand_ids))
            .group_by(AlbumTrack.album_id)
        )
        total_counts_map = {row[0]: row[1] for row in tc_res.all()}

        uv_res = await db.execute(
            select(AlbumVote.album_id).where(AlbumVote.user_id == user.id, AlbumVote.album_id.in_(cand_ids))
        )
        upvoted_ids = {row[0] for row in uv_res.all()}

    primary_albums: list[Album] = []
    appears_on_albums: list[Album] = []

    for alb in all_candidate_albums:
        is_primary = (
            alb.normalized_artist == normalized_search
            or (alb.artist and normalize_artist(alb.artist) == normalized_search)
        )
        if is_primary:
            # Keep community curated albums AND ghost albums (full_tracklist populated) visible
            if scope == "library" and alb.creator_id is None and not alb.full_tracklist and scope_album_counts.get(alb.id, 0) == 0:
                continue
            primary_albums.append(alb)
        elif alb.artist and artist_matches_track(alb.artist, normalized_search):
            # Collaborations where artist is credited alongside another primary artist
            if scope == "library" and alb.creator_id is None and not alb.full_tracklist and scope_album_counts.get(alb.id, 0) == 0:
                continue
            appears_on_albums.append(alb)
        elif scope_album_counts.get(alb.id, 0) > 0:
            # Featured on another artist's album
            appears_on_albums.append(alb)

    # Build available curators list from primary albums before curator filtering
    curator_stats: dict[int, dict] = {}
    for alb in primary_albums:
        if alb.creator_id and alb.creator:
            cid = alb.creator_id
            if cid not in curator_stats:
                show_tg = (user.id == cid) or not getattr(alb.creator, "hide_telegram_id", False)
                avatar = getattr(alb.creator, "custom_avatar_url", None) or getattr(alb.creator, "photo_url", None)
                curator_stats[cid] = {
                    "id": cid,
                    "username": alb.creator.username if show_tg else None,
                    "display_name": alb.creator.display_name,
                    "avatar_url": avatar,
                    "albums_count": 0,
                    "upvotes_total": 0,
                }
            curator_stats[cid]["albums_count"] += 1
            curator_stats[cid]["upvotes_total"] += (alb.upvotes_count or 0)

    curators = sorted(curator_stats.values(), key=lambda c: (-c["upvotes_total"], -c["albums_count"]))

    # Apply curator_id / kind filters to primary albums
    filtered_primary = primary_albums
    if curator_id is not None:
        filtered_primary = [a for a in filtered_primary if a.creator_id == curator_id]
    if kind:
        filtered_primary = [a for a in filtered_primary if (getattr(a, "kind", "album") or "album") == kind]

    # Discover lightweight ghost releases from Deezer when no primary albums/ghosts are stored yet
    # or include unmaterialized releases from Deezer discography for seamless 1-click opening
    ghost_albums = []
    if curator_id is None:
        try:
            existing_dz_ids = {a.deezer_album_id for a in primary_albums if a.deezer_album_id}
            existing_norm_names = {a.normalized_name for a in primary_albums if a.normalized_name}
            dz_search = await deezer_client._request("search/artist", {"q": actual_name, "limit": 3})
            dz_artists = dz_search.get("data", []) if isinstance(dz_search, dict) else []
            dz_artist = next(
                (a for a in dz_artists if normalize_artist(a.get("name", "")) == normalized_search),
                dz_artists[0] if dz_artists else None,
            )
            if dz_artist:
                from shared.matching import normalize_album as _norm_alb
                dz_albums = await deezer_client.get_artist_top_albums(dz_artist["id"], limit=20)
                for item in dz_albums:
                    rtype = (item.get("record_type") or "album").lower()
                    if rtype == "single":
                        continue
                    dz_id = item.get("id")
                    title = item.get("title") or ""
                    if not dz_id or dz_id in existing_dz_ids or _norm_alb(title) in existing_norm_names:
                        continue
                    if kind and rtype != kind:
                        continue
                    ghost_albums.append({
                        "deezer_album_id": dz_id,
                        "name": title,
                        "artist": actual_name,
                        "cover_url": item.get("cover_xl") or item.get("cover_big") or item.get("cover_medium"),
                        "release_date": item.get("release_date"),
                        "kind": "ep" if rtype == "ep" else "compilation" if rtype == "compile" else "album",
                        "is_ghost": True,
                    })
        except Exception as e:
            logger.debug(f"Deezer ghost album discovery skipped for '{actual_name}': {e}")

    # Get cover URL from primary albums first, fallback to ghost albums, appears_on or track enrichment cover
    cover_url = None
    for album in primary_albums:
        if album.cover_url:
            cover_url = album.cover_url
            break
    if not cover_url:
        for ga in ghost_albums:
            if ga.get("cover_url"):
                cover_url = ga["cover_url"]
                break
    if not cover_url and album_track_ids:
        cover_url = await db.scalar(
            select(TrackEnrichment.cover_url)
            .where(TrackEnrichment.track_id.in_(album_track_ids))
            .where(TrackEnrichment.cover_url.is_not(None))
            .limit(1)
        )

    # Get artist tags (async, non-blocking for initial load)
    artist_tags = None
    try:
        if lastfm_client.is_configured:
            artist_tags = await lastfm_client.get_artist_top_tags(actual_name)
    except Exception as e:
        logger.warning(f"Failed to get artist tags: {e}")
    
    # Fallback to local DB tags if Last.fm returned no tags
    if not artist_tags:
        db_tags_map = await get_artists_tags(db, [normalized_search], limit_per_artist=6)
        artist_tags = db_tags_map.get(normalized_search) or None

    def _effective_count(alb: Album) -> int:
        if alb.creator_id is not None or alb.full_tracklist:
            return total_counts_map.get(alb.id, 0)
        return scope_album_counts.get(alb.id, total_counts_map.get(alb.id, 0))

    album_items = [
        album_to_response(
            album,
            track_count=_effective_count(album),
            viewer_id=user.id,
            is_upvoted=album.id in upvoted_ids,
        )
        for album in filtered_primary
    ]
    appears_on_items = [
        album_to_response(
            album,
            track_count=_effective_count(album),
            viewer_id=user.id,
            is_upvoted=album.id in upvoted_ids,
        )
        for album in appears_on_albums
    ]
    
    return ArtistInfoResponse(
        name=actual_name,
        track_count=track_count,
        album_count=len(album_items) + len(ghost_albums),
        cover_url=cover_url,
        image_url=cover_url,
        tags=artist_tags,
        albums=album_items,
        appears_on_albums=appears_on_items,
        curators=curators,
        ghost_albums=ghost_albums,
    )


@router.get("/{artist_name}", response_model=ArtistDetailResponse)
async def get_artist(
    artist_name: str,
    scope: str = Query("library", pattern="^(library|global)$"),
    include_tracks: bool = Query(False, description="Include all tracks (legacy mode, use /tracks endpoint instead)"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get artist details.
    
    By default, returns artist info WITHOUT tracks for performance.
    Use include_tracks=true for legacy behavior (all tracks in one response).
    
    RECOMMENDED: Use /{artist_name}/info + /{artist_name}/tracks for best performance.
    
    scope=library: only user's library tracks
    scope=global: all public tracks
    """
    artist_name = unquote(artist_name)
    normalized_search = normalize_artist(artist_name)
    
    # For performance: if not including tracks, use lightweight query
    if not include_tracks:
        # Get info without tracks
        info = await get_artist_info(artist_name, scope, user, db)
        return ArtistDetailResponse(
            name=info.name,
            track_count=info.track_count,
            album_count=info.album_count,
            cover_url=info.cover_url,
            image_url=info.image_url,
            tags=info.tags,
            albums=info.albums,
            tracks=[],  # Empty - use /tracks endpoint for paginated loading
        )
    
    # Legacy mode: include all tracks (not recommended for large libraries)
    # Find ALL tracks where this artist appears (primary + featured/collab/remix/prod)
    all_track_ids = await find_artist_track_ids(db, normalized_search, user.id, scope)
    
    if not all_track_ids:
        detail = "Artist not found" if scope == "global" else "Artist not found in your library"
        raise HTTPException(status_code=404, detail=detail)
    
    if scope == "global":
        tracks_result = await db.execute(
            select(Track)
            .where(Track.id.in_(all_track_ids))
            .options(
                selectinload(Track.enrichment),
                selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
            )
            .order_by(Track.play_count.desc(), Track.created_at.desc())
        )
        matching_tracks = list(tracks_result.unique().scalars().all())
        track_count = len(matching_tracks)
        
        # Get album track counts
        album_track_counts = {}
        for track in matching_tracks:
            for at in track.album_tracks:
                album_track_counts[at.album_id] = album_track_counts.get(at.album_id, 0) + 1
        
        # Get sample artist name for display (prefer primary match)
        sample_artist = next(
            (t.artist for t in matching_tracks if normalize_artist(t.artist) == normalized_search),
            matching_tracks[0].artist if matching_tracks else None
        )
        
        user_lib_result = await db.execute(
            select(UserLibrary.track_id)
            .where(UserLibrary.user_id == user.id)
        )
        user_library_ids = set(row[0] for row in user_lib_result.all())
        
        all_tracks_response = [
            track_to_response(track, in_library=track.id in user_library_ids)
            for track in matching_tracks
        ]
    else:
        tracks_result = await db.execute(
            select(Track, UserLibrary)
            .join(UserLibrary, UserLibrary.track_id == Track.id)
            .where(Track.id.in_(all_track_ids))
            .where(UserLibrary.user_id == user.id)
            .options(
                selectinload(Track.enrichment),
                selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
            )
            .order_by(UserLibrary.play_count.desc(), Track.title.asc())
        )
        matching_tracks = list(tracks_result.unique().all())
        track_count = len(matching_tracks)
        
        # Get album track counts
        album_track_counts = {}
        for track, _ in matching_tracks:
            for at in track.album_tracks:
                album_track_counts[at.album_id] = album_track_counts.get(at.album_id, 0) + 1
        
        # Get sample artist name for display (prefer primary match)
        sample_artist = next(
            (t.artist for t, _ in matching_tracks if normalize_artist(t.artist) == normalized_search),
            matching_tracks[0][0].artist if matching_tracks else None
        )
        
        all_tracks_response = [track_to_response(track, lib_entry) for track, lib_entry in matching_tracks]
    
    actual_name = normalize_artist_display(sample_artist) if sample_artist else artist_name
    
    # Get albums using normalized_artist
    albums_result = await db.execute(
        select(Album)
        .where(Album.normalized_artist == normalized_search)
        .order_by(Album.release_date.desc().nullslast())
    )
    all_artist_albums = list(albums_result.scalars().all())
    
    if scope == "library":
        albums = [a for a in all_artist_albums if album_track_counts.get(a.id, 0) > 0]
    else:
        albums = all_artist_albums
    
    cover_url = None
    for album in albums:
        if album.cover_url:
            cover_url = album.cover_url
            break
    
    artist_tags = None
    try:
        if lastfm_client.is_configured:
            artist_tags = await lastfm_client.get_artist_top_tags(actual_name)
    except Exception as e:
        logger.warning(f"Failed to get artist tags: {e}")
    

    album_items = [album_to_response(album, track_count=album_track_counts.get(album.id, 0)) for album in albums]
    
    return ArtistDetailResponse(
        name=actual_name,
        track_count=track_count,
        album_count=len(albums),
        cover_url=cover_url,
        image_url=cover_url,
        tags=artist_tags,
        albums=album_items,
        tracks=all_tracks_response,
    )


@router.get("/{artist_name}/tracks", response_model=ArtistTracksResponse)
async def get_artist_tracks(
    artist_name: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(30, ge=1, le=100),
    scope: str = Query("library", pattern="^(library|global)$"),
    role: str = Query("all", pattern="^(all|primary)$"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get paginated tracks for an artist.
    
    Finds tracks where the artist appears.
    role=all (default): primary + featured/collab/remix/prod
    role=primary: only tracks where this is the main artist
    """
    artist_name = unquote(artist_name)
    normalized_search = normalize_artist(artist_name)
    
    # Find tracks where this artist appears
    all_track_ids = await find_artist_track_ids(db, normalized_search, user.id, scope, primary_only=(role == "primary"))
    total = len(all_track_ids)
    
    if not all_track_ids:
        return ArtistTracksResponse(
            items=[],
            total=0,
            offset=offset,
            limit=limit,
        )
    
    # Get ordered page of track IDs
    if scope == "global":
        ids_result = await db.execute(
            select(Track.id)
            .where(Track.id.in_(all_track_ids))
            .order_by(Track.play_count.desc(), Track.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    else:
        ids_result = await db.execute(
            select(Track.id)
            .join(UserLibrary, UserLibrary.track_id == Track.id)
            .where(Track.id.in_(all_track_ids))
            .where(UserLibrary.user_id == user.id)
            .order_by(UserLibrary.play_count.desc(), Track.title.asc())
            .offset(offset)
            .limit(limit)
        )
    page_ids = [row[0] for row in ids_result.all()]
    
    if not page_ids:
        return ArtistTracksResponse(
            items=[],
            total=total,
            offset=offset,
            limit=limit,
        )
    
    # Load full track data for the page
    if scope == "global":
        tracks_result = await db.execute(
            select(Track)
            .where(Track.id.in_(page_ids))
            .options(
                selectinload(Track.enrichment),
                selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
            )
        )
        tracks_map = {t.id: t for t in tracks_result.unique().scalars().all()}
        
        # Get user's library status for these tracks
        user_lib_result = await db.execute(
            select(UserLibrary.track_id)
            .where(UserLibrary.user_id == user.id)
            .where(UserLibrary.track_id.in_(page_ids))
        )
        user_library_ids = set(row[0] for row in user_lib_result.all())
        
        # Preserve order from matching_ids
        tracks_response = [
            track_to_response(tracks_map[tid], in_library=tid in user_library_ids)
            for tid in page_ids if tid in tracks_map
        ]
    else:
        tracks_result = await db.execute(
            select(Track, UserLibrary)
            .join(UserLibrary, UserLibrary.track_id == Track.id)
            .where(Track.id.in_(page_ids))
            .where(UserLibrary.user_id == user.id)
            .options(
                selectinload(Track.enrichment),
                selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
            )
        )
        tracks_map = {t.id: (t, lib) for t, lib in tracks_result.unique().all()}
        
        # Preserve order from matching_ids
        tracks_response = [
            track_to_response(tracks_map[tid][0], tracks_map[tid][1])
            for tid in page_ids if tid in tracks_map
        ]
    
    return ArtistTracksResponse(
        items=tracks_response,
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/{artist_name}/ids")
async def get_artist_track_ids(
    artist_name: str,
    shuffle: bool = False,
    role: str = Query("all", pattern="^(all|primary)$"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all track IDs for an artist.
    
    Lightweight endpoint for shuffle - returns only IDs.
    role=all (default): primary + featured/collab/remix/prod
    role=primary: only tracks where this is the main artist
    """
    normalized_search = normalize_artist(artist_name)
    
    # Find tracks where this artist appears
    all_track_ids = await find_artist_track_ids(db, normalized_search, user.id, "library", primary_only=(role == "primary"))
    
    if not all_track_ids:
        return {"ids": [], "total": 0}
    
    # Apply ordering and filter only streamable tracks
    query = (
        select(Track.id)
        .where(Track.id.in_(all_track_ids))
        .where(streamable_track_filter())
    )
    if shuffle:
        query = query.order_by(func.random())
    else:
        query = query.order_by(Track.title.asc())
    
    result = await db.execute(query)
    matching_ids = list(result.scalars().all())
    
    return {"ids": matching_ids, "total": len(matching_ids)}


# Last.fm placeholder image hash (indicates no real image)
LASTFM_PLACEHOLDER_HASH = "2a96cbd8b46e442fc41c2b86b821562f"


@router.get("/{artist_name}/image")
async def get_artist_image(
    artist_name: str,
    response: Response,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get artist image URL with fallback priority:
    1. Last.fm artist image
    2. Deezer artist picture
    3. Latest album cover from library (by release_date)
    
    Returns: {"artist": str, "image_url": str | null, "source": str}
    """
    # Cache for 24 hours - artist images rarely change
    response.headers["Cache-Control"] = "public, max-age=86400, stale-while-revalidate=604800"
    
    normalized_search = normalize_artist(artist_name)
    
    # Priority 1: Try Last.fm
    try:
        if lastfm_client.is_configured:
            lastfm_info = await lastfm_client.get_artist_info(artist_name)
            if lastfm_info and lastfm_info.get("image_url"):
                image_url = lastfm_info["image_url"]
                # Check if it's not the Last.fm placeholder image
                if LASTFM_PLACEHOLDER_HASH not in image_url:
                    logger.debug(f"Artist image from Last.fm: {artist_name}")
                    return {
                        "artist": artist_name,
                        "image_url": image_url,
                        "source": "lastfm"
                    }
    except Exception as e:
        logger.warning(f"Last.fm artist lookup failed: {e}")
    
    # Priority 2: Try Deezer
    try:
        deezer_info = await deezer_client.search_artist(artist_name)
        if deezer_info and deezer_info.get("picture_url"):
            logger.debug(f"Artist image from Deezer: {artist_name}")
            return {
                "artist": artist_name,
                "image_url": deezer_info["picture_url"],
                "source": "deezer"
            }
    except Exception as e:
        logger.warning(f"Deezer artist lookup failed: {e}")
    
    # Priority 3: Latest album cover from library (by release_date)
    # Optimized: Use normalized_artist column
    try:
        # Get albums matching this artist by normalized_artist, sorted by release_date desc
        albums_result = await db.execute(
            select(Album)
            .where(Album.cover_url.isnot(None))
            .where(Album.normalized_artist == normalized_search)
            .order_by(Album.release_date.desc().nullslast())
            .limit(1)
        )
        album = albums_result.scalars().first()
        
        if album:
            logger.debug(f"Artist image from album '{album.name}': {artist_name}")
            return {
                "artist": artist_name,
                "image_url": album.cover_url,
                "source": "album",
                "album_name": album.name
            }
    except Exception as e:
        logger.warning(f"Album cover lookup failed: {e}")
    
    # No image found
    return {
        "artist": artist_name,
        "image_url": None,
        "source": None
    }
