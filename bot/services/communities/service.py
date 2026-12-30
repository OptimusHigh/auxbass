"""
TG Player - Community Service

Manages music communities / public channels:
- Connect Telegram channels (admin-verified) as public communities
- Handle live channel_post / edited_channel_post with media_group_id aggregation
- Import historical posts from Telegram Desktop HTML/JSON exports
- Targeted background file_id backfill for media posts only (no blind channel scan)
"""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import Message
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from shared.config import get_settings
from shared.database import get_session
from shared.models import (
    Community,
    CommunityKind,
    CommunityPost,
    CommunityPostTrack,
    ForwardSourceType,
    LibrarySource,
    Track,
    User,
    utcnow,
)
from bot.services.tracks import track_service

from .export_parser import (
    ParsedCommunityPost,
    detect_link_platform,
    extract_hashtags,
    parse_community_export,
)

logger = logging.getLogger(__name__)

_CYRILLIC_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def _is_audio_document(mime_type: Optional[str], file_name: Optional[str]) -> bool:
    mime = (mime_type or "").lower()
    fn = (file_name or "").lower()
    return mime.startswith("audio/") or fn.endswith(
        (".mp3", ".flac", ".m4a", ".ogg", ".opus", ".wav", ".aac", ".alac")
    )


def slugify_community(text: str) -> str:
    raw = (text or "").strip().lower()
    translit = "".join(_CYRILLIC_MAP.get(ch, ch) for ch in raw)
    slug = re.sub(r"[^a-z0-9]+", "-", translit).strip("-")
    return slug[:80] or "community"


def _extract_message_entities(message: Message) -> Tuple[Optional[str], List[Dict[str, str]], List[str]]:
    """Extract text, links (from Telegram entities + raw URLs), and hashtags from a Message."""
    text = message.text or message.caption
    entities = message.entities or message.caption_entities or []
    links: List[Dict[str, str]] = []
    seen_urls: Set[str] = set()

    if text and entities:
        for ent in entities:
            etype = getattr(ent, "type", None)
            if etype == "text_link" and getattr(ent, "url", None):
                url = ent.url.strip()
                if url.startswith(("http://", "https://")) and url not in seen_urls:
                    seen_urls.add(url)
                    # Extract UTF-16 slice safely via encode/decode
                    try:
                        utf16 = text.encode("utf-16-le")
                        start = ent.offset * 2
                        end = (ent.offset + ent.length) * 2
                        label = utf16[start:end].decode("utf-16-le", errors="ignore").strip()
                    except Exception:
                        label = url
                    links.append({
                        "url": url,
                        "text": label or url,
                        "platform": detect_link_platform(url),
                    })
            elif etype == "url":
                try:
                    utf16 = text.encode("utf-16-le")
                    start = ent.offset * 2
                    end = (ent.offset + ent.length) * 2
                    url = utf16[start:end].decode("utf-16-le", errors="ignore").strip()
                except Exception:
                    url = ""
                if url.startswith(("http://", "https://")) and url not in seen_urls:
                    seen_urls.add(url)
                    links.append({
                        "url": url,
                        "text": url,
                        "platform": detect_link_platform(url),
                    })

    if text:
        for u in re.findall(r"https?://[^\s<>\"'()]+", text, re.IGNORECASE):
            if u not in seen_urls:
                seen_urls.add(u)
                links.append({
                    "url": u,
                    "text": u,
                    "platform": detect_link_platform(u),
                })

    hashtags = extract_hashtags(text)
    return text, links, hashtags


@dataclass
class BackfillJobStatus:
    community_id: int
    status: str = "idle"  # idle | running | completed | failed
    posts_imported: int = 0
    media_total: int = 0
    media_done: int = 0
    audio_linked: int = 0
    photos_linked: int = 0
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "community_id": self.community_id,
            "status": self.status,
            "posts_imported": self.posts_imported,
            "media_total": self.media_total,
            "media_done": self.media_done,
            "audio_linked": self.audio_linked,
            "photos_linked": self.photos_linked,
            "error": self.error,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


