"""
TG Player API v2 - Social Router

User following, friends library access.
"""
import logging
from typing import Optional, List
from datetime import datetime

import json
import aiohttp
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlalchemy import select, func, delete, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from pydantic import BaseModel

from shared.config import get_settings
from shared.database import get_db
from shared.models import (
    User, UserFollow, UserLibrary, Track, TrackEnrichment,
    Playlist, PlaylistTrack, Album, AlbumTrack,
    UserExternalAccount, UserImportFile, UserChannel, ChannelMessage, ChannelMessageStatus
)

from api.routers.auth import get_current_user, require_premium

logger = logging.getLogger(__name__)
from api.utils.responses import track_to_response, build_track_search_filter, streamable_track_filter
from api.schemas.common import TelegramUser, PaginatedResponse
from api.schemas.tracks import TrackResponse
from bot.services.ingestion.pipeline import provider_registry, _find_existing_tracks_batch
from api.schemas.social import SoundCloudTrackItem, SoundCloudPlaylistItem


router = APIRouter(tags=["Social"])


# ============== Schemas ==============

class UserProfileResponse(BaseModel):
    id: int
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    display_name: str
    custom_nickname: Optional[str] = None
    avatar_url: Optional[str] = None
    hide_telegram_id: bool = False
    is_following: bool = False
    track_count: int = 0
    total_duration: int = 0
    playlist_count: int = 0
    album_count: int = 0
    followers_count: int = 0
    following_count: int = 0
    
    class Config:
        from_attributes = True


class UserListResponse(PaginatedResponse):
    items: List[UserProfileResponse]


class FollowRequest(BaseModel):
    user_id: int


class FriendLibraryResponse(BaseModel):
    user: UserProfileResponse
    recent_tracks: List[TrackResponse]
    public_playlists: List[dict]


class UserExternalAccountPublicResponse(BaseModel):
    provider: str
    username: str
    display_name: Optional[str] = None
    profile_url: Optional[str] = None
    permalink_url: Optional[str] = None
    avatar_url: Optional[str] = None
    likes_count: int = 0
    tracks_count: int = 0
    connected: bool = True
    show_on_profile: bool = True
    show_playlists: bool = True
    show_tracks: bool = True


# ============== Helper Functions ==============

def build_user_profile_response(
    u: User,
    viewer_id: int,
    stats: dict,
    is_following: bool = False,
) -> UserProfileResponse:
    """Build UserProfileResponse respecting hide_telegram_id for non-self requests"""
    is_self = (u.id == viewer_id)
    show_tg = is_self or not getattr(u, 'hide_telegram_id', False)
    
    avatar = getattr(u, 'custom_avatar_url', None) or getattr(u, 'photo_url', None)
    return UserProfileResponse(
        id=u.id,
        username=u.username if show_tg else None,
        first_name=u.first_name if show_tg else None,
        last_name=u.last_name if show_tg else None,
        display_name=u.display_name,
        custom_nickname=getattr(u, 'custom_nickname', None),
        avatar_url=avatar,
        hide_telegram_id=getattr(u, 'hide_telegram_id', False) or False,
        is_following=is_following,
        **stats,
    )

async def get_user_stats(db: AsyncSession, user_id: int) -> dict:
    """Get user's library statistics"""
    track_count = await db.scalar(
        select(func.count(UserLibrary.id))
        .where(UserLibrary.user_id == user_id)
    ) or 0
    
    total_duration = await db.scalar(
        select(func.coalesce(func.sum(Track.duration), 0))
        .join(UserLibrary, UserLibrary.track_id == Track.id)
        .where(UserLibrary.user_id == user_id)
    ) or 0
    
    playlist_count = await db.scalar(
        select(func.count(Playlist.id))
        .where(Playlist.owner_id == user_id, Playlist.is_public == True)
    ) or 0
    
    album_count = await db.scalar(
        select(func.count(func.distinct(AlbumTrack.album_id)))
        .join(Track, Track.id == AlbumTrack.track_id)
        .join(UserLibrary, UserLibrary.track_id == Track.id)
        .where(UserLibrary.user_id == user_id)
    ) or 0
    
    followers_count = await db.scalar(
        select(func.count(UserFollow.id))
        .where(UserFollow.following_id == user_id)
    ) or 0
    
    following_count = await db.scalar(
        select(func.count(UserFollow.id))
        .where(UserFollow.follower_id == user_id)
    ) or 0
    
    return {
        "track_count": track_count,
        "total_duration": int(total_duration),
        "playlist_count": playlist_count,
        "album_count": album_count,
        "followers_count": followers_count,
        "following_count": following_count,
    }


