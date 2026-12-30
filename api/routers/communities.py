"""
TG Player API v2 - Communities Router

Music communities & artist public pages backed by Telegram channels.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import String, desc, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.routers.auth import get_current_user
from api.schemas.common import TelegramUser
from api.utils.bot_helpers import get_bot
from api.utils.responses import build_track_search_filter, streamable_track_filter, track_to_response
from bot.services.communities.service import community_service, slugify_community
from shared.database import get_db
from shared.models import (
    Album,
    AlbumTrack,
    Community,
    CommunityFollow,
    CommunityKind,
    CommunityPost,
    CommunityPostLike,
    CommunityPostTrack,
    Track,
    UserLibrary,
    utcnow,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Communities"])


# ============== Schemas ==============

class CommunityUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    slug: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=2000)
    kind: Optional[CommunityKind] = None
    is_public: Optional[bool] = None
    external_links: Optional[List[Dict[str, str]]] = None


# ============== Helpers ==============

async def _resolve_community(db: AsyncSession, slug_or_id: str) -> Community:
    # Check slug first so numeric slugs never collide with primary-key IDs
    comm = await db.scalar(
        select(Community).where(Community.slug == slug_or_id.lower())
    )
    if not comm and slug_or_id.isdigit():
        comm = await db.get(Community, int(slug_or_id))
    if not comm:
        raise HTTPException(status_code=404, detail="Сообщество не найдено")
    return comm


def _check_community_access(comm: Community, user_id: int) -> None:
    if not comm.is_active and comm.owner_id != user_id:
        raise HTTPException(status_code=404, detail="Сообщество отключено")
    if not comm.is_public and comm.owner_id != user_id:
        raise HTTPException(status_code=403, detail="Это приватное сообщество")


def _check_community_admin(comm: Community, user_id: int) -> None:
    if comm.owner_id != user_id:
        raise HTTPException(status_code=403, detail="Только владелец паблика может выполнять это действие")


_RESERVED_SLUGS = {"feed", "posts", "all", "following", "mine"}


def _build_hashtag_filter(clean_tag: str):
    ascii_json = json.dumps(clean_tag, ensure_ascii=True)
    return or_(
        CommunityPost.hashtags.cast(String).ilike(f'%"{clean_tag}"%'),
        CommunityPost.hashtags.cast(String).contains(ascii_json),
        CommunityPost.text.ilike(f"%#{clean_tag}%"),
    )


def _sanitize_external_links(links: Optional[List[Dict[str, str]]]) -> Optional[List[Dict[str, str]]]:
    if links is None:
        return None
    sanitized: List[Dict[str, str]] = []
    for item in links[:20]:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            raise HTTPException(status_code=400, detail="Ссылки должны начинаться с http:// или https://")
        sanitized.append({
            "label": str(item.get("label") or url)[:100],
            "url": url[:500],
            "platform": str(item.get("platform") or "other")[:30],
        })
    return sanitized


async def _get_community_stats(db: AsyncSession, community_id: int) -> Dict[str, Any]:
    posts_count = await db.scalar(
        select(func.count(CommunityPost.id)).where(CommunityPost.community_id == community_id)
    ) or 0

    last_post_at = await db.scalar(
        select(func.max(CommunityPost.published_at)).where(CommunityPost.community_id == community_id)
    )

    track_stats_row = (
        await db.execute(
            select(
                func.count(func.distinct(Track.id)),
                func.coalesce(func.sum(Track.duration), 0),
            )
            .select_from(CommunityPostTrack)
            .join(CommunityPost, CommunityPost.id == CommunityPostTrack.post_id)
            .join(Track, Track.id == CommunityPostTrack.track_id)
            .where(
                CommunityPost.community_id == community_id,
                streamable_track_filter(),
            )
        )
    ).first()
    tracks_count = int(track_stats_row[0] or 0) if track_stats_row else 0

    # Total duration across distinct community tracks
    distinct_track_ids_sq = (
        select(func.distinct(CommunityPostTrack.track_id).label("tid"))
        .join(CommunityPost, CommunityPost.id == CommunityPostTrack.post_id)
        .where(CommunityPost.community_id == community_id)
        .subquery()
    )
    total_duration = await db.scalar(
        select(func.coalesce(func.sum(Track.duration), 0))
        .join(distinct_track_ids_sq, distinct_track_ids_sq.c.tid == Track.id)
        .where(streamable_track_filter())
    ) or 0

    # Count multi-track release posts (>= 2 tracks)
    rel_posts_sq = (
        select(CommunityPost.id)
        .join(CommunityPostTrack, CommunityPostTrack.post_id == CommunityPost.id)
        .where(CommunityPost.community_id == community_id)
        .group_by(CommunityPost.id)
        .having(func.count(CommunityPostTrack.id) >= 2)
        .subquery()
    )
    releases_count = await db.scalar(select(func.count()).select_from(rel_posts_sq)) or 0

    # Count enriched albums (>= 2 community tracks)
    alb_sq = (
        select(Album.id)
        .join(AlbumTrack, AlbumTrack.album_id == Album.id)
        .join(CommunityPostTrack, CommunityPostTrack.track_id == AlbumTrack.track_id)
        .join(CommunityPost, CommunityPost.id == CommunityPostTrack.post_id)
        .where(CommunityPost.community_id == community_id)
        .group_by(Album.id)
        .having(func.count(func.distinct(AlbumTrack.track_id)) >= 2)
        .subquery()
    )
    albums_count = await db.scalar(select(func.count()).select_from(alb_sq)) or 0

    followers_count = await db.scalar(
        select(func.count(CommunityFollow.id)).where(CommunityFollow.community_id == community_id)
    ) or 0

    return {
        "posts_count": posts_count,
        "tracks_count": tracks_count,
        "total_duration": int(total_duration),
        "releases_count": int(releases_count),
        "albums_count": int(albums_count),
        "followers_count": followers_count,
        "last_post_at": last_post_at.isoformat() if last_post_at else None,
    }


def _serialize_community(
    comm: Community,
    stats: Dict[str, int],
    *,
    viewer_id: int,
    is_following: bool,
) -> Dict[str, Any]:
    avatar_url = f"/api/images/{comm.avatar_file_id}" if comm.avatar_file_id else None
    cover_url = f"/api/images/{comm.cover_file_id}" if comm.cover_file_id else None
    return {
        "id": comm.id,
        "tg_chat_id": comm.tg_chat_id,
        "slug": comm.slug,
        "username": comm.username,
        "title": comm.title,
        "description": comm.description,
        "kind": comm.kind.value if isinstance(comm.kind, CommunityKind) else str(comm.kind),
        "avatar_url": avatar_url,
        "cover_url": cover_url,
        "owner_id": comm.owner_id,
        "is_owner": comm.owner_id == viewer_id,
        "is_public": comm.is_public,
        "is_active": comm.is_active,
        "is_following": is_following,
        "pinned_post_id": comm.pinned_post_id,
        "external_links": comm.external_links or [],
        "tg_url": f"https://t.me/{comm.username}" if comm.username else None,
        "created_at": comm.created_at.isoformat() if comm.created_at else None,
        **stats,
    }


async def _serialize_posts(
    db: AsyncSession,
    posts: List[CommunityPost],
    viewer_id: int,
    communities_map: Optional[Dict[int, Community]] = None,
) -> List[Dict[str, Any]]:
    if not posts:
        return []

    post_ids = [p.id for p in posts]

    # Batch track IDs -> viewer library status
    all_track_ids: List[int] = []
    for p in posts:
        for pt in p.post_tracks:
            if pt.track:
                all_track_ids.append(pt.track.id)

    viewer_lib_map: Dict[int, UserLibrary] = {}
    if all_track_ids:
        lib_rows = await db.execute(
            select(UserLibrary).where(
                UserLibrary.user_id == viewer_id,
                UserLibrary.track_id.in_(set(all_track_ids)),
            )
        )
        for entry in lib_rows.scalars().all():
            viewer_lib_map[entry.track_id] = entry

    # Batch post likes count & viewer liked status
    like_counts_rows = await db.execute(
        select(CommunityPostLike.post_id, func.count(CommunityPostLike.id))
        .where(CommunityPostLike.post_id.in_(post_ids))
        .group_by(CommunityPostLike.post_id)
    )
    likes_count_map = {pid: cnt for pid, cnt in like_counts_rows.all()}

    viewer_likes_rows = await db.execute(
        select(CommunityPostLike.post_id).where(
            CommunityPostLike.user_id == viewer_id,
            CommunityPostLike.post_id.in_(post_ids),
        )
    )
    viewer_liked_set = {r[0] for r in viewer_likes_rows.all()}

    items: List[Dict[str, Any]] = []
    for post in posts:
        tracks_payload = []
        for pt in sorted(post.post_tracks, key=lambda x: x.position):
            if not pt.track:
                continue
            tr_resp = track_to_response(pt.track, viewer_lib_map.get(pt.track.id))
            tr_dict = tr_resp.model_dump() if hasattr(tr_resp, "model_dump") else tr_resp.dict()
            tracks_payload.append(tr_dict)

        photo_urls = [f"/api/images/{fid}" for fid in (post.photos or []) if fid]

        comm_summary = None
        if communities_map and post.community_id in communities_map:
            c = communities_map[post.community_id]
            comm_summary = {
                "id": c.id,
                "slug": c.slug,
                "title": c.title,
                "kind": c.kind.value if isinstance(c.kind, CommunityKind) else str(c.kind),
                "avatar_url": f"/api/images/{c.avatar_file_id}" if c.avatar_file_id else None,
            }

        items.append({
            "id": post.id,
            "community_id": post.community_id,
            "community": comm_summary,
            "tg_message_id": post.tg_message_id,
            "text": post.text,
            "hashtags": post.hashtags or [],
            "links": post.links or [],
            "photo_urls": photo_urls,
            "tracks": tracks_payload,
            "has_pending_audio": bool(post.has_pending_audio),
            "has_pending_photo": bool(post.has_pending_photo),
            "media_hints": post.media_hints or [],
            "tg_post_url": post.tg_post_url,
            "is_pinned": bool(post.is_pinned),
            "likes_count": likes_count_map.get(post.id, 0),
            "is_liked": post.id in viewer_liked_set,
            "published_at": post.published_at.isoformat() if post.published_at else None,
        })

    return items


# ============== Endpoints ==============

@router.get("")
async def list_communities(
    filter: str = Query("all", pattern="^(all|following|mine)$"),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(30, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List public communities, followed communities, or communities owned by user."""
    following_rows = await db.execute(
        select(CommunityFollow.community_id).where(CommunityFollow.user_id == user.id)
    )
    following_ids = {r[0] for r in following_rows.all()}

    stmt = select(Community).where(Community.is_active == True)

    if filter == "mine":
        stmt = stmt.where(Community.owner_id == user.id)
    elif filter == "following":
        if not following_ids:
            return {"items": [], "total": 0, "page": page, "per_page": per_page}
        stmt = stmt.where(Community.id.in_(following_ids))
        stmt = stmt.where(or_(Community.is_public == True, Community.owner_id == user.id))
    else:
        stmt = stmt.where(or_(Community.is_public == True, Community.owner_id == user.id))

    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Community.title.ilike(q),
                Community.username.ilike(q),
                Community.slug.ilike(q),
                Community.description.ilike(q),
            )
        )

    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    offset = (page - 1) * per_page

    last_activity_sq = (
        select(
            CommunityPost.community_id.label("community_id"),
            func.max(CommunityPost.published_at).label("last_post_at"),
        )
        .group_by(CommunityPost.community_id)
        .subquery()
    )

    rows = await db.execute(
        stmt
        .outerjoin(last_activity_sq, last_activity_sq.c.community_id == Community.id)
        .order_by(
            desc(func.coalesce(last_activity_sq.c.last_post_at, Community.created_at)),
            desc(Community.created_at),
        )
        .offset(offset)
        .limit(per_page)
    )
    communities = rows.scalars().all()

    items = []
    for comm in communities:
        stats = await _get_community_stats(db, comm.id)
        items.append(
            _serialize_community(
                comm,
                stats,
                viewer_id=user.id,
                is_following=comm.id in following_ids,
            )
        )

    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
    }


