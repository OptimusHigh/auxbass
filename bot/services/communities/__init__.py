"""
TG Player - Communities Package
Music communities and artist channels backed by Telegram channels.
"""
from .export_parser import ParsedCommunityPost, parse_community_export
from .service import CommunityService, community_service

__all__ = [
    "ParsedCommunityPost",
    "parse_community_export",
    "CommunityService",
    "community_service",
]
