"""
TG Player - Community Export Parser (HTML & JSON)

Parses Telegram Desktop channel exports (messages*.html or result.json)
into structured wall posts without requiring any Telegram API calls.
"""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse


@dataclass
class ParsedMediaHint:
    msg_id: int
    kind: str  # 'audio' | 'photo' | 'video' | 'voice'
    title: Optional[str] = None
    duration_text: Optional[str] = None


@dataclass
class ParsedCommunityPost:
    tg_message_id: int
    published_at: datetime
    text: Optional[str] = None
    hashtags: List[str] = field(default_factory=list)
    links: List[Dict[str, str]] = field(default_factory=list)
    reply_to_msg_id: Optional[int] = None
    is_joined: bool = False
    has_audio: bool = False
    has_photo: bool = False
    has_video: bool = False
    has_voice: bool = False
    audio_msg_ids: List[int] = field(default_factory=list)
    photo_msg_ids: List[int] = field(default_factory=list)
    media_hints: List[Dict[str, Any]] = field(default_factory=list)


_URL_RE = re.compile(r"https?://[^\s<>\"'()]+", re.IGNORECASE)
_HASHTAG_RE = re.compile(r"(?:^|\s)#([a-zA-Zа-яА-ЯёЁ0-9_]{2,50})")
_TG_DATE_RE = re.compile(
    r"(\d{2})\.(\d{2})\.(\d{4})\s+(\d{2}):(\d{2}):(\d{2})(?:\s+UTC([+-]\d{2}):(\d{2}))?"
)
_MSG_ID_RE = re.compile(r"^message(\d+)$")
_REPLY_ID_RE = re.compile(r"go_to_message(\d+)|GoToMessage\((\d+)\)")

_AUDIO_EXTS = (".mp3", ".flac", ".m4a", ".ogg", ".opus", ".wav", ".aac", ".alac")