async def is_following(db: AsyncSession, follower_id: int, following_id: int) -> bool:
    """Check if user is following another user"""
    result = await db.scalar(
        select(UserFollow.id)
        .where(
            UserFollow.follower_id == follower_id,
            UserFollow.following_id == following_id
        )
    )
    return result is not None


# ============== Notification Helper ==============

async def send_subscription_notification(
    target_user_id: int,
    follower_name: str,
    follower_username: Optional[str] = None
):
    """
    Send notification to user about new follower via Telegram Bot API.
    This runs in background to not block the API response.
    """
    settings = get_settings()
    
    # Build notification message
    if follower_username:
        follower_link = f"<a href='https://t.me/{follower_username}'>{follower_name}</a>"
    else:
        follower_link = f"<b>{follower_name}</b>"
    
    message_text = (
        f"👤 <b>Новый подписчик!</b>\n\n"
        f"{follower_link} подписался на вашу медиатеку."
    )
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{settings.telegram_api_url}/bot{settings.bot_token}/sendMessage",
                json={
                    "chat_id": target_user_id,
                    "text": message_text,
                    "parse_mode": "HTML",
                    "disable_notification": False
                },
                timeout=aiohttp.ClientTimeout(total=10)
            ) as response:
                if response.status != 200:
                    text = await response.text()
                    logger.warning(f"Failed to send notification: {text}")
    except Exception as e:
        logger.error(f"Error sending subscription notification: {e}")


# ============== Following Endpoints ==============

