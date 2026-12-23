"""
TG Player - Enrichment Processor

Orchestrates metadata enrichment from multiple sources.
"""
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field

from .deezer import deezer_client
from .lastfm import lastfm_client
from .tracklist_matcher import album_tracklist_matcher
from shared.matching import (
    normalize_genre,
    GENRE_MAPPINGS,
    fuzzy_match_album,
    ALBUM_MATCH_THRESHOLD,
    clean_track_metadata,
    is_bogus_album_name,
)

logger = logging.getLogger(__name__)

# Placeholder artist values that indicate the artist is unknown/missing.
# Tracks with these "artists" should NOT be assigned to albums because
# Deezer/Last.fm matches by title alone are unreliable.
PLACEHOLDER_ARTISTS = {
    "", "неизвестен", "неизвестный", "неизвестный исполнитель",
    "unknown", "unknown artist", "various", "various artists",
    "va", "разные исполнители", "разные",
}


@dataclass
class EnrichmentResult:
    """Result of track enrichment"""
    success: bool
    confidence: int  # 0-100
    
    # Enriched metadata
    canonical_title: Optional[str] = None
    canonical_artist: Optional[str] = None
    album_name: Optional[str] = None
    genre: Optional[str] = None  # Deezer genre (broad category)
    tags: List[str] = field(default_factory=list)  # Last.fm tags (detailed)
    cover_url: Optional[str] = None
    release_date: Optional[str] = None
    track_number: Optional[int] = None
    
    # External IDs
    deezer_track_id: Optional[int] = None
    deezer_album_id: Optional[int] = None
    lastfm_url: Optional[str] = None
    
    # Source info
    source: str = "none"  # deezer, lastfm, combined


