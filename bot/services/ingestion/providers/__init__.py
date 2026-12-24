"""
TG Player - Ingestion Providers Package
"""
from .soundcloud import SoundCloudProvider
from .yandex import YandexMusicProvider

__all__ = ["SoundCloudProvider", "YandexMusicProvider"]
