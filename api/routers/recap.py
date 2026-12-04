"""
TG Player API v2 - Yearly Recap Router
"""
import time
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database import get_db
from api.routers.auth import get_current_user
from api.schemas.common import TelegramUser

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Recap"])

_RECAP_CACHE: Dict[int, tuple[float, Dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 300.0

MONTH_NAMES_RU = {
    1: "Январь",
    2: "Февраль",
    3: "Март",
    4: "Апрель",
    5: "Май",
    6: "Июнь",
    7: "Июль",
    8: "Август",
    9: "Сентябрь",
    10: "Октябрь",
    11: "Ноябрь",
    12: "Декабрь",
}


def _year_bounds(year: int) -> tuple[str, str]:
    start = f"{year:04d}-01-01 00:00:00"
    end = f"{year + 1:04d}-01-01 00:00:00"
    return start, end


def _normalize_bot_label(name: Optional[str]) -> str:
    if not name:
        return "Другой бот"
    cleaned = name.replace("\u3164", "").strip()
    lower = cleaned.lower()
    if "soundcloud" in lower:
        return "SoundCloud"
    if "spotify" in lower:
        return "Spotify"
    if "youtube" in lower:
        return "YouTube"
    if "deezload" in lower:
        return "DeezLoad"
    if "music downloader" in lower:
        return "Music Downloader"
    return cleaned or "Другой бот"


async def _build_global_recap(db: AsyncSession, year: int) -> Dict[str, Any]:
    start_dt, end_dt = _year_bounds(year)
    params = {"start": start_dt, "end": end_dt}

    overview_row = (
        await db.execute(
            text(
                """
                SELECT
                    (SELECT COUNT(*) FROM users) AS total_users,
                    (SELECT COUNT(*) FROM users WHERE created_at >= :start AND created_at < :end) AS new_users,
                    (SELECT COUNT(*) FROM tracks WHERE created_at >= :start AND created_at < :end) AS tracks_added,
                    (SELECT COUNT(*) FROM tracks) AS total_tracks,
                    (SELECT COALESCE(SUM(duration), 0) FROM tracks WHERE created_at >= :start AND created_at < :end) AS total_duration,
                    (SELECT COALESCE(SUM(file_size), 0) FROM tracks WHERE created_at >= :start AND created_at < :end) AS total_size,
                    (SELECT COALESCE(SUM(play_count), 0) FROM tracks) AS total_plays,
                    (SELECT COUNT(*) FROM user_library WHERE is_liked = 1) AS total_likes,
                    (SELECT COUNT(*) FROM albums) AS total_albums,
                    (SELECT COUNT(*) FROM playlists) AS total_playlists,
                    (SELECT COUNT(*) FROM track_tags) AS total_tags,
                    (SELECT COUNT(*) FROM track_lyrics) AS total_lyrics,
                    (SELECT COUNT(*) FROM user_channels WHERE is_active = 1) AS active_channels
                """
            ),
            params,
        )
    ).mappings().first()

    overview = {
        "total_users": int(overview_row["total_users"] or 0),
        "new_users": int(overview_row["new_users"] or 0),
        "tracks_added": int(overview_row["tracks_added"] or 0),
        "total_tracks": int(overview_row["total_tracks"] or 0),
        "total_duration_seconds": int(overview_row["total_duration"] or 0),
        "total_size_bytes": int(overview_row["total_size"] or 0),
        "total_plays": int(overview_row["total_plays"] or 0),
        "total_likes": int(overview_row["total_likes"] or 0),
        "total_albums": int(overview_row["total_albums"] or 0),
        "total_playlists": int(overview_row["total_playlists"] or 0),
        "total_tags": int(overview_row["total_tags"] or 0),
        "total_lyrics": int(overview_row["total_lyrics"] or 0),
        "active_channels": int(overview_row["active_channels"] or 0),
    }

    # Monthly activity for tracks and users
    track_months_rows = (
        await db.execute(
            text(
                """
                SELECT CAST(strftime('%m', created_at) AS INTEGER) AS m, COUNT(*) AS cnt
                FROM tracks
                WHERE created_at >= :start AND created_at < :end
                GROUP BY m
                """
            ),
            params,
        )
    ).mappings().all()
    track_by_month = {int(r["m"]): int(r["cnt"]) for r in track_months_rows if r["m"] is not None}

    user_months_rows = (
        await db.execute(
            text(
                """
                SELECT CAST(strftime('%m', created_at) AS INTEGER) AS m, COUNT(*) AS cnt
                FROM users
                WHERE created_at >= :start AND created_at < :end
                GROUP BY m
                """
            ),
            params,
        )
    ).mappings().all()
    user_by_month = {int(r["m"]): int(r["cnt"]) for r in user_months_rows if r["m"] is not None}

    monthly_activity = [
        {
            "month": m,
            "label": MONTH_NAMES_RU[m],
            "tracks": track_by_month.get(m, 0),
            "users": user_by_month.get(m, 0),
        }
        for m in range(1, 13)
    ]

    peak_month = max(monthly_activity, key=lambda item: item["tracks"], default={"month": 1, "label": "Январь", "tracks": 0})

    # Import sources: library source breakdown
    lib_sources_rows = (
        await db.execute(
            text(
                """
                SELECT COALESCE(source, 'uploaded') AS source, COUNT(*) AS cnt
                FROM user_library
                GROUP BY source
                ORDER BY cnt DESC
                """
            )
        )
    ).mappings().all()
    library_sources = [{"source": r["source"], "count": int(r["cnt"])} for r in lib_sources_rows]

    # Bot forwards breakdown
    bot_rows = (
        await db.execute(
            text(
                """
                SELECT forward_source_type, forward_source_name, COUNT(*) AS cnt
                FROM tracks
                WHERE forward_source_type IS NOT NULL
                  AND created_at >= :start AND created_at < :end
                GROUP BY forward_source_type, forward_source_name
                ORDER BY cnt DESC
                """
            ),
            params,
        )
    ).mappings().all()

    bot_totals: Dict[str, int] = {}
    channels_forward_count = 0
    for r in bot_rows:
        ftype = r["forward_source_type"]
        cnt = int(r["cnt"])
        if ftype == "bot":
            label = _normalize_bot_label(r["forward_source_name"])
            bot_totals[label] = bot_totals.get(label, 0) + cnt
        elif ftype == "channel":
            channels_forward_count += cnt

    top_bots = [
        {"name": name, "count": count}
        for name, count in sorted(bot_totals.items(), key=lambda x: x[1], reverse=True)[:5]
    ]

    # URL imports
    url_rows = (
        await db.execute(
            text(
                """
                SELECT
                    CASE
                        WHEN source_url LIKE '%soundcloud%' THEN 'SoundCloud'
                        WHEN source_url LIKE '%youtube%' OR source_url LIKE '%youtu.be%' THEN 'YouTube'
                        WHEN source_url LIKE '%spotify%' THEN 'Spotify'
                        WHEN source_url LIKE '%yandex%' THEN 'Яндекс Музыка'
                        WHEN source_url LIKE '%vk.%' THEN 'VK'
                        ELSE 'Другие ссылки'
                    END AS provider,
                    COUNT(*) AS cnt
                FROM tracks
                WHERE source_url IS NOT NULL AND source_url != ''
                  AND created_at >= :start AND created_at < :end
                GROUP BY provider
                ORDER BY cnt DESC
                """
            ),
            params,
        )
    ).mappings().all()
    url_sources = [{"name": r["provider"], "count": int(r["cnt"])} for r in url_rows]

    # Playlist import files
    import_file_rows = (
        await db.execute(
            text(
                """
                SELECT provider, COUNT(*) AS files_count, COALESCE(SUM(total_tracks), 0) AS tracks_count
                FROM user_import_files
                WHERE created_at >= :start AND created_at < :end
                GROUP BY provider
                ORDER BY tracks_count DESC
                """
            ),
            params,
        )
    ).mappings().all()
    import_files = [
        {
            "provider": str(r["provider"]).capitalize(),
            "files_count": int(r["files_count"]),
            "tracks_count": int(r["tracks_count"]),
        }
        for r in import_file_rows
    ]

    # Top genres
    genre_rows = (
        await db.execute(
            text(
                """
                SELECT genre, COUNT(*) AS cnt
                FROM track_enrichments
                WHERE genre IS NOT NULL AND TRIM(genre) != ''
                GROUP BY genre
                ORDER BY cnt DESC
                LIMIT 6
                """
            )
        )
    ).mappings().all()
    total_genre_hits = sum(int(r["cnt"]) for r in genre_rows) or 1
    top_genres = [
        {
            "name": r["genre"],
            "count": int(r["cnt"]),
            "percent": round(int(r["cnt"]) * 100 / total_genre_hits, 1),
        }
        for r in genre_rows
    ]

    # Top artists
    artist_rows = (
        await db.execute(
            text(
                """
                SELECT
                    COALESCE(NULLIF(TRIM(normalized_artist), ''), LOWER(TRIM(artist))) AS norm_key,
                    MIN(TRIM(artist)) AS display_name,
                    COUNT(*) AS track_count,
                    COALESCE(SUM(play_count), 0) AS play_count
                FROM tracks
                WHERE artist IS NOT NULL AND TRIM(artist) != ''
                GROUP BY norm_key
                ORDER BY track_count DESC
                LIMIT 5
                """
            )
        )
    ).mappings().all()
    top_artists = [
        {
            "name": r["display_name"],
            "track_count": int(r["track_count"]),
            "play_count": int(r["play_count"]),
        }
        for r in artist_rows
    ]

    # Top tracks by play_count
    top_track_rows = (
        await db.execute(
            text(
                """
                SELECT t.id, t.title, t.artist, t.play_count, t.duration, te.cover_url
                FROM tracks t
                LEFT JOIN track_enrichments te ON te.track_id = t.id
                WHERE t.play_count > 0
                ORDER BY t.play_count DESC, t.id ASC
                LIMIT 5
                """
            )
        )
    ).mappings().all()
    top_tracks = [
        {
            "id": int(r["id"]),
            "title": r["title"] or "Без названия",
            "artist": r["artist"] or "Неизвестный исполнитель",
            "play_count": int(r["play_count"] or 0),
            "duration": int(r["duration"] or 0),
            "cover_url": r["cover_url"],
        }
        for r in top_track_rows
    ]

    # Interesting records
    longest_row = (
        await db.execute(
            text(
                """
                SELECT title, artist, duration
                FROM tracks
                WHERE duration IS NOT NULL AND duration > 0
                ORDER BY duration DESC
                LIMIT 1
                """
            )
        )
    ).mappings().first()

    avg_duration_row = (
        await db.execute(
            text("SELECT COALESCE(AVG(duration), 0) AS avg_dur FROM tracks WHERE duration > 0")
        )
    ).mappings().first()

    records = {
        "peak_month": peak_month,
        "avg_duration_seconds": int(round(float(avg_duration_row["avg_dur"] or 0))) if avg_duration_row else 0,
        "longest_track": (
            {
                "title": longest_row["title"] or "Без названия",
                "artist": longest_row["artist"] or "Неизвестный исполнитель",
                "duration": int(longest_row["duration"] or 0),
            }
            if longest_row
            else None
        ),
    }

    top_users_rows = (
        await db.execute(
            text(
                """
                SELECT
                    COALESCE(NULLIF(TRIM(u.custom_nickname), ''), NULLIF(TRIM(u.username), ''), TRIM(u.first_name), 'Слушатель') AS display_name,
                    COUNT(ul.id) AS tracks_count,
                    COALESCE(SUM(ul.play_count), 0) AS plays_count,
                    COALESCE(SUM(ul.is_liked), 0) AS likes_count
                FROM users u
                JOIN user_library ul ON ul.user_id = u.id
                WHERE COALESCE(u.hide_profile, 0) = 0
                  AND COALESCE(u.hide_from_search, 0) = 0
                GROUP BY u.id
                HAVING tracks_count > 0
                ORDER BY tracks_count DESC, plays_count DESC
                LIMIT 5
                """
            )
        )
    ).mappings().all()
    top_users = [
        {
            "name": r["display_name"],
            "tracks_count": int(r["tracks_count"] or 0),
            "plays_count": int(r["plays_count"] or 0),
            "likes_count": int(r["likes_count"] or 0),
        }
        for r in top_users_rows
    ]

    return {
        "year": year,
        "overview": overview,
        "monthly_activity": monthly_activity,
        "import_sources": {
            "library_sources": library_sources,
            "top_bots": top_bots,
            "channel_forwards": channels_forward_count,
            "url_sources": url_sources,
            "import_files": import_files,
        },
        "top_genres": top_genres,
        "top_artists": top_artists,
        "top_tracks": top_tracks,
        "top_users": top_users,
        "records": records,
    }


async def _build_personal_recap(db: AsyncSession, user_id: int) -> Dict[str, Any]:
    stats_row = (
        await db.execute(
            text(
                """
                SELECT
                    (SELECT created_at FROM users WHERE id = :uid) AS joined_at,
                    (SELECT COUNT(*) FROM user_library WHERE user_id = :uid) AS tracks_count,
                    (SELECT COUNT(*) FROM user_library WHERE user_id = :uid AND is_liked = 1) AS liked_count,
                    (SELECT COALESCE(SUM(play_count), 0) FROM user_library WHERE user_id = :uid) AS plays_count,
                    (SELECT COUNT(*) FROM playlists WHERE owner_id = :uid AND COALESCE(is_system, 0) = 0) AS playlists_count
                """
            ),
            {"uid": user_id},
        )
    ).mappings().first()

    fav_artist_row = (
        await db.execute(
            text(
                """
                SELECT
                    MIN(TRIM(t.artist)) AS display_name,
                    COUNT(*) AS cnt
                FROM user_library ul
                JOIN tracks t ON t.id = ul.track_id
                WHERE ul.user_id = :uid AND t.artist IS NOT NULL AND TRIM(t.artist) != ''
                GROUP BY COALESCE(NULLIF(TRIM(t.normalized_artist), ''), LOWER(TRIM(t.artist)))
                ORDER BY SUM(ul.play_count) DESC, cnt DESC
                LIMIT 1
                """
            ),
            {"uid": user_id},
        )
    ).mappings().first()

    fav_genre_row = (
        await db.execute(
            text(
                """
                SELECT te.genre, COUNT(*) AS cnt
                FROM user_library ul
                JOIN track_enrichments te ON te.track_id = ul.track_id
                WHERE ul.user_id = :uid AND te.genre IS NOT NULL AND TRIM(te.genre) != ''
                GROUP BY te.genre
                ORDER BY cnt DESC
                LIMIT 1
                """
            ),
            {"uid": user_id},
        )
    ).mappings().first()

    joined_at = stats_row["joined_at"] if stats_row else None
    if isinstance(joined_at, datetime):
        joined_at_str = joined_at.isoformat()
    else:
        joined_at_str = str(joined_at) if joined_at else None

    return {
        "joined_at": joined_at_str,
        "tracks_count": int(stats_row["tracks_count"] or 0) if stats_row else 0,
        "liked_count": int(stats_row["liked_count"] or 0) if stats_row else 0,
        "plays_count": int(stats_row["plays_count"] or 0) if stats_row else 0,
        "playlists_count": int(stats_row["playlists_count"] or 0) if stats_row else 0,
        "top_artist": fav_artist_row["display_name"] if fav_artist_row else None,
        "top_genre": fav_genre_row["genre"] if fav_genre_row else None,
    }


@router.get("")
async def get_yearly_recap(
    year: int = Query(default=2026, ge=2020, le=2035),
    db: AsyncSession = Depends(get_db),
    current_user: TelegramUser = Depends(get_current_user),
):
    """Get global player yearly recap and personal user contribution."""
    now = time.monotonic()
    cached = _RECAP_CACHE.get(year)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
        global_data = cached[1]
    else:
        global_data = await _build_global_recap(db, year)
        _RECAP_CACHE[year] = (now, global_data)

    personal = await _build_personal_recap(db, current_user.id)

    return {
        **global_data,
        "personal": personal,
    }