@router.get("/feed")
async def get_communities_feed(
    scope: str = Query("following", pattern="^(following|global)$"),
    only_music: bool = Query(False),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=50),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Combined wall feed across followed or all public communities."""
    if scope == "following":
        f_rows = await db.execute(
            select(CommunityFollow.community_id).where(CommunityFollow.user_id == user.id)
        )
        comm_ids = [r[0] for r in f_rows.all()]
        if not comm_ids:
            return {"items": [], "total": 0, "page": page, "per_page": per_page, "has_more": False}
        comm_stmt = select(Community).where(
            Community.id.in_(comm_ids),
            Community.is_active == True,
            or_(Community.is_public == True, Community.owner_id == user.id),
        )
    else:
        comm_stmt = select(Community).where(
            Community.is_active == True,
            Community.is_public == True,
        )

    comm_rows = (await db.execute(comm_stmt)).scalars().all()
    if not comm_rows:
        return {"items": [], "total": 0, "page": page, "per_page": per_page, "has_more": False}

    communities_map = {c.id: c for c in comm_rows}
    allowed_ids = list(communities_map.keys())

    post_stmt = select(CommunityPost).where(CommunityPost.community_id.in_(allowed_ids))
    if only_music:
        post_stmt = post_stmt.where(
            or_(
                CommunityPost.id.in_(select(CommunityPostTrack.post_id)),
                CommunityPost.has_pending_audio == True,
            )
        )

    total = await db.scalar(select(func.count()).select_from(post_stmt.subquery())) or 0
    offset = (page - 1) * per_page

    rows = await db.execute(
        post_stmt
        .options(
            selectinload(CommunityPost.post_tracks)
            .selectinload(CommunityPostTrack.track)
            .selectinload(Track.enrichment),
            selectinload(CommunityPost.post_tracks)
            .selectinload(CommunityPostTrack.track)
            .selectinload(Track.track_tags),
            selectinload(CommunityPost.post_tracks)
            .selectinload(CommunityPostTrack.track)
            .selectinload(Track.album_tracks)
            .selectinload(AlbumTrack.album),
        )
        .order_by(desc(CommunityPost.published_at), desc(CommunityPost.id))
        .offset(offset)
        .limit(per_page)
    )
    posts = rows.unique().scalars().all()
    items = await _serialize_posts(db, posts, user.id, communities_map=communities_map)

    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "has_more": (offset + len(items)) < total,
    }


@router.get("/{slug_or_id}")
async def get_community_detail(
    slug_or_id: str,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comm = await _resolve_community(db, slug_or_id)
    _check_community_access(comm, user.id)

    stats = await _get_community_stats(db, comm.id)
    is_following = bool(
        await db.scalar(
            select(CommunityFollow.id).where(
                CommunityFollow.user_id == user.id,
                CommunityFollow.community_id == comm.id,
            )
        )
    )
    data = _serialize_community(comm, stats, viewer_id=user.id, is_following=is_following)
    data["import_status"] = community_service.get_backfill_status(comm.id)
    return data


@router.patch("/{slug_or_id}")
async def update_community(
    slug_or_id: str,
    payload: CommunityUpdateRequest,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comm = await _resolve_community(db, slug_or_id)
    _check_community_admin(comm, user.id)

    if payload.title is not None:
        comm.title = payload.title.strip()
    if payload.description is not None:
        comm.description = payload.description.strip() or None
    if payload.kind is not None:
        comm.kind = payload.kind
    if payload.is_public is not None and payload.is_public != comm.is_public:
        comm.is_public = payload.is_public
        # Sync visibility of tracks originally uploaded exclusively by this community
        comm_track_ids_sq = (
            select(CommunityPostTrack.track_id)
            .join(CommunityPost, CommunityPost.id == CommunityPostTrack.post_id)
            .where(CommunityPost.community_id == comm.id)
        )
        await db.execute(
            update(Track)
            .where(
                Track.id.in_(comm_track_ids_sq),
                Track.forward_source_id == comm.tg_chat_id,
            )
            .values(is_public=payload.is_public)
        )
    if payload.external_links is not None:
        comm.external_links = _sanitize_external_links(payload.external_links)
    if payload.slug is not None:
        clean_slug = slugify_community(payload.slug)
        if clean_slug.isdigit():
            raise HTTPException(status_code=400, detail="URL не может состоять только из цифр")
        if clean_slug in _RESERVED_SLUGS:
            raise HTTPException(status_code=400, detail="Этот URL зарезервирован системой")
        conflict = await db.scalar(
            select(Community.id).where(
                Community.slug == clean_slug,
                Community.id != comm.id,
            )
        )
        if conflict:
            raise HTTPException(status_code=400, detail="Такой URL (slug) уже занят")
        comm.slug = clean_slug

    comm.updated_at = utcnow()
    await db.commit()
    await db.refresh(comm)

    stats = await _get_community_stats(db, comm.id)
    is_following = bool(
        await db.scalar(
            select(CommunityFollow.id).where(
                CommunityFollow.user_id == user.id,
                CommunityFollow.community_id == comm.id,
            )
        )
    )
    return _serialize_community(comm, stats, viewer_id=user.id, is_following=is_following)


@router.post("/{slug_or_id}/refresh-info")
async def refresh_community_info(
    slug_or_id: str,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comm = await _resolve_community(db, slug_or_id)
    _check_community_admin(comm, user.id)

    bot = get_bot()
    try:
        updated = await community_service.refresh_community_info(comm.id, bot)
    except (TelegramBadRequest, TelegramForbiddenError) as e:
        raise HTTPException(status_code=400, detail=f"Нет доступа к каналу в Telegram: {e}")
    if not updated:
        raise HTTPException(status_code=404, detail="Сообщество не найдено")

    stats = await _get_community_stats(db, comm.id)
    is_following = bool(
        await db.scalar(
            select(CommunityFollow.id).where(
                CommunityFollow.user_id == user.id,
                CommunityFollow.community_id == comm.id,
            )
        )
    )
    return _serialize_community(updated, stats, viewer_id=user.id, is_following=is_following)


@router.post("/{slug_or_id}/follow")
async def follow_community(
    slug_or_id: str,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comm = await _resolve_community(db, slug_or_id)
    _check_community_access(comm, user.id)

    existing = await db.scalar(
        select(CommunityFollow).where(
            CommunityFollow.user_id == user.id,
            CommunityFollow.community_id == comm.id,
        )
    )
    if not existing:
        try:
            db.add(CommunityFollow(user_id=user.id, community_id=comm.id))
            await db.commit()
        except IntegrityError:
            await db.rollback()

    followers_count = await db.scalar(
        select(func.count(CommunityFollow.id)).where(CommunityFollow.community_id == comm.id)
    ) or 0
    return {"status": "followed", "followers_count": followers_count}


@router.post("/{slug_or_id}/unfollow")
async def unfollow_community(
    slug_or_id: str,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comm = await _resolve_community(db, slug_or_id)
    existing = await db.scalar(
        select(CommunityFollow).where(
            CommunityFollow.user_id == user.id,
            CommunityFollow.community_id == comm.id,
        )
    )
    if existing:
        await db.delete(existing)
        await db.commit()

    followers_count = await db.scalar(
        select(func.count(CommunityFollow.id)).where(CommunityFollow.community_id == comm.id)
    ) or 0
    return {"status": "unfollowed", "followers_count": followers_count}


@router.get("/{slug_or_id}/posts")
async def get_community_posts(
    slug_or_id: str,
    hashtag: Optional[str] = Query(None),
    only_music: bool = Query(False),
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=100),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comm = await _resolve_community(db, slug_or_id)
    _check_community_access(comm, user.id)

    stmt = select(CommunityPost).where(CommunityPost.community_id == comm.id)

    if only_music:
        stmt = stmt.where(
            CommunityPost.id.in_(select(CommunityPostTrack.post_id))
        )

    if hashtag and hashtag.strip():
        clean_tag = hashtag.strip().lstrip("#").lower()
        stmt = stmt.where(_build_hashtag_filter(clean_tag))

    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    offset = (page - 1) * per_page

    rows = await db.execute(
        stmt
        .options(
            selectinload(CommunityPost.post_tracks)
            .selectinload(CommunityPostTrack.track)
            .selectinload(Track.enrichment),
            selectinload(CommunityPost.post_tracks)
            .selectinload(CommunityPostTrack.track)
            .selectinload(Track.track_tags),
            selectinload(CommunityPost.post_tracks)
            .selectinload(CommunityPostTrack.track)
            .selectinload(Track.album_tracks)
            .selectinload(AlbumTrack.album),
        )
        .order_by(desc(CommunityPost.is_pinned), desc(CommunityPost.published_at), desc(CommunityPost.id))
        .offset(offset)
        .limit(per_page)
    )
    posts = rows.unique().scalars().all()
    items = await _serialize_posts(db, posts, user.id)

    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "has_more": (offset + len(items)) < total,
    }


@router.post("/posts/{post_id}/like")
async def toggle_post_like(
    post_id: int,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    post = await db.get(CommunityPost, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")
    comm = await db.get(Community, post.community_id)
    if comm:
        _check_community_access(comm, user.id)

    existing = await db.scalar(
        select(CommunityPostLike).where(
            CommunityPostLike.post_id == post_id,
            CommunityPostLike.user_id == user.id,
        )
    )
    if existing:
        await db.delete(existing)
        await db.commit()
        liked = False
    else:
        try:
            db.add(CommunityPostLike(post_id=post_id, user_id=user.id))
            await db.commit()
        except IntegrityError:
            await db.rollback()
        liked = True

    likes_count = await db.scalar(
        select(func.count(CommunityPostLike.id)).where(CommunityPostLike.post_id == post_id)
    ) or 0
    return {"liked": liked, "likes_count": likes_count}


@router.delete("/posts/{post_id}")
async def delete_community_post(
    post_id: int,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    post = await db.get(CommunityPost, post_id)
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")
    comm = await db.get(Community, post.community_id)
    if not comm:
        raise HTTPException(status_code=404, detail="Сообщество не найдено")
    _check_community_admin(comm, user.id)

    if comm.pinned_post_id == post.id:
        comm.pinned_post_id = None
    await db.delete(post)
    await db.commit()
    return {"status": "deleted", "post_id": post_id}


@router.get("/{slug_or_id}/tracks")
async def get_community_tracks(
    slug_or_id: str,
    search: Optional[str] = Query(None),
    hashtag: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get all music tracks published in this community."""
    comm = await _resolve_community(db, slug_or_id)
    _check_community_access(comm, user.id)

    # Subquery: distinct tracks in this community with latest post published_at
    latest_post_sq = (
        select(
            CommunityPostTrack.track_id.label("track_id"),
            func.max(CommunityPost.published_at).label("posted_at"),
        )
        .join(CommunityPost, CommunityPost.id == CommunityPostTrack.post_id)
        .where(CommunityPost.community_id == comm.id)
    )
    if hashtag and hashtag.strip():
        clean_tag = hashtag.strip().lstrip("#").lower()
        latest_post_sq = latest_post_sq.where(_build_hashtag_filter(clean_tag))
    latest_post_sq = latest_post_sq.group_by(CommunityPostTrack.track_id).subquery()

    stmt = (
        select(Track)
        .join(latest_post_sq, latest_post_sq.c.track_id == Track.id)
        .where(streamable_track_filter())
    )
    if search and search.strip():
        stmt = stmt.where(build_track_search_filter(search.strip()))

    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    offset = (page - 1) * per_page

    rows = await db.execute(
        stmt
        .options(
            selectinload(Track.enrichment),
            selectinload(Track.track_tags),
            selectinload(Track.album_tracks).selectinload(AlbumTrack.album),
        )
        .order_by(desc(latest_post_sq.c.posted_at), desc(Track.id))
        .offset(offset)
        .limit(per_page)
    )
    tracks = rows.unique().scalars().all()

    track_ids = [t.id for t in tracks]
    lib_map: Dict[int, UserLibrary] = {}
    if track_ids:
        lib_rows = await db.execute(
            select(UserLibrary).where(
                UserLibrary.user_id == user.id,
                UserLibrary.track_id.in_(track_ids),
            )
        )
        for e in lib_rows.scalars().all():
            lib_map[e.track_id] = e

    items = [
        (lambda d: d.model_dump() if hasattr(d, "model_dump") else d.dict())(
            track_to_response(t, lib_map.get(t.id))
        )
        for t in tracks
    ]

    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "has_more": (offset + len(items)) < total,
    }


