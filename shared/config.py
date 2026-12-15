"""
TG Player - Shared Configuration
"""
import os
import warnings
from pydantic import field_validator
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings"""
    
    # Bot
    bot_token: str
    bot_username: str = ""  # For Telegram Login Widget
    app_name: str = "AuxBass"
    bot_name: str = ""
    
    @property
    def display_name(self) -> str:
        return self.bot_name or self.app_name or "AuxBass"
    
    @field_validator("bot_token", mode="before")
    @classmethod
    def clean_bot_token(cls, v: str) -> str:
        if isinstance(v, str):
            return v.strip()
        return v
        
    @field_validator("bot_username", mode="before")
    @classmethod
    def clean_bot_username(cls, v: str) -> str:
        if not v or not isinstance(v, str):
            return ""
        cleaned = v.strip().lstrip("@")
        lowered = cleaned.lower()
        if lowered in ("", "your_bot_username", "your_bot_username_here", "enter_your_bot_username", "none", "null") or lowered.startswith("your_bot") or "enter_your" in lowered:
            return ""
        return cleaned
    
    # Telegram Bot API URL (use local server to bypass 20MB limit)
    # Default: https://api.telegram.org (20MB download limit)
    # Local server: http://localhost:8081 (no limit)
    telegram_api_url: str = "https://api.telegram.org"
    
    # Database
    database_url: str = "sqlite+aiosqlite:///./tg_player.db"
    
    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_url: str = "http://localhost:8000"
    
    # Mini App
    webapp_url: str = "http://localhost:5173"
    
    # Security
    # ВАЖНО: SECRET_KEY должен быть одинаковым между перезапусками!
    # Иначе все JWT токены станут невалидными и пользователей выкинет из аккаунтов.
    secret_key: str = "dev-secret-key"
    jwt_algorithm: str = "HS256"
    jwt_expire_days: int = 30  # JWT token expiration
    
    # Last.fm API (for artist images)
    lastfm_api_key: str = ""
    
    # Proxy & Network settings (for YouTube / SoundCloud scraping where restricted)
    proxy_url: str = ""  # e.g. "http://user:pass@host:port" or "socks5://host:port"
    ytdlp_timeout: int = 15  # Network socket timeout in seconds
    ytdlp_cookies_file: str = ""  # Optional path to Netscape cookies.txt for yt-dlp
    ytdlp_pot_base_url: str = ""  # Optional bgutil-ytdlp-pot-provider HTTP server URL
    ytdlp_youtube_min_delay: float = 6.0  # Minimum delay between YouTube requests
    ytdlp_youtube_max_playlist_tracks: int = 25  # Max tracks per YouTube playlist import
    ytdlp_youtube_cooldown_minutes: int = 20  # Pause duration on YouTube bot-check or 429
    
    # Minecraft integration (ganj4core -> tg_player service auth)
    minecraft_service_token: str = ""
    minecraft_pack_base_url: str = ""  # e.g. https://tg-player.example.com - used to build pack URLs; falls back to api_url

    # Scanner buffer chat ID (private group where bot forwards messages for scanning)
    # If set, scan_channel will forward to this chat instead of user's DM — no spam.
    # Create a private group, add the bot as admin, set the group's chat_id here.
    scanner_buffer_chat_id: int = 0
    
    # Admin Telegram IDs (for managing server playlists & system operations)
    admin_ids: list[int] = [874295897]

    @field_validator("admin_ids", mode="before")
    @classmethod
    def clean_admin_ids(cls, v):
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("[") and v.endswith("]"):
                import json
                try:
                    return [int(x) for x in json.loads(v)]
                except Exception:
                    pass
            return [int(x.strip()) for x in v.split(",") if x.strip().isdigit()]
        elif isinstance(v, (list, set, tuple)):
            return [int(x) for x in v]
        return [874295897]

    class Config:
        env_file = (".env", ".env.local")
        env_file_encoding = "utf-8"
        extra = "ignore"


def is_admin(user_id: int) -> bool:
    """Check if telegram user_id has admin privileges."""
    try:
        return int(user_id) in get_settings().admin_ids
    except Exception:
        return False


def detect_system_proxy() -> str:
    """Detect available proxy from environment, Windows registry, or local proxy clients."""
    import sys
    # 1. Environment variables
    for key in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "all_proxy"):
        val = os.environ.get(key)
        if val and val.strip():
            return val.strip()

    # 2. Windows registry
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
                server, _ = winreg.QueryValueEx(key, "ProxyServer")
                if server and isinstance(server, str) and server.strip():
                    server = server.strip()
                    if ";" in server:
                        for part in server.split(";"):
                            if part.startswith("http=") or part.startswith("https="):
                                server = part.split("=")[-1]
                                break
                    if not server.startswith("http://") and not server.startswith("socks"):
                        server = f"http://{server}"
                    return server
        except Exception:
            pass

    # 3. Check common local proxy ports (v2rayN, Xray, Clash, sing-box)
    import socket
    for port in (10809, 7890, 10808):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.15)
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    proto = "socks5" if port == 10808 else "http"
                    return f"{proto}://127.0.0.1:{port}"
        except Exception:
            pass

    return ""


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    
    # Предупреждение о дефолтном SECRET_KEY в production
    if settings.secret_key == "dev-secret-key":
        # Проверяем, запущено ли в Docker (признак production)
        if os.path.exists("/.dockerenv") or os.environ.get("DOCKER_CONTAINER"):
            warnings.warn(
                "\n⚠️  ВНИМАНИЕ: Используется дефолтный SECRET_KEY!\n"
                "   Это приведёт к выбросу пользователей из аккаунтов при перезапуске контейнера.\n"
                "   Установите SECRET_KEY в .env файле с постоянным случайным значением.\n"
                "   Пример: SECRET_KEY=$(openssl rand -hex 32)\n",
                UserWarning,
                stacklevel=2
            )
    
    if not settings.proxy_url:
        detected = detect_system_proxy()
        if detected:
            settings.proxy_url = detected

    if settings.proxy_url:
        p = settings.proxy_url.strip()
        os.environ["HTTP_PROXY"] = p
        os.environ["HTTPS_PROXY"] = p
        os.environ["ALL_PROXY"] = p
        os.environ["http_proxy"] = p
        os.environ["https_proxy"] = p
        os.environ["all_proxy"] = p
    
    return settings


def get_proxy_url() -> str | None:
    """Get active proxy URL from settings, environment, or system detection."""
    settings = get_settings()
    if settings.proxy_url and settings.proxy_url.strip():
        return settings.proxy_url.strip()
    return None