class CommunityService:
    """Core service for communities, live posts, and targeted export backfill."""

    def __init__(self):
        self._known_chat_ids: Optional[Set[int]] = None
        self._media_group_lock = asyncio.Lock()
        self._media_group_buffers: Dict[Tuple[int, str], Dict[str, Any]] = {}
        self._backfill_jobs: Dict[int, BackfillJobStatus] = {}
        self._backfill_tasks: Dict[int, asyncio.Task] = {}

    async def cancel_all_backfill_tasks(self):
        tasks = [t for t in self._backfill_tasks.values() if not t.done()]
        if not tasks:
            return
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def refresh_chat_cache(self) -> Set[int]:
        async with get_session() as session:
            rows = await session.execute(
                select(Community.tg_chat_id).where(Community.is_active == True)
            )
            self._known_chat_ids = {r[0] for r in rows.all()}
        return self._known_chat_ids

    async def is_community_chat(self, tg_chat_id: int) -> bool:
        if self._known_chat_ids is None:
            await self.refresh_chat_cache()
        return tg_chat_id in (self._known_chat_ids or set())

    def get_backfill_status(self, community_id: int) -> Dict[str, Any]:
        job = self._backfill_jobs.get(community_id)
        return job.to_dict() if job else BackfillJobStatus(community_id=community_id).to_dict()

    async def _generate_unique_slug(
        self, session, title: str, username: Optional[str], tg_chat_id: int
    ) -> str:
        reserved = {"feed", "posts", "all", "following", "mine"}
        base = slugify_community(username or title)
        if base in reserved:
            base = f"{base}-channel"
        candidate = base
        idx = 2
        while True:
            existing = await session.scalar(
                select(Community.id).where(
                    Community.slug == candidate,
                    Community.tg_chat_id != tg_chat_id,
                )
            )
            if not existing and candidate not in reserved:
                return candidate
            candidate = f"{base}-{idx}"
            idx += 1

    async def connect_channel(
        self,
        user_id: int,
        channel_id: int,
        bot: Bot,
        kind: CommunityKind = CommunityKind.PUBLIC,
    ) -> Tuple[Optional[Community], Optional[str]]:
        """
        Verify user & bot admin permissions in channel and register Community.
        Returns (Community, error_message).
        """
        try:
            chat = await bot.get_chat(channel_id)
        except Exception as e:
            return None, f"Не удалось получить данные канала: {e}"

        if chat.type != "channel":
            return None, "Подключать как паблик можно только Telegram-каналы."

        try:
            bot_member = await bot.get_chat_member(channel_id, bot.id)
            if bot_member.status not in ("administrator", "creator"):
                return None, "Бот должен быть администратором канала."
        except Exception as e:
            return None, f"У бота нет доступа к каналу: {e}"

        try:
            user_member = await bot.get_chat_member(channel_id, user_id)
            if user_member.status not in ("administrator", "creator"):
                return None, "Подключить канал может только его администратор."
        except Exception as e:
            return None, f"Не удалось проверить ваши права администратора: {e}"

        avatar_file_id = None
        if getattr(chat, "photo", None):
            avatar_file_id = getattr(chat.photo, "big_file_id", None) or getattr(chat.photo, "small_file_id", None)

        title = chat.title or "Музыкальный паблик"
        username = chat.username
        description = getattr(chat, "description", None)

        async with get_session() as session:
            user = await session.get(User, user_id)
            if not user:
                user = User(id=user_id)
                session.add(user)
                await session.flush()

            existing = await session.scalar(
                select(Community).where(Community.tg_chat_id == channel_id)
            )
            if existing:
                # Prevent co-admins from hijacking ownership unless they are the channel creator
                if existing.owner_id != user_id and user_member.status != "creator":
                    return None, "Этот канал уже подключён другим администратором. Сменить владельца может только создатель канала."
                existing.title = title
                existing.username = username
                if description and not existing.description:
                    existing.description = description
                if avatar_file_id:
                    existing.avatar_file_id = avatar_file_id
                existing.is_active = True
                if user_member.status == "creator":
                    existing.owner_id = user_id
                existing.updated_at = utcnow()
                community = existing
            else:
                slug = await self._generate_unique_slug(session, title, username, channel_id)
                community = Community(
                    tg_chat_id=channel_id,
                    slug=slug,
                    username=username,
                    title=title,
                    description=description,
                    kind=kind,
                    avatar_file_id=avatar_file_id,
                    owner_id=user_id,
                    is_public=True,
                    is_active=True,
                )
                session.add(community)

            await session.commit()
            await session.refresh(community)

        if self._known_chat_ids is None:
            self._known_chat_ids = set()
        self._known_chat_ids.add(channel_id)
        logger.info(f"Connected community '{community.title}' (chat={channel_id}, slug={community.slug}) by user {user_id}")
        return community, None

    async def refresh_community_info(self, community_id: int, bot: Bot) -> Optional[Community]:
        async with get_session() as session:
            community = await session.get(Community, community_id)
            if not community:
                return None
            chat = await bot.get_chat(community.tg_chat_id)
            community.title = chat.title or community.title
            community.username = chat.username
            if getattr(chat, "description", None):
                community.description = chat.description
            if getattr(chat, "photo", None):
                fid = getattr(chat.photo, "big_file_id", None) or getattr(chat.photo, "small_file_id", None)
                if fid:
                    community.avatar_file_id = fid
            community.updated_at = utcnow()
            await session.commit()
            await session.refresh(community)
            return community

    async def _save_audio_from_message(
        self,
        community: Community,
        message: Message,
    ) -> Optional[int]:
        """Extract Audio or audio-Document from a Telegram message and save to global Track table."""
        audio_obj = message.audio
        if not audio_obj and message.document and _is_audio_document(
            message.document.mime_type, message.document.file_name
        ):
            audio_obj = message.document

        if not audio_obj:
            return None

        thumb = getattr(audio_obj, "thumbnail", None)
        thumb_cover_url = (
            f"/api/images/{thumb.file_id}"
            if (thumb and getattr(thumb, "file_id", None))
            else None
        )

        res = await track_service.save_track(
            user_id=community.owner_id,
            file_id=audio_obj.file_id,
            file_unique_id=audio_obj.file_unique_id,
            title=getattr(audio_obj, "title", None),
            artist=getattr(audio_obj, "performer", None),
            duration=getattr(audio_obj, "duration", None),
            file_size=getattr(audio_obj, "file_size", None),
            mime_type=getattr(audio_obj, "mime_type", None),
            file_name=getattr(audio_obj, "file_name", None),
            library_source=LibrarySource.UPLOADED,
            forward_source_type=ForwardSourceType.CHANNEL,
            forward_source_id=community.tg_chat_id,
            forward_source_name=community.title,
            forward_source_username=community.username,
            enrich=True,
            add_to_library=False,
            cover_url=thumb_cover_url,
        )
        if res.is_new and not community.is_public:
            async with get_session() as s:
                tr = await s.get(Track, res.track_id)
                if tr:
                    tr.is_public = False
                    await s.commit()
        return res.track_id

    async def handle_live_channel_post(self, message: Message):
        """Process incoming channel_post for a registered Community."""
        if not message.chat or message.chat.type != "channel":
            return
        if message.pinned_message:
            return

        if not await self.is_community_chat(message.chat.id):
            return

        if message.media_group_id:
            key = (message.chat.id, str(message.media_group_id))
            async with self._media_group_lock:
                buf = self._media_group_buffers.get(key)
                if not buf:
                    buf = {
                        "messages": [],
                        "task": None,
                    }
                    self._media_group_buffers[key] = buf
                buf["messages"].append(message)
                if buf["task"] and not buf["task"].done():
                    buf["task"].cancel()
                buf["task"] = asyncio.create_task(self._flush_media_group(key))
            return

        await self._persist_live_messages(message.chat.id, [message])

    async def _flush_media_group(self, key: Tuple[int, str]):
        try:
            await asyncio.sleep(1.5)
        except asyncio.CancelledError:
            return

        async with self._media_group_lock:
            buf = self._media_group_buffers.pop(key, None)
        if not buf or not buf["messages"]:
            return
        msgs = sorted(buf["messages"], key=lambda m: m.message_id)
        await self._persist_live_messages(key[0], msgs)

    async def _persist_live_messages(self, tg_chat_id: int, messages: List[Message]):
        async with get_session() as session:
            community = await session.scalar(
                select(Community).where(
                    Community.tg_chat_id == tg_chat_id,
                    Community.is_active == True,
                )
            )
            if not community:
                return

            # Gather text/links/hashtags/photos/audio from the message(s)
            combined_texts: List[str] = []
            combined_links: List[Dict[str, str]] = []
            combined_hashtags: List[str] = []
            seen_links: Set[str] = set()
            seen_tags: Set[str] = set()
            photos: List[str] = []
            audio_pairs: List[Tuple[int, int]] = []  # (tg_message_id, track_id)

            anchor_msg = messages[0]
            media_group_id = str(anchor_msg.media_group_id) if anchor_msg.media_group_id else None
            reply_to_id = anchor_msg.reply_to_message.message_id if anchor_msg.reply_to_message else None

            for msg in messages:
                txt, links, tags = _extract_message_entities(msg)
                if txt:
                    combined_texts.append(txt)
                for l in links:
                    if l["url"] not in seen_links:
                        seen_links.add(l["url"])
                        combined_links.append(l)
                for t in tags:
                    if t not in seen_tags:
                        seen_tags.add(t)
                        combined_hashtags.append(t)

                if msg.photo:
                    photos.append(msg.photo[-1].file_id)

                track_id = await self._save_audio_from_message(community, msg)
                if track_id:
                    audio_pairs.append((msg.message_id, track_id))

            full_text = "\n\n".join(combined_texts).strip() or None
            if not full_text and not combined_links and not photos and not audio_pairs:
                return

            pub_dt = (
                anchor_msg.date.astimezone(timezone.utc).replace(tzinfo=None)
                if anchor_msg.date
                else utcnow()
            )

            # Check if pure audio attachment should attach to recent preceding post (<= 45s or reply)
            target_post: Optional[CommunityPost] = None
            if audio_pairs and not full_text and not photos and not combined_links:
                if reply_to_id:
                    target_post = await session.scalar(
                        select(CommunityPost).where(
                            CommunityPost.community_id == community.id,
                            CommunityPost.tg_message_id == reply_to_id,
                        )
                    )
                if not target_post:
                    recent = await session.scalar(
                        select(CommunityPost)
                        .where(CommunityPost.community_id == community.id)
                        .order_by(CommunityPost.published_at.desc())
                        .limit(1)
                    )
                    if recent and abs((pub_dt - recent.published_at).total_seconds()) <= 45:
                        target_post = recent

            if target_post:
                existing_count = len(
                    (
                        await session.execute(
                            select(CommunityPostTrack.id).where(
                                CommunityPostTrack.post_id == target_post.id
                            )
                        )
                    ).all()
                )
                for idx, (msg_id, tid) in enumerate(audio_pairs):
                    exists = await session.scalar(
                        select(CommunityPostTrack.id).where(
                            CommunityPostTrack.post_id == target_post.id,
                            CommunityPostTrack.track_id == tid,
                        )
                    )
                    if not exists:
                        session.add(
                            CommunityPostTrack(
                                post_id=target_post.id,
                                track_id=tid,
                                tg_message_id=msg_id,
                                position=existing_count + idx,
                            )
                        )
                await session.commit()
                return

            tg_post_url = (
                f"https://t.me/{community.username}/{anchor_msg.message_id}"
                if community.username
                else None
            )

            existing_post = await session.scalar(
                select(CommunityPost).where(
                    CommunityPost.community_id == community.id,
                    CommunityPost.tg_message_id == anchor_msg.message_id,
                )
            )
            if existing_post:
                existing_post.text = full_text or existing_post.text
                existing_post.links = combined_links or existing_post.links
                existing_post.hashtags = combined_hashtags or existing_post.hashtags
                if photos:
                    existing_post.photos = photos
                post = existing_post
            else:
                post = CommunityPost(
                    community_id=community.id,
                    tg_message_id=anchor_msg.message_id,
                    tg_media_group_id=media_group_id,
                    reply_to_msg_id=reply_to_id,
                    text=full_text,
                    hashtags=combined_hashtags or None,
                    links=combined_links or None,
                    photos=photos or None,
                    tg_post_url=tg_post_url,
                    published_at=pub_dt,
                )
                session.add(post)
                await session.flush()

            for idx, (msg_id, tid) in enumerate(audio_pairs):
                exists = await session.scalar(
                    select(CommunityPostTrack.id).where(
                        CommunityPostTrack.post_id == post.id,
                        CommunityPostTrack.track_id == tid,
                    )
                )
                if not exists:
                    session.add(
                        CommunityPostTrack(
                            post_id=post.id,
                            track_id=tid,
                            tg_message_id=msg_id,
                            position=idx,
                        )
                    )

            await session.commit()
            logger.info(
                f"Saved live post msg={anchor_msg.message_id} for community '{community.slug}' "
                f"(tracks={len(audio_pairs)}, photos={len(photos)})"
            )

    async def handle_edited_channel_post(self, message: Message):
        if not message.chat or message.chat.type != "channel":
            return
        if not await self.is_community_chat(message.chat.id):
            return

        txt, links, hashtags = _extract_message_entities(message)
        async with get_session() as session:
            community = await session.scalar(
                select(Community).where(Community.tg_chat_id == message.chat.id)
            )
            if not community:
                return
            post = await session.scalar(
                select(CommunityPost).where(
                    CommunityPost.community_id == community.id,
                    CommunityPost.tg_message_id == message.message_id,
                )
            )
            if not post:
                return
            post.text = txt
            post.links = links or None
            post.hashtags = hashtags or None
            post.updated_at = utcnow()
            await session.commit()

    async def handle_pin_event(self, tg_chat_id: int, pinned_message_id: int) -> bool:
        if not await self.is_community_chat(tg_chat_id):
            return False

        async with get_session() as session:
            community = await session.scalar(
                select(Community).where(Community.tg_chat_id == tg_chat_id)
            )
            if not community:
                return False

            post = await session.scalar(
                select(CommunityPost).where(
                    CommunityPost.community_id == community.id,
                    CommunityPost.tg_message_id == pinned_message_id,
                )
            )
            if not post:
                return False

            await session.execute(
                update(CommunityPost)
                .where(CommunityPost.community_id == community.id)
                .values(is_pinned=False)
            )
            post.is_pinned = True
            community.pinned_post_id = post.id
            await session.commit()
            return True

    async def import_export_files(
        self,
        community_id: int,
        admin_user_id: int,
        files: List[Tuple[str, bytes]],
        bot: Optional[Bot] = None,
    ) -> Dict[str, Any]:
        """
        Parse Telegram Desktop export (messages*.html / result.json),
        immediately populate wall posts with 0 Telegram API calls,
        and start targeted background file_id backfill ONLY for media message IDs.
        """
        parsed_title, parsed_posts = parse_community_export(files)
        if not parsed_posts:
            return {
                "success": False,
                "error": "В файле не найдено сообщений. Убедитесь, что это экспорт канала Telegram (messages.html или result.json).",
            }

        posts_created = 0
        posts_updated = 0
        media_msg_count = 0

        async with get_session() as session:
            community = await session.get(Community, community_id)
            if not community:
                return {"success": False, "error": "Сообщество не найдено"}

            if parsed_title and not community.title:
                community.title = parsed_title

            existing_result = await session.execute(
                select(CommunityPost)
                .where(CommunityPost.community_id == community_id)
                .options(selectinload(CommunityPost.post_tracks))
            )
            existing_by_msg: Dict[int, CommunityPost] = {
                p.tg_message_id: p for p in existing_result.scalars().all()
            }

            for p in parsed_posts:
                pending_ids = list(dict.fromkeys(p.audio_msg_ids + p.photo_msg_ids))
                tg_post_url = (
                    f"https://t.me/{community.username}/{p.tg_message_id}"
                    if community.username
                    else None
                )
                existing = existing_by_msg.get(p.tg_message_id)
                if existing:
                    if p.text and not existing.text:
                        existing.text = p.text
                    if p.links and not existing.links:
                        existing.links = p.links
                    if p.hashtags and not existing.hashtags:
                        existing.hashtags = p.hashtags
                    if p.media_hints and not existing.media_hints:
                        existing.media_hints = p.media_hints
                    if tg_post_url and not existing.tg_post_url:
                        existing.tg_post_url = tg_post_url

                    # Only mark pending for media types that are not yet fetched
                    pending_needed: List[int] = []
                    if p.audio_msg_ids and not existing.post_tracks:
                        existing.has_pending_audio = True
                        pending_needed.extend(p.audio_msg_ids)
                    if p.photo_msg_ids and not existing.photos:
                        existing.has_pending_photo = True
                        pending_needed.extend(p.photo_msg_ids)
                    pending_needed = list(dict.fromkeys(pending_needed))
                    if pending_needed:
                        existing.pending_media_msg_ids = pending_needed
                        media_msg_count += len(pending_needed)
                    posts_updated += 1
                else:
                    need_audio = bool(p.audio_msg_ids)
                    need_photo = bool(p.photo_msg_ids)
                    if need_audio or need_photo:
                        media_msg_count += len(pending_ids)
                    post = CommunityPost(
                        community_id=community_id,
                        tg_message_id=p.tg_message_id,
                        reply_to_msg_id=p.reply_to_msg_id,
                        text=p.text,
                        hashtags=p.hashtags or None,
                        links=p.links or None,
                        has_pending_audio=need_audio,
                        has_pending_photo=need_photo,
                        pending_media_msg_ids=pending_ids or None,
                        media_hints=p.media_hints or None,
                        tg_post_url=tg_post_url,
                        published_at=p.published_at,
                    )
                    session.add(post)
                    posts_created += 1

            await session.commit()

        total_imported = posts_created + posts_updated
        job = BackfillJobStatus(
            community_id=community_id,
            status="running" if (media_msg_count > 0 and bot is not None) else "completed",
            posts_imported=total_imported,
            media_total=media_msg_count,
            started_at=utcnow(),
        )
        if job.status == "completed":
            job.finished_at = utcnow()
        self._backfill_jobs[community_id] = job

        if media_msg_count > 0 and bot is not None:
            old_task = self._backfill_tasks.get(community_id)
            if old_task and not old_task.done():
                old_task.cancel()
            self._backfill_tasks[community_id] = asyncio.create_task(
                self._run_targeted_backfill(community_id, admin_user_id, bot)
            )

        return {
            "success": True,
            "posts_created": posts_created,
            "posts_updated": posts_updated,
            "media_queued": media_msg_count,
            "job": job.to_dict(),
        }

    async def _run_targeted_backfill(
        self,
        community_id: int,
        admin_user_id: int,
        bot: Bot,
    ):
        """
        Targeted file_id backfill: forwards ONLY message IDs marked as audio/photo
        in the parsed export to scanner_buffer_chat_id (or admin DM fallback) and deletes them.
        Prioritizes posts with audio first, newest to oldest.
        Uses short-lived DB sessions per item so _save_audio_from_message never collides on SQLite write locks.
        """
        settings = get_settings()
        job = self._backfill_jobs.get(community_id) or BackfillJobStatus(community_id=community_id)
        job.status = "running"
        self._backfill_jobs[community_id] = job

        try:
            # 1. Read community & pending message targets in a short read-only session
            async with get_session() as session:
                community = await session.get(Community, community_id)
                if not community:
                    job.status = "failed"
                    job.error = "Сообщество не найдено"
                    job.finished_at = utcnow()
                    return

                # Snapshot detached community attributes for _save_audio_from_message
                comm_snapshot = Community(
                    id=community.id,
                    tg_chat_id=community.tg_chat_id,
                    slug=community.slug,
                    username=community.username,
                    title=community.title,
                    owner_id=community.owner_id,
                    is_public=community.is_public,
                )

                result = await session.execute(
                    select(CommunityPost)
                    .where(
                        CommunityPost.community_id == community_id,
                        (CommunityPost.has_pending_audio == True) | (CommunityPost.has_pending_photo == True),
                    )
                    .options(selectinload(CommunityPost.post_tracks))
                    .order_by(CommunityPost.has_pending_audio.desc(), CommunityPost.published_at.desc())
                )
                pending_posts = result.scalars().all()

                all_targets: List[Tuple[int, int]] = []  # (post_id, tg_msg_id)
                pending_post_ids: List[int] = []
                for post in pending_posts:
                    pending_post_ids.append(post.id)
                    msg_ids = post.pending_media_msg_ids or [post.tg_message_id]
                    already_track_msgs = {pt.tg_message_id for pt in post.post_tracks if pt.tg_message_id}
                    for mid in msg_ids:
                        if int(mid) not in already_track_msgs:
                            all_targets.append((post.id, int(mid)))

            buffer_chat_id = settings.scanner_buffer_chat_id or admin_user_id
            if settings.scanner_buffer_chat_id:
                try:
                    await bot.get_chat(buffer_chat_id)
                except Exception:
                    buffer_chat_id = admin_user_id

            job.media_total = len(all_targets)
            if not all_targets:
                if pending_post_ids:
                    async with get_session() as s:
                        await s.execute(
                            update(CommunityPost)
                            .where(CommunityPost.id.in_(pending_post_ids))
                            .values(has_pending_audio=False, has_pending_photo=False)
                        )
                        await s.commit()
                job.status = "completed"
                job.finished_at = utcnow()
                return

            pending_delete_ids: List[int] = []
            delay = 0.35

            for post_id, msg_id in all_targets:
                forwarded = None
                for attempt in range(3):
                    try:
                        forwarded = await bot.forward_message(
                            chat_id=buffer_chat_id,
                            from_chat_id=comm_snapshot.tg_chat_id,
                            message_id=msg_id,
                            disable_notification=True,
                        )
                        break
                    except TelegramRetryAfter as e:
                        if e.retry_after > 120:
                            job.status = "failed"
                            job.error = f"Telegram rate limit ({e.retry_after}s). Попробуйте позже."
                            job.finished_at = utcnow()
                            return
                        await asyncio.sleep(e.retry_after + 1)
                        delay = min(delay * 1.5, 1.5)
                    except TelegramForbiddenError:
                        job.status = "failed"
                        job.error = "Бот потерял доступ к каналу"
                        job.finished_at = utcnow()
                        return
                    except TelegramBadRequest as e:
                        err_l = str(e).lower()
                        if "chat not found" in err_l and buffer_chat_id != admin_user_id:
                            buffer_chat_id = admin_user_id
                            continue
                        logger.debug(f"Targeted backfill skip msg={msg_id}: {e}")
                        break
                    except Exception as e:
                        logger.warning(f"Targeted backfill attempt {attempt+1} error msg={msg_id}: {e}")
                        await asyncio.sleep(1.5)

                if forwarded:
                    pending_delete_ids.append(forwarded.message_id)

                    # Save audio in its own clean session BEFORE opening the post-link session
                    track_id = await self._save_audio_from_message(comm_snapshot, forwarded)
                    photo_fid = forwarded.photo[-1].file_id if forwarded.photo else None

                    if track_id or photo_fid:
                        async with get_session() as write_session:
                            post_obj = await write_session.scalar(
                                select(CommunityPost)
                                .where(CommunityPost.id == post_id)
                                .options(selectinload(CommunityPost.post_tracks))
                            )
                            if post_obj:
                                if track_id:
                                    exists = any(pt.track_id == track_id for pt in post_obj.post_tracks)
                                    if not exists:
                                        pos = len(post_obj.post_tracks)
                                        write_session.add(
                                            CommunityPostTrack(
                                                post_id=post_obj.id,
                                                track_id=track_id,
                                                tg_message_id=msg_id,
                                                position=pos,
                                            )
                                        )
                                    job.audio_linked += 1

                                if photo_fid:
                                    cur_photos = list(post_obj.photos or [])
                                    if photo_fid not in cur_photos:
                                        cur_photos.append(photo_fid)
                                        post_obj.photos = cur_photos
                                    job.photos_linked += 1

                                await write_session.commit()

                    if len(pending_delete_ids) >= 10:
                        try:
                            await bot.delete_messages(
                                chat_id=buffer_chat_id,
                                message_ids=pending_delete_ids,
                            )
                        except Exception:
                            pass
                        pending_delete_ids.clear()

                job.media_done += 1
                await asyncio.sleep(delay)

            # Clear pending flags on processed posts
            if pending_post_ids:
                async with get_session() as fin_session:
                    await fin_session.execute(
                        update(CommunityPost)
                        .where(CommunityPost.id.in_(pending_post_ids))
                        .values(has_pending_audio=False, has_pending_photo=False)
                    )
                    await fin_session.commit()

            if pending_delete_ids:
                try:
                    await bot.delete_messages(
                        chat_id=buffer_chat_id,
                        message_ids=pending_delete_ids,
                    )
                except Exception:
                    pass

            job.status = "completed"
            job.finished_at = utcnow()
            logger.info(
                f"Targeted backfill completed for community {community_id}: "
                f"media={job.media_done}/{job.media_total}, audio={job.audio_linked}, photos={job.photos_linked}"
            )
        except asyncio.CancelledError:
            job.status = "failed"
            job.error = "Импорт отменён"
            job.finished_at = utcnow()
        except Exception as e:
            logger.exception(f"Targeted backfill failed for community {community_id}: {e}")
            job.status = "failed"
            job.error = str(e)
            job.finished_at = utcnow()


community_service = CommunityService()
