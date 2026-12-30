"""
TG Player API v2 - Album Schemas
"""
from typing import Optional, List, Literal
from datetime import datetime
from pydantic import BaseModel, Field

from .common import PaginatedResponse
from .tracks import TrackResponse


AlbumKind = Literal["album", "ep", "single", "live", "compilation", "unreleased"]
AlbumStatus = Literal["draft", "published", "verified"]


class AlbumCreatorInfo(BaseModel):
    """Curator/creator info for community album assemblies"""
    id: int
    username: Optional[str] = None
    display_name: str
    avatar_url: Optional[str] = None


class AlbumTracklistItem(BaseModel):
    """Single track in full album tracklist"""
    track_number: int
    title: str
    artist: str = ""
    duration: int = 0  # seconds
    deezer_id: Optional[int] = None
    
    # Status in user's library / curated slot
    in_library: bool = False
    track_id: Optional[int] = None  # Track ID if bound
    track: Optional[TrackResponse] = None  # Full track data if bound


class GhostTrackCandidate(BaseModel):
    """Candidate track from DB suggested for a ghost slot"""
    track: TrackResponse
    score: float
    match_reason: str = "title"


class GhostSlotBindRequest(BaseModel):
    """Bind or clear a track on a ghost slot position in an album"""
    track_number: int = Field(..., ge=1)
    track_id: Optional[int] = None  # None = unbind back to ghost slot
    title: Optional[str] = Field(None, max_length=255)
    artist: Optional[str] = Field(None, max_length=255)
    duration: Optional[int] = Field(None, ge=0)


class GhostSlotAddRequest(BaseModel):
    """Append a new ghost slot to an album tracklist"""
    title: str = Field(..., min_length=1, max_length=255)
    artist: Optional[str] = Field(None, max_length=255)
    duration: int = Field(0, ge=0)


class GhostDiscoverRequest(BaseModel):
    """Discover real releases (albums/EPs) for an artist from Deezer as ghost albums"""
    artist: str = Field(..., min_length=1, max_length=255)
    limit: int = Field(12, ge=1, le=25)


class GhostCreateFromDeezerRequest(BaseModel):
    """Materialize a ghost album from a Deezer release (if not yet in DB)"""
    deezer_album_id: int
    artist: str = Field(..., min_length=1, max_length=255)


class AlbumResponse(BaseModel):
    """Album response"""
    id: int
    name: str
    artist: str
    cover_url: Optional[str] = None
    release_date: Optional[str] = None  # YYYY-MM-DD string
    track_count: int = 0  # Tracks in user's library / assembly
    total_tracks: Optional[int] = None  # Total tracks in album (from Deezer or assembly)
    deezer_album_id: Optional[int] = None
    has_full_tracklist: bool = False  # Whether we have full tracklist data
    tags: Optional[List[str]] = None  # Tags from track enrichments or Last.fm

    # Community curation fields
    creator_id: Optional[int] = None
    creator: Optional[AlbumCreatorInfo] = None
    kind: str = "album"  # album | ep | single | live | compilation | unreleased
    status: str = "published"  # draft | published | verified
    description: Optional[str] = None
    is_official: bool = False
    forked_from_id: Optional[int] = None
    upvotes_count: int = 0
    is_upvoted: bool = False
    is_owner: bool = False

    class Config:
        from_attributes = True


class AlbumsListResponse(PaginatedResponse):
    """Paginated albums list"""
    items: List[AlbumResponse]


class AlbumDetailResponse(AlbumResponse):
    """Album with tracks and full tracklist for missing track display"""
    tracks: List[TrackResponse]  # Tracks in user's library / assembly
    full_tracklist: Optional[List[AlbumTracklistItem]] = None  # Complete album tracklist


class AlbumResolveResponse(BaseModel):
    """Response when resolving an album for a track or by name"""
    album_id: int
    name: str
    artist: str


class AlbumAutoDraftRequest(BaseModel):
    """Request to auto-build a draft album assembly from library/global tracks & external metadata"""
    artist: str = Field(..., min_length=1, max_length=255)
    name: Optional[str] = Field(None, max_length=255)
    kind: AlbumKind = "album"
    release_date: Optional[str] = Field(None, max_length=20)
    use_external_tracklist: bool = True


class AlbumDraftCandidateTrack(BaseModel):
    """Candidate track suggested by auto-draft builder"""
    track_id: int
    track_number: int
    track: TrackResponse
    match_reason: str = "enrichment"


class AlbumAutoDraftResponse(BaseModel):
    """Auto-generated draft payload for user review & manual tweaking"""
    name: str
    artist: str
    kind: AlbumKind = "album"
    cover_url: Optional[str] = None
    release_date: Optional[str] = None
    description: Optional[str] = None
    deezer_album_id: Optional[int] = None
    tracks: List[AlbumDraftCandidateTrack] = []
    available_artist_tracks: List[TrackResponse] = []


class AlbumCreateRequest(BaseModel):
    """Create a community-curated album assembly (draft or published)"""
    name: str = Field(..., min_length=1, max_length=255)
    artist: str = Field(..., min_length=1, max_length=255)
    kind: AlbumKind = "album"
    status: Literal["draft", "published"] = "published"
    description: Optional[str] = Field(None, max_length=2000)
    cover_url: Optional[str] = Field(None, max_length=500)
    release_date: Optional[str] = Field(None, max_length=20)
    deezer_album_id: Optional[int] = None
    track_ids: List[int] = Field(default_factory=list)
    full_tracklist: Optional[List[dict]] = None
    forked_from_id: Optional[int] = None


class AlbumUpdateRequest(BaseModel):
    """Update a community-curated album assembly"""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    artist: Optional[str] = Field(None, min_length=1, max_length=255)
    kind: Optional[AlbumKind] = None
    status: Optional[Literal["draft", "published"]] = None
    description: Optional[str] = Field(None, max_length=2000)
    cover_url: Optional[str] = Field(None, max_length=500)
    release_date: Optional[str] = Field(None, max_length=20)
    track_ids: Optional[List[int]] = None
    full_tracklist: Optional[List[dict]] = None