@router.get("/{slug_or_id}/track-ids")
async def get_community_track_ids(
    slug_or_id: str,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comm = await _resolve_community(db, slug_or_id)
    _check_community_access(comm, user.id)

    rows = await db.execute(
        select(CommunityPostTrack.track_id, func.max(CommunityPost.published_at).label("posted_at"))
        .join(CommunityPost, CommunityPost.id == CommunityPostTrack.post_id)
        .join(Track, Track.id == CommunityPostTrack.track_id)
        .where(
            CommunityPost.community_id == comm.id,
            streamable_track_filter(),
        )
        .group_by(CommunityPostTrack.track_id)
        .order_by(desc("posted_at"))
    )
    return {"ids": [r[0] for r in rows.all()]}


@router.get("/{slug_or_id}/albums")
async def get_community_albums(
    slug_or_id: str,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get releases/collections: multi-track posts + enriched albums present in community."""
    comm = await _resolve_community(db, slug_or_id)
    _check_community_access(comm, user.id)

    # 1. Multi-track posts (releases/compilations from wall)
    posts_rows = await db.execute(
        select(CommunityPost)
        .where(CommunityPost.community_id == comm.id)
        .options(
            selectinload(CommunityPost.post_tracks)
            .selectinload(CommunityPostTrack.track)
            .selectinload(Track.enrichment),
        )
        .order_by(desc(CommunityPost.published_at))
    )
    release_posts = []
    for post in posts_rows.unique().scalars().all():
        if len(post.post_tracks) >= 2:
            cover_url = f"/api/images/{post.photos[0]}" if post.photos else None
            if not cover_url:
                for pt in post.post_tracks:
                    if pt.track and pt.track.cover_url:
                        cover_url = pt.track.cover_url
                        break
            first_line = (post.text or "").strip().splitlines()[0][:100] if post.text else f"Релиз #{post.tg_message_id}"
            release_posts.append({
                "post_id": post.id,
                "title": first_line,
                "cover_url": cover_url,
                "track_count": len(post.post_tracks),
                "track_ids": [pt.track_id for pt in sorted(post.post_tracks, key=lambda x: x.position)],
                "published_at": post.published_at.isoformat() if post.published_at else None,
            })

    # 2. Enriched global albums containing >= 2 community tracks
    album_rows = await db.execute(
        select(Album, func.count(func.distinct(AlbumTrack.track_id)).label("comm_tracks"))
        .join(AlbumTrack, AlbumTrack.album_id == Album.id)
        .join(CommunityPostTrack, CommunityPostTrack.track_id == AlbumTrack.track_id)
        .join(CommunityPost, CommunityPost.id == CommunityPostTrack.post_id)
        .where(CommunityPost.community_id == comm.id)
        .group_by(Album.id)
        .having(func.count(func.distinct(AlbumTrack.track_id)) >= 2)
        .order_by(desc("comm_tracks"))
        .limit(30)
    )
    albums = [
        {
            "id": album.id,
            "name": album.name,
            "artist": album.artist,
            "cover_url": album.cover_url,
            "release_date": album.release_date,
            "track_count": cnt,
        }
        for album, cnt in album_rows.all()
    ]

    return {
        "releases": release_posts,
        "albums": albums,
    }


@router.post("/{slug_or_id}/import-export")
async def import_community_export(
    slug_or_id: str,
    files: List[UploadFile] = File(...),
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload Telegram Desktop export (messages*.html or result.json).
    Immediately populates wall posts and queues targeted file_id fetch ONLY for media IDs.
    """
    comm = await _resolve_community(db, slug_or_id)
    _check_community_admin(comm, user.id)

    if not files:
        raise HTTPException(status_code=400, detail="Файлы не выбраны")

    parsed_files = []
    for f in files[:20]:
        raw = await f.read()
        if len(raw) > 50 * 1024 * 1024:
            raise HTTPException(status_code=400, detail=f"Файл {f.filename} превышает 50 МБ")
        parsed_files.append((f.filename or "messages.html", raw))

    bot = None
    try:
        bot = get_bot()
    except Exception as e:
        logger.warning(f"Could not init bot for targeted media backfill: {e}")

    res = await community_service.import_export_files(
        community_id=comm.id,
        admin_user_id=user.id,
        files=parsed_files,
        bot=bot,
    )
    if not res.get("success"):
        raise HTTPException(status_code=400, detail=res.get("error", "Ошибка импорта"))
    return res


@router.get("/{slug_or_id}/import-status")
async def get_community_import_status(
    slug_or_id: str,
    user: TelegramUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    comm = await _resolve_community(db, slug_or_id)
    _check_community_access(comm, user.id)
    return community_service.get_backfill_status(comm.id)