def detect_link_platform(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return "other"
    if "soundcloud.com" in host or "on.soundcloud.com" in host:
        return "soundcloud"
    if "spotify.com" in host:
        return "spotify"
    if "youtube.com" in host or "youtu.be" in host or "music.youtube.com" in host:
        return "youtube"
    if "music.yandex" in host:
        return "yandex"
    if host in ("t.me", "telegram.me", "telegram.dog"):
        return "telegram"
    if "bandcamp.com" in host:
        return "bandcamp"
    return "other"


def extract_hashtags(text: Optional[str]) -> List[str]:
    if not text:
        return []
    seen = set()
    result = []
    for match in _HASHTAG_RE.finditer(text):
        tag = match.group(1).lower()
        if tag not in seen:
            seen.add(tag)
            result.append(tag)
    return result


def parse_tg_date(title_attr: str) -> datetime:
    """Parse '13.11.2025 08:21:36 UTC+03:00' -> naive UTC datetime."""
    m = _TG_DATE_RE.search(title_attr or "")
    if not m:
        return datetime.now(timezone.utc).replace(tzinfo=None)
    day, month, year, hour, minute, second = map(int, m.groups()[:6])
    dt = datetime(year, month, day, hour, minute, second)
    if m.group(7) is not None and m.group(8) is not None:
        tz_hours = int(m.group(7))
        tz_mins = int(m.group(8))
        sign = -1 if tz_hours < 0 else 1
        offset = timedelta(hours=tz_hours, minutes=sign * tz_mins)
        dt = dt - offset
    return dt


def _dedupe_links(links: List[Dict[str, str]]) -> List[Dict[str, str]]:
    seen = set()
    out = []
    for item in links:
        url = (item.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        out.append({
            "url": url,
            "text": (item.get("text") or url).strip()[:160],
            "platform": item.get("platform") or detect_link_platform(url),
        })
    return out


class _TelegramHtmlExportParser(HTMLParser):
    """Streaming HTML parser for Telegram Desktop messages.html."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.channel_title: Optional[str] = None
        self.messages: List[ParsedCommunityPost] = []

        self._in_page_header_bold = False
        self._header_title_parts: List[str] = []
        self._header_stack: List[str] = []

        # Current message tracking
        self._msg: Optional[Dict[str, Any]] = None
        self._msg_div_depth = 0

        # Sub-element states inside a message
        self._in_text = False
        self._text_div_depth = 0
        self._text_parts: List[str] = []
        self._current_link_href: Optional[str] = None
        self._current_link_text: List[str] = []

        self._in_reply = False
        self._in_audio_block = False
        self._audio_block_is_generic_file = False
        self._audio_root_tag = "a"
        self._audio_depth = 0
        self._in_audio_title = False
        self._in_audio_status = False
        self._audio_title_parts: List[str] = []
        self._audio_status_parts: List[str] = []

    def _classes(self, attrs: List[Tuple[str, Optional[str]]]) -> Tuple[Dict[str, str], set[str]]:
        attr_map = {k: (v or "") for k, v in attrs}
        cls_set = set(attr_map.get("class", "").split())
        return attr_map, cls_set

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]):
        attr_map, cls_set = self._classes(attrs)

        # Page header channel title
        if self.channel_title is None and tag == "div":
            if "page_header" in cls_set:
                self._header_stack = ["page_header"]
            elif self._header_stack:
                self._header_stack.append("div")
                if "text" in cls_set and "bold" in cls_set:
                    self._in_page_header_bold = True
                    return

        # Start of a message div
        if self._msg is None:
            if tag == "div" and "message" in cls_set and "default" in cls_set:
                msg_id_raw = attr_map.get("id", "")
                m = _MSG_ID_RE.match(msg_id_raw)
                if m:
                    self._msg = {
                        "tg_message_id": int(m.group(1)),
                        "is_joined": "joined" in cls_set,
                        "published_at": None,
                        "text": None,
                        "links": [],
                        "reply_to_msg_id": None,
                        "has_audio": False,
                        "has_photo": False,
                        "has_video": False,
                        "has_voice": False,
                        "audio_title": None,
                        "audio_duration": None,
                    }
                    self._msg_div_depth = 1
            return

        # Inside a message
        if tag == "div":
            self._msg_div_depth += 1

        if tag == "div" and "date" in cls_set and attr_map.get("title"):
            self._msg["published_at"] = parse_tg_date(attr_map["title"])

        if tag == "div" and "reply_to" in cls_set:
            self._in_reply = True

        if self._in_reply and tag == "a":
            href = attr_map.get("href", "") + " " + attr_map.get("onclick", "")
            rm = _REPLY_ID_RE.search(href)
            if rm:
                self._msg["reply_to_msg_id"] = int(rm.group(1) or rm.group(2))

        started_audio_here = False
        if tag in ("a", "div"):
            href = attr_map.get("href", "") if tag == "a" else ""
            if "photo_wrap" in cls_set or "media_photo" in cls_set:
                self._msg["has_photo"] = True
            elif "video_file_wrap" in cls_set or "media_video" in cls_set:
                self._msg["has_video"] = True
            elif "media_voice_message" in cls_set:
                self._msg["has_voice"] = True
            elif "media_audio_file" in cls_set or (
                tag == "a" and "block_link" in cls_set and href.lower().endswith(_AUDIO_EXTS)
            ):
                self._msg["has_audio"] = True
                self._in_audio_block = True
                self._audio_block_is_generic_file = False
                self._audio_root_tag = tag
                self._audio_depth = 1
                self._audio_title_parts = []
                self._audio_status_parts = []
                started_audio_here = True
                # Fallback title from filename
                if "/" in href:
                    self._msg["audio_title"] = href.rsplit("/", 1)[-1]
            elif "media_file" in cls_set and not self._in_audio_block:
                # Document block: check if its title ends with an audio extension (.wav, .mp3, .flac, etc.)
                self._in_audio_block = True
                self._audio_block_is_generic_file = True
                self._audio_root_tag = tag
                self._audio_depth = 1
                self._audio_title_parts = []
                self._audio_status_parts = []
                started_audio_here = True

        if self._in_audio_block and not started_audio_here:
            if tag == "div":
                self._audio_depth += 1
                if "title" in cls_set:
                    self._in_audio_title = True
                elif "status" in cls_set:
                    self._in_audio_status = True

        if tag == "div" and "text" in cls_set and not self._in_text:
            self._in_text = True
            self._text_div_depth = 1
            self._text_parts = []
            return

        if self._in_text:
            if tag == "div":
                self._text_div_depth += 1
            elif tag == "br":
                self._text_parts.append("\n")
            elif tag == "a":
                href = (attr_map.get("href") or "").strip()
                if href.startswith(("http://", "https://")):
                    self._current_link_href = href
                    self._current_link_text = []

    def handle_endtag(self, tag: str):
        if self._header_stack and tag == "div":
            if self._in_page_header_bold:
                self._in_page_header_bold = False
                full_title = "".join(self._header_title_parts).strip()
                if full_title and self.channel_title is None:
                    self.channel_title = full_title
            self._header_stack.pop()

        if self._msg is None:
            return

        if self._in_text:
            if tag == "a" and self._current_link_href:
                link_label = "".join(self._current_link_text).strip()
                self._msg["links"].append({
                    "url": self._current_link_href,
                    "text": link_label or self._current_link_href,
                    "platform": detect_link_platform(self._current_link_href),
                })
                self._current_link_href = None
                self._current_link_text = []
            elif tag == "div":
                self._text_div_depth -= 1
                if self._text_div_depth <= 0:
                    self._in_text = False
                    raw_text = "".join(self._text_parts).strip()
                    if raw_text:
                        self._msg["text"] = raw_text

        if self._in_audio_block:
            if tag == "div":
                if self._in_audio_title:
                    self._in_audio_title = False
                    t = "".join(self._audio_title_parts).strip()
                    if t:
                        if self._audio_block_is_generic_file:
                            if t.lower().endswith(_AUDIO_EXTS):
                                self._msg["has_audio"] = True
                                self._msg["audio_title"] = t
                        else:
                            self._msg["audio_title"] = t
                elif self._in_audio_status:
                    self._in_audio_status = False
                    s = "".join(self._audio_status_parts).strip()
                    if s and (not self._audio_block_is_generic_file or self._msg["has_audio"]):
                        self._msg["audio_duration"] = s
                self._audio_depth -= 1
                if self._audio_depth <= 0:
                    self._in_audio_block = False
                    self._audio_block_is_generic_file = False
            elif tag == "a" and self._audio_root_tag == "a":
                self._in_audio_block = False
                self._audio_block_is_generic_file = False

        if tag == "div":
            if self._in_reply:
                self._in_reply = False
            self._msg_div_depth -= 1
            if self._msg_div_depth <= 0:
                self._finalize_message()

    def handle_data(self, data: str):
        if self._in_page_header_bold:
            self._header_title_parts.append(data)
            return

        if self._msg is None:
            return

        if self._in_text:
            self._text_parts.append(data)
            if self._current_link_href is not None:
                self._current_link_text.append(data)
        elif self._in_audio_title:
            self._audio_title_parts.append(data)
        elif self._in_audio_status:
            self._audio_status_parts.append(data)

    def _finalize_message(self):
        m = self._msg
        self._msg = None
        if not m:
            return
        text = m["text"]
        # Extract any bare URLs from text that weren't inside <a>
        links = list(m["links"])
        if text:
            for url_match in _URL_RE.findall(text):
                links.append({
                    "url": url_match,
                    "text": url_match,
                    "platform": detect_link_platform(url_match),
                })
        links = _dedupe_links(links)
        hashtags = extract_hashtags(text)

        msg_id = m["tg_message_id"]
        hints: List[Dict[str, Any]] = []
        audio_ids: List[int] = []
        photo_ids: List[int] = []

        if m["has_audio"]:
            audio_ids.append(msg_id)
            hints.append({
                "msg_id": msg_id,
                "kind": "audio",
                "title": m["audio_title"],
                "duration_text": m["audio_duration"],
            })
        if m["has_photo"]:
            photo_ids.append(msg_id)
            hints.append({"msg_id": msg_id, "kind": "photo"})
        if m["has_video"]:
            hints.append({"msg_id": msg_id, "kind": "video"})
        if m["has_voice"]:
            hints.append({"msg_id": msg_id, "kind": "voice"})

        # Skip totally empty messages (e.g. unsupported sticker-only or empty)
        if not text and not links and not hints:
            return

        self.messages.append(
            ParsedCommunityPost(
                tg_message_id=msg_id,
                published_at=m["published_at"] or datetime.now(timezone.utc).replace(tzinfo=None),
                text=text,
                hashtags=hashtags,
                links=links,
                reply_to_msg_id=m["reply_to_msg_id"],
                is_joined=m["is_joined"],
                has_audio=m["has_audio"],
                has_photo=m["has_photo"],
                has_video=m["has_video"],
                has_voice=m["has_voice"],
                audio_msg_ids=audio_ids,
                photo_msg_ids=photo_ids,
                media_hints=hints,
            )
        )


def _extract_json_text(raw_text: Any) -> Tuple[Optional[str], List[Dict[str, str]]]:
    """Telegram Desktop result.json stores text as str or list of str/entity dicts."""
    if not raw_text:
        return None, []
    if isinstance(raw_text, str):
        links = [
            {"url": u, "text": u, "platform": detect_link_platform(u)}
            for u in _URL_RE.findall(raw_text)
        ]
        return raw_text.strip() or None, _dedupe_links(links)
    if isinstance(raw_text, list):
        parts: List[str] = []
        links: List[Dict[str, str]] = []
        for chunk in raw_text:
            if isinstance(chunk, str):
                parts.append(chunk)
            elif isinstance(chunk, dict):
                t = chunk.get("text", "")
                parts.append(t)
                ctype = chunk.get("type")
                if ctype == "link" and t.startswith(("http://", "https://")):
                    links.append({"url": t, "text": t, "platform": detect_link_platform(t)})
                elif ctype == "text_link" and chunk.get("href"):
                    href = chunk["href"]
                    if href.startswith(("http://", "https://")):
                        links.append({"url": href, "text": t or href, "platform": detect_link_platform(href)})
        full = "".join(parts).strip() or None
        if full:
            for u in _URL_RE.findall(full):
                links.append({"url": u, "text": u, "platform": detect_link_platform(u)})
        return full, _dedupe_links(links)
    return None, []


def _parse_json_export(data: Dict[str, Any]) -> Tuple[Optional[str], List[ParsedCommunityPost]]:
    channel_title = data.get("name")
    posts: List[ParsedCommunityPost] = []
    for msg in data.get("messages", []):
        if not isinstance(msg, dict) or msg.get("type") != "message":
            continue
        msg_id = msg.get("id")
        if not isinstance(msg_id, int):
            continue

        date_unix = msg.get("date_unixtime")
        if date_unix:
            try:
                published_at = datetime.fromtimestamp(int(date_unix), tz=timezone.utc).replace(tzinfo=None)
            except Exception:
                published_at = datetime.now(timezone.utc).replace(tzinfo=None)
        elif msg.get("date"):
            try:
                published_at = datetime.fromisoformat(str(msg["date"])).replace(tzinfo=None)
            except Exception:
                published_at = datetime.now(timezone.utc).replace(tzinfo=None)
        else:
            published_at = datetime.now(timezone.utc).replace(tzinfo=None)

        text, links = _extract_json_text(msg.get("text"))
        hashtags = extract_hashtags(text)

        media_type = msg.get("media_type") or ""
        file_path = msg.get("file") or ""
        mime_type = msg.get("mime_type") or ""
        has_photo = bool(msg.get("photo"))
        has_audio = (
            media_type == "audio_file"
            or mime_type.startswith("audio/")
            or file_path.lower().endswith(_AUDIO_EXTS)
        )
        has_video = media_type in ("video_file", "video_message")
        has_voice = media_type == "voice_message"

        hints: List[Dict[str, Any]] = []
        audio_ids: List[int] = []
        photo_ids: List[int] = []
        if has_audio:
            audio_ids.append(msg_id)
            title_parts = [p for p in (msg.get("performer"), msg.get("title")) if p]
            hints.append({
                "msg_id": msg_id,
                "kind": "audio",
                "title": " - ".join(title_parts) if title_parts else (file_path.split("/")[-1] if file_path else None),
                "duration_text": None,
            })
        if has_photo:
            photo_ids.append(msg_id)
            hints.append({"msg_id": msg_id, "kind": "photo"})
        if has_video:
            hints.append({"msg_id": msg_id, "kind": "video"})
        if has_voice:
            hints.append({"msg_id": msg_id, "kind": "voice"})

        if not text and not links and not hints:
            continue

        posts.append(
            ParsedCommunityPost(
                tg_message_id=msg_id,
                published_at=published_at,
                text=text,
                hashtags=hashtags,
                links=links,
                reply_to_msg_id=msg.get("reply_to_message_id"),
                is_joined=False,
                has_audio=has_audio,
                has_photo=has_photo,
                has_video=has_video,
                has_voice=has_voice,
                audio_msg_ids=audio_ids,
                photo_msg_ids=photo_ids,
                media_hints=hints,
            )
        )
    return channel_title, posts


def group_parsed_posts(raw_posts: List[ParsedCommunityPost]) -> List[ParsedCommunityPost]:
    """
    Merge release/album attachments into a single wall post:
    - Audio-only messages (no text/photo) following within <= 45s or replying to the same anchor
      get attached to that preceding release/cover post.
    - Photo-only messages or media-group bursts (<= 5s) where at most one item has text
      get merged into a single multi-media post (preserving caption whether on first or last item).
    Never merges two posts that each have distinct text!
    """
    if not raw_posts:
        return []

    raw_posts_sorted = sorted(raw_posts, key=lambda p: p.tg_message_id)
    grouped: List[ParsedCommunityPost] = []

    for cur in raw_posts_sorted:
        if not grouped:
            grouped.append(cur)
            continue

        prev = grouped[-1]
        delta_sec = abs((cur.published_at - prev.published_at).total_seconds())

        # Case 0: Telegram media group where caption was placed on the LAST item (burst <= 5s, prev had no text)
        if (
            cur.text
            and not prev.text
            and not prev.links
            and delta_sec <= 5
            and (
                (prev.has_photo and cur.has_photo)
                or (prev.has_audio and cur.has_audio)
            )
        ):
            cur.has_audio = cur.has_audio or prev.has_audio
            cur.has_photo = cur.has_photo or prev.has_photo
            cur.has_video = cur.has_video or prev.has_video
            cur.has_voice = cur.has_voice or prev.has_voice
            cur.audio_msg_ids = prev.audio_msg_ids + cur.audio_msg_ids
            cur.photo_msg_ids = prev.photo_msg_ids + cur.photo_msg_ids
            cur.media_hints = prev.media_hints + cur.media_hints
            if prev.reply_to_msg_id and not cur.reply_to_msg_id:
                cur.reply_to_msg_id = prev.reply_to_msg_id
            grouped[-1] = cur
            continue

        # Case 1: Pure audio attachment belonging to previous post/release
        is_pure_audio = cur.has_audio and not cur.text and not cur.has_photo and not cur.has_video
        same_reply_thread = (
            cur.reply_to_msg_id is not None
            and (cur.reply_to_msg_id == prev.tg_message_id or cur.reply_to_msg_id == prev.reply_to_msg_id)
        )
        if is_pure_audio and (same_reply_thread or delta_sec <= 45):
            prev.has_audio = True
            prev.audio_msg_ids.extend(cur.audio_msg_ids)
            prev.media_hints.extend(cur.media_hints)
            continue

        # Case 2: Media-group photos sent in the same burst (<= 5s) where cur has no text
        is_pure_photo = cur.has_photo and not cur.text and not cur.has_audio and not cur.has_video
        if is_pure_photo and delta_sec <= 5 and (prev.has_photo or prev.has_audio):
            prev.has_photo = True
            prev.photo_msg_ids.extend(cur.photo_msg_ids)
            prev.media_hints.extend(cur.media_hints)
            continue

        grouped.append(cur)

    return grouped


def parse_community_export(
    files: List[Tuple[str, bytes]],
) -> Tuple[Optional[str], List[ParsedCommunityPost]]:
    """
    Parse one or more uploaded export files (messages.html, messages2.html, or result.json).
    Returns (channel_title, grouped_posts).
    """
    channel_title: Optional[str] = None
    all_posts: List[ParsedCommunityPost] = []

    for filename, content in files:
        lower_name = (filename or "").lower()
        text_content = content.decode("utf-8", errors="replace")

        if lower_name.endswith(".json") or text_content.lstrip().startswith("{"):
            data = json.loads(text_content)
            title, posts = _parse_json_export(data)
            if title and not channel_title:
                channel_title = title
            all_posts.extend(posts)
        else:
            parser = _TelegramHtmlExportParser()
            parser.feed(text_content)
            parser.close()
            if parser.channel_title and not channel_title:
                channel_title = parser.channel_title
            all_posts.extend(parser.messages)

    # Deduplicate by tg_message_id before grouping
    by_id: Dict[int, ParsedCommunityPost] = {}
    for p in all_posts:
        by_id[p.tg_message_id] = p

    grouped = group_parsed_posts(list(by_id.values()))
    return channel_title, grouped
