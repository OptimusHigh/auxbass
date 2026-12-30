"""
TG Player API v2 - Artist Schemas
"""
from typing import Optional, List
from pydantic import BaseModel

from .common import PaginatedResponse
from .albums import AlbumResponse
from .tracks import TrackResponse


class ArtistResponse(BaseModel):
    """Artist summary response"""
    name: str
    track_count: int
    album_count: int = 0
    cover_url: Optional[str] = None
    image_url: Optional[str] = None  # Alias for cover_url (frontend compat)
    tags: Optional[List[str]] = None  # Last.fm tags for artist
    latest_release_date: Optional[str] = None  # For sorting by date


class ArtistsListResponse(PaginatedResponse):
    """Paginated artists list"""
    items: List[ArtistResponse]


class ArtistInfoResponse(BaseModel):
    """Artist info without tracks (lightweight)"""
    name: str
    track_count: int
    album_count: int
    cover_url: Optional[str] = None
    image_url: Optional[str] = None  # Alias for cover_url (frontend compat)
    tags: Optional[List[str]] = None  # Last.fm tags for artist
    albums: List[AlbumResponse] = []
    appears_on_albums: List[AlbumResponse] = []
    curators: List[dict] = []  # Available community curators for this artist's albums
    # Ghost/external albums discovered for this artist (not yet materialized or empty shell)
    ghost_albums: List[dict] = []


class ArtistTracksResponse(PaginatedResponse):
    """Paginated tracks for an artist"""
    items: List[TrackResponse]


class ArtistDetailResponse(BaseModel):
    """Artist with albums and all tracks (legacy - for backwards compat)"""
    name: str
    track_count: int
    album_count: int
    cover_url: Optional[str] = None
    image_url: Optional[str] = None  # Alias for cover_url (frontend compat)
    tags: Optional[List[str]] = None  # Last.fm tags for artist
    albums: List[AlbumResponse] = []
    tracks: List[TrackResponse] = []  # All tracks by this artist
