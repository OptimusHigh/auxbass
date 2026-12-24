"""
User-friendly error formatting and YouTube rate-limit exceptions for ingestion.
"""
import re


class YouTubeAccountCooldownError(RuntimeError):
    """Raised when YouTube ingestion is paused by the anti-ban circuit breaker."""


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")

_ERROR_RULES = (
    (
        ("confirm you’re not a bot", "confirm you're not a bot", "sign in to confirm"),
        "YouTube временно ограничил запросы с сервера. Попробуйте позже или отправьте аудиофайл напрямую.",
    ),
    (
        ("http error 429", "too many requests"),
        "YouTube ограничил частоту запросов. Импорт временно на паузе, повторите позже.",
    ),
    (
        ("confirm your age", "age-restricted", "inappropriate for some users"),
        "Видео имеет возрастное ограничение YouTube и недоступно для импорта.",
    ),
    (
        ("video unavailable", "private video", "this video is not available", "has been removed"),
        "Видео недоступно, удалено или скрыто автором.",
    ),
    (
        ("drm protected", "защищён drm"),
        "Трек защищён DRM и не может быть загружен.",
    ),
    (
        (
            "http 451",
            "http error 451",
            "status 451",
            "451 unavailable",
            "unavailable for legal reasons",
            "geo-blocked",
            "geoblocked",
            "яндекс музыка недоступна через текущий прокси/ip",
        ),
        "Яндекс Музыка недоступна через текущий прокси/IP.",
    ),
    (
        (
            "yandex plus",
            "plus required",
            "subscription required",
            "требуется яндекс плюс",
            "подписка яндекс плюс",
        ),
        "Для доступа к этому треку требуется подписка Яндекс Плюс или авторизация аккаунта.",
    ),
    (
        (
            "playlist not found",
            "private playlist",
            "плейлист недоступен",
            "приватный плейлист",
            "playlist is private",
        ),
        "Плейлист Яндекс Музыки недоступен или является приватным.",
    ),
    (
        ("timed out", "timeout", "connection reset", "temporary failure in name resolution"),
        "Превышено время ожидания ответа от источника. Попробуйте позже.",
    ),
)


def format_ingestion_error(err: object, provider_name: str = "") -> str:
    """Convert raw provider/yt-dlp errors into concise Russian messages for users."""
    if isinstance(err, YouTubeAccountCooldownError):
        return str(err)

    raw = _ANSI_RE.sub("", str(err or "")).strip()
    lowered = raw.lower()

    if provider_name == "yandex" and "451" in lowered:
        return "Яндекс Музыка недоступна через текущий прокси/IP."

    for needles, message in _ERROR_RULES:
        if any(needle in lowered for needle in needles):
            return message

    if not raw:
        return "Не удалось обработать аудиофайл."

    if len(raw) > 160:
        return raw[:157] + "..."
    return raw