@router.post("/follow")
async def follow_user(
    data: FollowRequest,
    background_tasks: BackgroundTasks,
    user: TelegramUser = Depends(require_premium),
    db: AsyncSession = Depends(get_db),
):
    """Follow a user. Requires connected channel."""
    if data.user_id == user.id:
        raise HTTPException(status_code=400, detail="Cannot follow yourself")
    
    # Check if target user exists
    target = await db.get(User, data.user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Check if already following
    existing = await db.scalar(
        select(UserFollow)
        .where(
            UserFollow.follower_id == user.id,
            UserFollow.following_id == data.user_id
        )
    )
    if existing:
        raise HTTPException(status_code=400, detail="Already following this user")
    
    # Create follow
    follow = UserFollow(
        follower_id=user.id,
        following_id=data.user_id,
    )
    db.add(follow)
    await db.commit()
    
    # Send notification if target user has notifications enabled
    if target.notify_subscription:
        # Get follower info for notification
        follower = await db.get(User, user.id)
        if follower:
            follower_name = follower.display_name
            follower_username = follower.username
            background_tasks.add_task(
                send_subscription_notification,
                target.id,
                follower_name,
                follower_username
            )
    
    return {"status": "followed", "user_id": data.user_id}


@router.post("/unfollow")
async def unfollow_user(
    data: FollowRequest,
    user: TelegramUser = Depends(require_premium),
    db: AsyncSession = Depends(get_db),
):
    """Unfollow a user. Requires connected channel."""
    result = await db.execute(
        delete(UserFollow)
        .where(
            UserFollow.follower_id == user.id,
            UserFollow.following_id == data.user_id
        )
    )
    
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Not following this user")
    
    await db.commit()
    
    return {"status": "unfollowed", "user_id": data.user_id}


@router.get("/following", response_model=UserListResponse)
async def get_following(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get users I'm following"""
    # Count
    total = await db.scalar(
        select(func.count(UserFollow.id))
        .where(UserFollow.follower_id == user.id)
    ) or 0
    
    # Get following
    offset = (page - 1) * per_page
    result = await db.execute(
        select(User)
        .join(UserFollow, UserFollow.following_id == User.id)
        .where(UserFollow.follower_id == user.id)
        .order_by(UserFollow.created_at.desc())
        .offset(offset)
        .limit(per_page)
    )
    users = result.scalars().all()
    
    items = []
    for u in users:
        stats = await get_user_stats(db, u.id)
        items.append(build_user_profile_response(u, user.id, stats, is_following=True))
    
    return UserListResponse(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
    )


@router.get("/followers", response_model=UserListResponse)
async def get_followers(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get my followers"""
    # Count
    total = await db.scalar(
        select(func.count(UserFollow.id))
        .where(UserFollow.following_id == user.id)
    ) or 0
    
    # Get followers
    offset = (page - 1) * per_page
    result = await db.execute(
        select(User)
        .join(UserFollow, UserFollow.follower_id == User.id)
        .where(UserFollow.following_id == user.id)
        .order_by(UserFollow.created_at.desc())
        .offset(offset)
        .limit(per_page)
    )
    users = result.scalars().all()
    
    items = []
    for u in users:
        stats = await get_user_stats(db, u.id)
        following = await is_following(db, user.id, u.id)
        items.append(build_user_profile_response(u, user.id, stats, is_following=following))
    
    return UserListResponse(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
    )


# ============== Search in Friends' Libraries ==============

@router.get("/friends/search")
async def search_friends_libraries(
    search: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Search tracks in libraries of users you follow.
    Returns tracks from friends that match the search query.
    Supports pagination via page/per_page.
    """
    # Get list of users we follow
    following_result = await db.execute(
        select(UserFollow.following_id)
        .where(UserFollow.follower_id == user.id)
    )
    following_ids = [row[0] for row in following_result.all()]
    
    logger.info(f"[Social Search] User {user.id} searching '{search}', following: {following_ids}")
    
    if not following_ids:
        return {
            "items": [],
            "total": 0,
            "page": page,
            "per_page": per_page,
        }
    
    # Search tracks in friends' libraries (indexes title, artist, file_name, user tags, and enrichment tags)
    search_filter = build_track_search_filter(search)
    
    # Count total unique tracks matching search across friends
    # Use a subquery to count distinct track_ids
    count_query = (
        select(func.count(func.distinct(Track.id)))
        .join(UserLibrary, UserLibrary.track_id == Track.id)
        .where(UserLibrary.user_id.in_(following_ids))
        .where(search_filter)
    )
    total = await db.scalar(count_query) or 0
    
    offset = (page - 1) * per_page
    
    query = (
        select(Track, UserLibrary, User)
        .join(UserLibrary, UserLibrary.track_id == Track.id)
        .join(User, User.id == UserLibrary.user_id)
        .where(UserLibrary.user_id.in_(following_ids))
        .where(search_filter)
        .options(
            selectinload(Track.enrichment),
            selectinload(Track.track_tags),
            selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
        )
        .order_by(UserLibrary.added_at.desc())
        .offset(offset)
        .limit(per_page)
    )
    
    result = await db.execute(query)
    rows = result.unique().all()
    
    logger.info(f"[Social Search] Found {len(rows)} tracks (total: {total}) for '{search}' page={page}")
    if rows:
        for track, lib_entry, owner in rows[:3]:
            logger.info(f"[Social Search]   - '{track.artist}' - '{track.title}'")
    
    
    # Build response with owner info
    items = []
    seen_track_ids = set()  # Avoid duplicates if multiple friends have same track
    
    for track, lib_entry, owner in rows:
        if track.id in seen_track_ids:
            continue
        seen_track_ids.add(track.id)
        
        # Check if current user has this track in library
        viewer_entry = await db.scalar(
            select(UserLibrary)
            .where(UserLibrary.user_id == user.id, UserLibrary.track_id == track.id)
        )
        
        track_data = track_to_response(track, viewer_entry)
        # Add owner info
        track_data_dict = track_data.model_dump() if hasattr(track_data, 'model_dump') else track_data.dict()
        owner_show_tg = (user.id == owner.id or not getattr(owner, 'hide_telegram_id', False))
        track_data_dict['owner'] = {
            'id': owner.id,
            'display_name': owner.display_name,
            'avatar_url': getattr(owner, 'custom_avatar_url', None) or getattr(owner, 'photo_url', None),
            'username': owner.username if owner_show_tg else None,
        }
        track_data_dict['in_library'] = viewer_entry is not None
        items.append(track_data_dict)
    
    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
    }


# ============== Updates Feed (Social & Global) ==============
@router.get("/feed")
async def get_social_feed(
    scope: str = Query("following", pattern="^(following|global)$"),
    page: int = Query(1, ge=1),
    per_page: int = Query(30, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get recent track upload feed.
    scope='following': uploads from users current user follows.
    scope='global': all public uploads across the platform.
    """
    base_track_filter = [
        Track.is_public == True,
        Track.is_unavailable == False,
        func.coalesce(User.hide_profile, False) == False,
    ]
    
    if scope == "following":
        following_result = await db.execute(
            select(UserFollow.following_id)
            .where(UserFollow.follower_id == user.id)
        )
        following_ids = [row[0] for row in following_result.all()]
        if not following_ids:
            return {
                "items": [],
                "total": 0,
                "page": page,
                "per_page": per_page,
                "has_more": False,
            }
        base_track_filter.append(Track.uploader_id.in_(following_ids))
    
    # Total count
    count_query = (
        select(func.count(Track.id))
        .join(User, User.id == Track.uploader_id)
        .where(*base_track_filter)
    )
    total = await db.scalar(count_query) or 0
    
    offset = (page - 1) * per_page
    query = (
        select(Track, User)
        .join(User, User.id == Track.uploader_id)
        .where(*base_track_filter)
        .options(
            selectinload(Track.enrichment),
            selectinload(Track.track_tags),
            selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
        )
        .order_by(desc(Track.created_at))
        .offset(offset)
        .limit(per_page)
    )
    result = await db.execute(query)
    rows = result.unique().all()
    
    # Batch query viewer's library entries for all tracks in this page
    track_ids = [track.id for track, uploader in rows]
    viewer_entries_map = {}
    if track_ids:
        viewer_entries_result = await db.execute(
            select(UserLibrary)
            .where(UserLibrary.user_id == user.id, UserLibrary.track_id.in_(track_ids))
        )
        for entry in viewer_entries_result.scalars().all():
            viewer_entries_map[entry.track_id] = entry
            
    items = []
    for track, uploader in rows:
        viewer_entry = viewer_entries_map.get(track.id)
        track_resp = track_to_response(track, viewer_entry)
        track_dict = track_resp.model_dump() if hasattr(track_resp, 'model_dump') else track_resp.dict()
        
        owner_show_tg = (user.id == uploader.id or not getattr(uploader, 'hide_telegram_id', False))
        avatar = getattr(uploader, 'custom_avatar_url', None) or getattr(uploader, 'photo_url', None)
        track_dict['uploader'] = {
            'id': uploader.id,
            'display_name': uploader.display_name,
            'avatar_url': avatar,
            'username': uploader.username if owner_show_tg else None,
        }
        track_dict['created_at'] = track.created_at.isoformat() if track.created_at else None
        track_dict['action_type'] = 'upload'
        items.append(track_dict)
        
    has_more = (offset + len(items)) < total
    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "has_more": has_more,
    }


# ============== User Profile & Library ==============

@router.get("/user/{user_id}", response_model=UserProfileResponse)
async def get_user_profile(
    user_id: int,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get user profile"""
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    
    stats = await get_user_stats(db, user_id)
    following = await is_following(db, user.id, user_id) if user_id != user.id else False
    
    return build_user_profile_response(target, user.id, stats, is_following=following)


@router.get("/user/{user_id}/library")
async def get_user_library(
    user_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get user's library (public tracks).
    For now, all tracks are visible if user has any public content.
    """
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Check if user has hidden their profile
    if target.hide_profile and user_id != user.id:
        raise HTTPException(status_code=403, detail="Пользователь скрыл свой профиль")
    
    # Count tracks
    total = await db.scalar(
        select(func.count(UserLibrary.id))
        .where(UserLibrary.user_id == user_id)
    ) or 0
    
    # Get tracks with enrichment
    offset = (page - 1) * per_page
    result = await db.execute(
        select(Track, UserLibrary)
        .join(UserLibrary, UserLibrary.track_id == Track.id)
        .where(UserLibrary.user_id == user_id)
        .options(
            selectinload(Track.enrichment),
            selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
        )
        .order_by(UserLibrary.added_at.desc())
        .offset(offset)
        .limit(per_page)
    )
    rows = result.unique().all()
    
    # For viewing friend's library, we pass None for lib_entry to not show
    # the viewer's own like status
    viewer_lib_entry = None
    items = []
    for track, lib_entry in rows:
        # Get viewer's library entry for this track
        viewer_entry = await db.scalar(
            select(UserLibrary)
            .where(UserLibrary.user_id == user.id, UserLibrary.track_id == track.id)
        )
        items.append(track_to_response(track, viewer_entry))
    
    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "user": {
            "id": target.id,
            "display_name": target.display_name,
            "avatar_url": getattr(target, 'custom_avatar_url', None) or getattr(target, 'photo_url', None),
            "username": target.username if (user.id == target.id or not getattr(target, 'hide_telegram_id', False)) else None,
        }
    }


@router.get("/user/{user_id}/ids")
async def get_user_track_ids(
    user_id: int,
    sort_by: str = Query("added_at", pattern="^(added_at|random)$"),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get all track IDs from a user's library for full-library shuffle.
    """
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    
    if target.hide_profile and user_id != user.id:
        raise HTTPException(status_code=403, detail="Пользователь скрыл свой профиль")
    
    query = (
        select(Track.id)
        .join(UserLibrary, UserLibrary.track_id == Track.id)
        .where(UserLibrary.user_id == user_id)
        .where(UserLibrary.is_disliked == False)
        .where(streamable_track_filter())
    )
    if sort_by == "random":
        query = query.order_by(func.random())
    else:
        query = query.order_by(desc(UserLibrary.added_at))
    
    result = await db.execute(query)
    ids = [row[0] for row in result.all()]
    return {"ids": ids, "total": len(ids)}


@router.get("/user/{user_id}/albums")
async def get_user_albums(
    user_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get albums that have tracks in user's library"""
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Check if user has hidden their profile
    if target.hide_profile and user_id != user.id:
        raise HTTPException(status_code=403, detail="Пользователь скрыл свой профиль")
    
    # Get unique albums from user's library
    offset = (page - 1) * per_page
    
    # Count unique albums
    total = await db.scalar(
        select(func.count(func.distinct(Album.id)))
        .join(AlbumTrack, AlbumTrack.album_id == Album.id)
        .join(Track, Track.id == AlbumTrack.track_id)
        .join(UserLibrary, UserLibrary.track_id == Track.id)
        .where(UserLibrary.user_id == user_id)
    ) or 0
    
    # Get albums with track counts
    result = await db.execute(
        select(
            Album,
            func.count(func.distinct(Track.id)).label("track_count")
        )
        .join(AlbumTrack, AlbumTrack.album_id == Album.id)
        .join(Track, Track.id == AlbumTrack.track_id)
        .join(UserLibrary, UserLibrary.track_id == Track.id)
        .where(UserLibrary.user_id == user_id)
        .group_by(Album.id)
        .order_by(func.count(func.distinct(Track.id)).desc())
        .offset(offset)
        .limit(per_page)
    )
    rows = result.all()
    
    items = []
    for album, track_count in rows:
        items.append({
            "id": album.id,
            "name": album.name,
            "artist": album.artist,
            "cover_url": album.cover_url,
            "release_date": album.release_date,
            "track_count": track_count,
            "total_tracks": album.total_tracks,
        })
    
    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "user": {
            "id": target.id,
            "display_name": target.display_name,
            "avatar_url": getattr(target, 'custom_avatar_url', None) or getattr(target, 'photo_url', None),
            "username": target.username if (user.id == target.id or not getattr(target, 'hide_telegram_id', False)) else None,
        }
    }


# ============== Search Users ==============

@router.get("/search")
async def search_users(
    q: Optional[str] = Query(None),
    query: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Search users by username or name"""
    page = page if isinstance(page, int) else getattr(page, "default", 1)
    per_page = per_page if isinstance(per_page, int) else getattr(per_page, "default", 20)

    raw_query = ""
    if isinstance(query, str):
        raw_query = query
    elif isinstance(q, str):
        raw_query = q
    raw_query = raw_query.strip()

    # Strip leading '@' in case user searches @username
    clean_q = raw_query.lstrip("@").strip()
    
    if len(clean_q) < 2:
        return UserListResponse(
            items=[],
            total=0,
            page=page,
            per_page=per_page,
        )

    search_pattern = f"%{clean_q}%"
    
    search_filter = or_(
        User.username.ilike(search_pattern),
        User.first_name.ilike(search_pattern),
        User.last_name.ilike(search_pattern),
        User.custom_nickname.ilike(search_pattern),
        (func.coalesce(User.first_name, '') + ' ' + func.coalesce(User.last_name, '')).ilike(search_pattern),
    )
    privacy_filter = func.coalesce(User.hide_from_search, False) == False

    # Count matching users (exclude hidden users and self)
    total = await db.scalar(
        select(func.count(User.id))
        .where(
            privacy_filter,
            User.id != user.id,  # Exclude self
            search_filter,
        )
    ) or 0
    
    # Get matching users (exclude hidden users and self)
    offset = (page - 1) * per_page
    result = await db.execute(
        select(User)
        .where(
            privacy_filter,
            User.id != user.id,  # Exclude self
            search_filter,
        )
        .order_by(User.username.nullslast(), User.first_name)
        .offset(offset)
        .limit(per_page)
    )
    users = result.scalars().all()
    
    items = []
    for u in users:
        stats = await get_user_stats(db, u.id)
        following = await is_following(db, user.id, u.id) if u.id != user.id else False
        items.append(build_user_profile_response(u, user.id, stats, is_following=following))
    
    return UserListResponse(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
    )


# ============== External Profile Integrations (SoundCloud & Spotify) ==============

@router.get("/user/{user_id}/external", response_model=List[UserExternalAccountPublicResponse])
async def get_user_external_accounts(
    user_id: int,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get connected external accounts for a user profile with privacy filtering."""
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    if target.hide_profile and user_id != user.id:
        raise HTTPException(status_code=403, detail="Пользователь скрыл свой профиль")

    accounts = (
        await db.scalars(
            select(UserExternalAccount)
            .where(UserExternalAccount.user_id == user_id)
            .order_by(UserExternalAccount.id.asc())
        )
    ).all()

    items = []
    is_self = (user.id == user_id)
    for acc in accounts:
        # If not self, hide accounts with show_on_profile == False
        if not is_self and not getattr(acc, "show_on_profile", True):
            continue

        items.append(
            UserExternalAccountPublicResponse(
                provider=acc.provider,
                username=acc.username,
                display_name=acc.display_name,
                profile_url=acc.profile_url,
                permalink_url=acc.profile_url,
                avatar_url=acc.avatar_url,
                likes_count=acc.likes_count or 0,
                tracks_count=acc.tracks_count or 0,
                connected=True,
                show_on_profile=getattr(acc, "show_on_profile", True) if getattr(acc, "show_on_profile", None) is not None else True,
                show_playlists=getattr(acc, "show_playlists", True) if getattr(acc, "show_playlists", None) is not None else True,
                show_tracks=getattr(acc, "show_tracks", True) if getattr(acc, "show_tracks", None) is not None else True,
            )
        )

    return items


@router.get("/user/{user_id}/external/{provider}/playlists")
async def get_user_external_playlists(
    user_id: int,
    provider: str,
    cursor: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get external playlists (SoundCloud user playlists or Spotify import files) respecting privacy."""
    limit = limit if isinstance(limit, int) else 50
    cursor = cursor if isinstance(cursor, str) else None

    if provider not in ("soundcloud", "spotify", "yandex"):
        raise HTTPException(status_code=400, detail="Unsupported provider")

    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    if target.hide_profile and user_id != user.id:
        raise HTTPException(status_code=403, detail="Пользователь скрыл свой профиль")

    account = await db.scalar(
        select(UserExternalAccount)
        .where(UserExternalAccount.user_id == user_id, UserExternalAccount.provider == provider)
    )
    if not account:
        return {"provider": provider, "total": 0, "items": []}

    is_self = (user.id == user_id)
    if not is_self:
        if not getattr(account, "show_on_profile", True) or not getattr(account, "show_playlists", True):
            return {"provider": provider, "total": 0, "items": []}

    if provider == "soundcloud":
        sc_provider = provider_registry.get_provider("soundcloud")
        if not sc_provider:
            raise HTTPException(status_code=500, detail="SoundCloud provider unavailable")

        ident = account.external_id or account.username
        try:
            playlists_raw, next_cursor = await sc_provider.fetch_user_playlists(
                ident, limit=limit, next_href=cursor, auth_token=account.auth_token if is_self else None, playlist_type="all"
            )
        except Exception as e:
            logger.error(f"Failed to fetch SoundCloud playlists for user {user_id}: {e}")
            return {"provider": "soundcloud", "total": 0, "items": []}

        items = [SoundCloudPlaylistItem(**p).model_dump() for p in playlists_raw]
        return {
            "provider": "soundcloud",
            "account": {
                "username": account.username,
                "display_name": account.display_name,
                "avatar_url": account.avatar_url,
                "profile_url": account.profile_url,
            },
            "total": len(items),
            "items": items,
            "next_cursor": next_cursor,
        }

    elif provider == "spotify":
        # For Spotify, fetch user's saved/backed up import playlists
        q = (
            select(UserImportFile)
            .where(UserImportFile.user_id == user_id, UserImportFile.provider == "spotify")
            .order_by(UserImportFile.id.desc())
            .limit(limit)
        )
        files = (await db.scalars(q)).all()
        items = []
        for f in files:
            summary = {}
            if f.summary_json:
                try:
                    summary = json.loads(f.summary_json)
                except Exception:
                    pass

            clean_name = f.filename.replace(".csv", "").replace("_", " ").title()
            items.append({
                "id": f.id,
                "title": clean_name,
                "filename": f.filename,
                "file_id": f.file_id,
                "track_count": f.total_tracks,
                "created_at": f.created_at.isoformat() if f.created_at else None,
                "summary": summary,
            })

        return {
            "provider": "spotify",
            "account": {
                "username": account.username,
                "display_name": account.display_name,
                "avatar_url": account.avatar_url,
                "profile_url": account.profile_url,
            },
            "total": len(items),
            "items": items,
        }

    elif provider == "yandex":
        if not account.auth_token:
            return {"provider": "yandex", "total": 0, "items": []}

        ym_provider = provider_registry.get_provider("yandex")
        if not ym_provider:
            raise HTTPException(status_code=500, detail="Yandex Music provider unavailable")

        try:
            res = await ym_provider.fetch_user_playlists(account.auth_token)
            if isinstance(res, tuple):
                playlists_raw, next_cursor = res
            else:
                playlists_raw, next_cursor = res, None
        except Exception as e:
            logger.error(f"Failed to fetch Yandex playlists for user {user_id}: {e}")
            return {"provider": "yandex", "total": 0, "items": []}

        items = [SoundCloudPlaylistItem(**p).model_dump() for p in playlists_raw]
        return {
            "provider": "yandex",
            "account": {
                "username": account.username,
                "display_name": account.display_name,
                "avatar_url": account.avatar_url,
                "profile_url": account.profile_url,
            },
            "total": len(items),
            "items": items,
            "next_cursor": next_cursor,
        }


@router.get("/user/{user_id}/external/{provider}/tracks")
async def get_user_external_tracks(
    user_id: int,
    provider: str,
    cursor: Optional[str] = None,
    limit: int = Query(40, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get external uploaded tracks/releases (SoundCloud) respecting privacy."""
    limit = limit if isinstance(limit, int) else 40
    cursor = cursor if isinstance(cursor, str) else None

    if provider not in ("soundcloud", "spotify", "yandex"):
        raise HTTPException(status_code=400, detail="Unsupported provider")

    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    if target.hide_profile and user_id != user.id:
        raise HTTPException(status_code=403, detail="Пользователь скрыл свой профиль")

    account = await db.scalar(
        select(UserExternalAccount)
        .where(UserExternalAccount.user_id == user_id, UserExternalAccount.provider == provider)
    )
    if not account:
        return {"provider": provider, "total": 0, "items": []}

    is_self = (user.id == user_id)
    if not is_self:
        if not getattr(account, "show_on_profile", True) or not getattr(account, "show_tracks", True):
            return {"provider": provider, "total": 0, "items": []}

    if provider == "soundcloud":
        sc_provider = provider_registry.get_provider("soundcloud")
        if not sc_provider:
            raise HTTPException(status_code=500, detail="SoundCloud provider unavailable")

        ident = account.external_id or account.username
        try:
            tracks_meta, next_cursor = await sc_provider.fetch_user_tracks(
                ident, limit=limit, next_href=cursor, auth_token=account.auth_token if is_self else None
            )
        except Exception as e:
            logger.error(f"Failed to fetch SoundCloud user tracks for {account.username}: {e}")
            return {"provider": "soundcloud", "total": 0, "items": []}

        # Check against viewer library and viewer channel backup status
        user_lib_q = select(UserLibrary.track_id).where(UserLibrary.user_id == user.id)
        user_lib_track_ids = set((await db.scalars(user_lib_q)).all())

        user_ch_q = (
            select(ChannelMessage.track_id)
            .join(UserChannel, ChannelMessage.channel_id == UserChannel.id)
            .where(UserChannel.user_id == user.id, ChannelMessage.status == ChannelMessageStatus.SENT)
        )
        user_channel_track_ids = set((await db.scalars(user_ch_q)).all())

        existing_tracks = await _find_existing_tracks_batch(tracks_meta, session=db)

        items: List[SoundCloudTrackItem] = []
        for t, existing in zip(tracks_meta, existing_tracks):
            already_in_tg = existing is not None
            in_lib = (existing.id in user_lib_track_ids) if existing else False
            in_chan = (existing.id in user_channel_track_ids) if existing else False
            existing_id = existing.id if existing else None

            items.append(
                SoundCloudTrackItem(
                    url=t.url,
                    title=t.title,
                    artist=t.artist,
                    duration=t.duration,
                    cover_url=t.cover_url,
                    genre=t.extra.get("genre") if t.extra else None,
                    tags=t.extra.get("tags") if t.extra else None,
                    in_library=in_lib,
                    in_channel=in_chan,
                    already_in_tg=already_in_tg,
                    track_id=existing_id,
                    created_at=t.extra.get("created_at") if t.extra else None,
                )
            )

        return {
            "provider": "soundcloud",
            "account": {
                "username": account.username,
                "display_name": account.display_name,
                "avatar_url": account.avatar_url,
                "profile_url": account.profile_url,
            },
            "total_tracks": account.tracks_count or len(items),
            "items": [it.model_dump() for it in items],
            "next_cursor": next_cursor,
        }

    return {"provider": provider, "total_tracks": 0, "items": []}


@router.get("/user/{user_id}/external/soundcloud/playlists/{playlist_id}/tracks")
async def get_user_external_soundcloud_playlist_tracks(
    user_id: int,
    playlist_id: str,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch tracks of a user's SoundCloud playlist with viewer library & backup status."""
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    if target.hide_profile and user_id != user.id:
        raise HTTPException(status_code=403, detail="Пользователь скрыл свой профиль")

    account = await db.scalar(
        select(UserExternalAccount)
        .where(UserExternalAccount.user_id == user_id, UserExternalAccount.provider == "soundcloud")
    )
    if not account:
        raise HTTPException(status_code=404, detail="SoundCloud аккаунт не найден")

    is_self = (user.id == user_id)
    if not is_self:
        if not getattr(account, "show_on_profile", True) or not getattr(account, "show_playlists", True):
            raise HTTPException(status_code=403, detail="Плейлисты SoundCloud скрыты пользователем")

    sc_provider = provider_registry.get_provider("soundcloud")
    if not sc_provider:
        raise HTTPException(status_code=500, detail="SoundCloud provider unavailable")

    try:
        playlist_info, tracks_meta = await sc_provider.fetch_playlist_tracks(
            playlist_id, auth_token=account.auth_token if is_self else None
        )
    except Exception as e:
        logger.error(f"Failed to fetch SoundCloud playlist tracks for user {user_id}: {e}")
        raise HTTPException(status_code=502, detail=f"Не удалось получить треки плейлиста: {str(e)}")

    user_lib_q = select(UserLibrary.track_id).where(UserLibrary.user_id == user.id)
    user_lib_track_ids = set((await db.scalars(user_lib_q)).all())

    user_ch_q = (
        select(ChannelMessage.track_id)
        .join(UserChannel, ChannelMessage.channel_id == UserChannel.id)
        .where(UserChannel.user_id == user.id, ChannelMessage.status == ChannelMessageStatus.SENT)
    )
    user_channel_track_ids = set((await db.scalars(user_ch_q)).all())

    existing_tracks = await _find_existing_tracks_batch(tracks_meta, session=db)

    items: List[SoundCloudTrackItem] = []
    for t, existing in zip(tracks_meta, existing_tracks):
        already_in_tg = existing is not None
        in_lib = (existing.id in user_lib_track_ids) if existing else False
        in_chan = (existing.id in user_channel_track_ids) if existing else False
        existing_id = existing.id if existing else None

        items.append(
            SoundCloudTrackItem(
                url=t.url,
                title=t.title,
                artist=t.artist,
                duration=t.duration,
                cover_url=t.cover_url,
                genre=t.extra.get("genre") if t.extra else None,
                tags=t.extra.get("tags") if t.extra else None,
                in_library=in_lib,
                in_channel=in_chan,
                already_in_tg=already_in_tg,
                track_id=existing_id,
                track_number=t.track_number,
            )
        )

    return {
        "provider": "soundcloud",
        "playlist": SoundCloudPlaylistItem(**playlist_info).model_dump(),
        "total_tracks": len(items),
        "tracks": [it.model_dump() for it in items],
    }