class EnrichmentProcessor:
    """
    Processes track enrichment using multiple APIs.
    
    Strategy:
    1. Try Last.fm first (richer database, better for albums/genres)
    2. Enhance with Deezer (covers, track numbers, deezer IDs)
    3. Fallback to tracklist matching if album still not found
    """
    
    async def enrich_track(
        self,
        title: str,
        artist: str,
        duration: Optional[int] = None,
        expected_album: Optional[str] = None,
    ) -> EnrichmentResult:
        """
        Enrich a track with metadata from external APIs.
        
        Args:
            title: Track title
            artist: Artist name
            duration: Optional track duration in seconds
            expected_album: Optional known album name to prevent cross-album contamination
        
        Returns:
            EnrichmentResult with all found metadata
        """
        if not title:
            return EnrichmentResult(success=False, confidence=0)
        
        # Skip placeholder titles - no point searching for "Без названия"
        if title == "Без названия" or title.lower() in ["untitled", "unknown", "без названия"]:
            return EnrichmentResult(success=False, confidence=0)
        
        # Clean title & artist from promotional junk before searching external APIs
        cleaned_title, cleaned_artist = clean_track_metadata(title, artist)
        search_title = cleaned_title or title
        search_artist = cleaned_artist if cleaned_artist not in ("Unknown Artist", "") else (artist or "")
        
        # Detect placeholder artist — enrichment can still find tags/genre,
        # but album assignment must be blocked (title-only Deezer matches
        # are unreliable and produce garbage albums)
        artist_is_placeholder = not search_artist or search_artist.strip().lower() in PLACEHOLDER_ARTISTS
        
        result = EnrichmentResult(success=False, confidence=0, source="none")
        
        # 1. Try Last.fm first (richer database, priority source)
        if lastfm_client.is_configured:
            lastfm_data = await self._enrich_from_lastfm(search_title, search_artist)
            
            if lastfm_data:
                result.success = True
                result.source = "lastfm"
                result.confidence = 70
                
                if lastfm_data.get("album"):
                    result.album_name = lastfm_data["album"]
                
                if lastfm_data.get("genre"):
                    result.genre = lastfm_data["genre"]
                
                if lastfm_data.get("tags"):
                    result.tags = lastfm_data["tags"]
                
                if lastfm_data.get("lastfm_url"):
                    result.lastfm_url = lastfm_data["lastfm_url"]
        
        # 2. Enhance with Deezer (covers, track numbers, IDs, canonical metadata)
        deezer_data = await self._enrich_from_deezer(
            search_title, search_artist, duration=duration, expected_album=expected_album
        )
        
        if deezer_data:
            if not result.success:
                result.success = True
                result.source = "deezer"
                result.confidence = 65
            else:
                result.source = "lastfm+deezer"
                result.confidence = min(100, result.confidence + 20)
            
            # Canonical names
            if deezer_data.get("canonical_title"):
                result.canonical_title = deezer_data["canonical_title"]
            if deezer_data.get("canonical_artist"):
                result.canonical_artist = deezer_data["canonical_artist"]
            
            # Deezer track number and IDs
            if deezer_data.get("track_number"):
                result.track_number = deezer_data["track_number"]
            
            deezer_album = deezer_data.get("album")
            
            if result.album_name and deezer_album:
                # Both sources returned album names — cross-validate
                album_similarity = fuzzy_match_album(result.album_name, deezer_album)
                
                if album_similarity >= ALBUM_MATCH_THRESHOLD:
                    # Albums agree — prefer Deezer canonical name and store verified album ID + cover
                    result.album_name = deezer_album
                    result.deezer_album_id = deezer_data.get("deezer_album_id")
                    if deezer_data.get("cover_url"):
                        result.cover_url = deezer_data["cover_url"]
                    result.confidence = min(100, result.confidence + 10)
                    logger.debug(
                        f"Album cross-validated: '{deezer_album}' "
                        f"(similarity={album_similarity:.2f})"
                    )
                else:
                    # Albums disagree! NEVER mix Last.fm album name with Deezer's mismatched album ID / cover
                    logger.info(
                        f"Album mismatch for '{title}': "
                        f"Last.fm='{result.album_name}' vs Deezer='{deezer_album}' "
                        f"(similarity={album_similarity:.2f})."
                    )
                    # If Deezer had high confidence, use Deezer's album and Deezer's ID together
                    if deezer_data.get("confidence", 0) >= 75:
                        result.album_name = deezer_album
                        result.deezer_album_id = deezer_data.get("deezer_album_id")
                        if deezer_data.get("cover_url"):
                            result.cover_url = deezer_data["cover_url"]
                    else:
                        # Keep Last.fm album name, but DROP Deezer album ID & cover
                        result.deezer_album_id = None
                        result.confidence = max(50, result.confidence - 10)
            elif deezer_album:
                # Only Deezer has album — use it with its ID and cover
                result.album_name = deezer_album
                result.deezer_album_id = deezer_data.get("deezer_album_id")
                if deezer_data.get("cover_url"):
                    result.cover_url = deezer_data["cover_url"]
            else:
                # Only Last.fm has album (or neither) — clear deezer_album_id
                result.deezer_album_id = None
            
            # Always take Deezer track ID
            result.deezer_track_id = deezer_data.get("deezer_track_id")
            
            if deezer_data.get("release_date"):
                result.release_date = deezer_data["release_date"]
        
        # --- Strip album info when artist is unknown ---
        # Title-only matches produce garbage albums (random tracks matched
        # to unrelated albums). Keep tags/genre/cover but drop album assignment.
        if artist_is_placeholder and result.album_name:
            logger.info(
                f"Dropping album '{result.album_name}' for '{title}' — "
                f"artist is placeholder ('{artist}')"
            )
            result.album_name = None
            result.deezer_album_id = None
            result.track_number = None
            # Lower confidence — we can't be sure about anything without artist
            result.confidence = min(result.confidence, 40)
        
        # 3. FALLBACK: If still no album found, try tracklist matching
        # Searches through artist album tracklists (from Last.fm) to find the track
        # Skip fallback for placeholder artists — tracklist matching needs a real artist
        if not result.album_name and artist and not artist_is_placeholder and lastfm_client.is_configured:
            tracklist_match = await self._enrich_from_tracklist(title, artist)
            
            if tracklist_match:
                result.success = True
                result.album_name = tracklist_match.get("album_name")
                result.track_number = tracklist_match.get("track_number")
                
                if tracklist_match.get("cover_url") and not result.cover_url:
                    result.cover_url = tracklist_match["cover_url"]
                
                if result.source == "none":
                    result.source = "tracklist"
                else:
                    result.source = f"{result.source}+tracklist"
                
                result.confidence = max(result.confidence, 60)
                logger.info(
                    f"Found album via tracklist: {title} -> {result.album_name} "
                    f"(track #{result.track_number})"
                )
        
        # Normalize genre
        if result.genre:
            result.genre = normalize_genre(result.genre)
        
        # Never leak mismatched album metadata when expected_album is already known
        has_expected_album = bool(expected_album and not is_bogus_album_name(expected_album))
        if has_expected_album and result.album_name:
            if fuzzy_match_album(expected_album, result.album_name) < ALBUM_MATCH_THRESHOLD:
                logger.info(
                    f"Dropping mismatched enrichment album '{result.album_name}' for '{title}' "
                    f"(expected '{expected_album}')"
                )
                result.album_name = None
                result.deezer_album_id = None
                result.track_number = None
        
        return result
    
    async def _enrich_from_deezer(
        self,
        title: str,
        artist: str,
        duration: Optional[int] = None,
        expected_album: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Get enrichment data from Deezer"""
        try:
            track = await deezer_client.search_track(
                title, artist, duration=duration, expected_album=expected_album
            )
            
            if not track:
                return None
            
            result = {
                "deezer_track_id": track.get("id"),
                "confidence": 75,
                "canonical_title": track.get("title"),
            }
            artist_obj = track.get("artist")
            if isinstance(artist_obj, dict) and artist_obj.get("name"):
                result["canonical_artist"] = artist_obj["name"]
            
            # Get album info — validate against expected_album if known
            album = track.get("album", {})
            deezer_album_title = album.get("title") if album else None
            album_matches_expected = True
            if expected_album and not is_bogus_album_name(expected_album) and deezer_album_title:
                album_matches_expected = (
                    fuzzy_match_album(expected_album, deezer_album_title) >= ALBUM_MATCH_THRESHOLD
                )
                if not album_matches_expected:
                    logger.info(
                        f"Deezer match '{track.get('title')}' belongs to album '{deezer_album_title}' "
                        f"!= expected '{expected_album}'; omitting Deezer album fields."
                    )

            if album and album_matches_expected:
                result["album"] = deezer_album_title
                result["deezer_album_id"] = album.get("id")
                
                # Get high-res cover
                cover = album.get("cover_xl") or album.get("cover_big") or album.get("cover_medium")
                if cover:
                    result["cover_url"] = cover
                
                # Get track position in album & release date
                if album.get("id"):
                    album_tracks = await deezer_client.get_album_tracks(album["id"])
                    for i, t in enumerate(album_tracks, 1):
                        if t.get("id") == track.get("id"):
                            result["track_number"] = i
                            break
                    
                    full_album = await deezer_client.get_album(album["id"])
                    if full_album and full_album.get("release_date"):
                        result["release_date"] = full_album["release_date"]
            
            return result
            
        except Exception as e:
            logger.error(f"Deezer enrichment error: {e}")
            return None
    
    async def _enrich_from_lastfm(
        self,
        title: str,
        artist: str,
    ) -> Optional[Dict[str, Any]]:
        """Get enrichment data from Last.fm including combined tags"""
        try:
            track_info = await lastfm_client.get_track_info(title, artist)
            
            if not track_info:
                # Even without track info, try to get tags
                tags = await lastfm_client.get_combined_tags(title, artist)
                if tags:
                    return {"tags": tags}
                return None
            
            result = {
                "lastfm_url": track_info.get("url"),
            }
            
            # Album
            if track_info.get("album"):
                result["album"] = track_info["album"]
            
            # Get combined tags (track + artist)
            tags = await lastfm_client.get_combined_tags(title, artist)
            if tags:
                result["tags"] = tags
                
                # Also set genre from first tag that maps to a known genre
                for tag in tags:
                    tag_lower = tag.lower()
                    if tag_lower in GENRE_MAPPINGS:
                        result["genre"] = GENRE_MAPPINGS[tag_lower]
                        break
                
                # If no mapping found, use first tag as genre fallback
                if "genre" not in result:
                    result["genre"] = tags[0]
            
            return result
            
        except Exception as e:
            logger.error(f"Last.fm enrichment error: {e}")
            return None
    
    async def _enrich_from_tracklist(
        self,
        title: str,
        artist: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Find album by searching through artist album tracklists.
        Used as fallback when direct track search fails.
        """
        try:
            match = await album_tracklist_matcher.find_album_for_track(
                track_title=title,
                artist=artist,
                match_threshold=0.75
            )
            
            if match:
                return {
                    "album_name": match.get("album_name"),
                    "cover_url": match.get("cover_url"),
                    "track_number": match.get("track_number"),
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Tracklist matching error: {e}")
            return None
    
    async def get_artist_image(self, artist: str) -> Optional[str]:
        """
        Get artist image URL.
        Last.fm is better for artist images than Deezer.
        """
        if not lastfm_client.is_configured:
            return None
        
        try:
            artist_info = await lastfm_client.get_artist_info(artist)
            if artist_info:
                return artist_info.get("image_url")
        except Exception as e:
            logger.error(f"Artist image error: {e}")
        
        return None
    
    async def close(self):
        """Close all API clients"""
        await deezer_client.close()
        await lastfm_client.close()
        await album_tracklist_matcher.close()


# Global instance
enrichment_processor = EnrichmentProcessor()
