/**
 * TG Player - Shared Formatters
 * Common formatting functions used across components
 */

/**
 * Format duration in seconds to MM:SS or HH:MM:SS
 * @param {number|null} seconds - Duration in seconds
 * @returns {string} Formatted duration
 */
export function formatDuration(seconds) {
  if (!seconds) return '0:00'
  
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const secs = seconds % 60
  
  if (hours > 0) {
    return `${hours}:${minutes.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
  }
  return `${minutes}:${secs.toString().padStart(2, '0')}`
}

/**
 * Format duration in human-readable form
 * @param {number|null} seconds - Duration in seconds
 * @returns {string} Formatted duration (e.g., "1 ч 23 мин")
 */
export function formatDurationLong(seconds) {
  if (!seconds) return '0 мин'
  
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  
  if (hours > 0) {
    return `${hours} ч ${minutes} мин`
  }
  return `${minutes} мин`
}

/**
 * Format file size in human-readable form
 * @param {number|null} bytes - File size in bytes
 * @returns {string} Formatted size
 */
export function formatFileSize(bytes) {
  if (!bytes) return '0 B'
  
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let unitIndex = 0
  let size = bytes
  
  while (size >= 1024 && unitIndex < units.length - 1) {
    size /= 1024
    unitIndex++
  }
  
  return `${size.toFixed(1)} ${units[unitIndex]}`
}

/**
 * Format play count in human-readable form
 * @param {number} count - Play count
 * @returns {string} Formatted count
 */
export function formatPlayCount(count) {
  if (!count) return '0'
  
  if (count >= 1000000) {
    return `${(count / 1000000).toFixed(1)}M`
  }
  if (count >= 1000) {
    return `${(count / 1000).toFixed(1)}K`
  }
  return count.toString()
}

/**
 * Format date relative to now
 * @param {string|Date} date - Date to format
 * @returns {string} Relative date string
 */
export function formatRelativeDate(date) {
  if (!date) return ''
  
  const d = new Date(date)
  const now = new Date()
  const diffMs = now - d
  const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24))
  
  if (diffDays === 0) return 'Сегодня'
  if (diffDays === 1) return 'Вчера'
  if (diffDays < 7) return `${diffDays} дн. назад`
  if (diffDays < 30) return `${Math.floor(diffDays / 7)} нед. назад`
  if (diffDays < 365) return `${Math.floor(diffDays / 30)} мес. назад`
  return `${Math.floor(diffDays / 365)} г. назад`
}

/**
 * Format timestamp for activity feed
 * @param {string|Date} date - Date to format
 * @returns {string} Human-friendly relative timestamp
 */
export function formatFeedTimestamp(date) {
  if (!date) return ''
  
  const rawStr = typeof date === 'string' && !date.endsWith('Z') && !date.includes('+')
    ? date + 'Z' 
    : date
  const d = new Date(rawStr)
  if (isNaN(d.getTime())) return ''
  
  const now = new Date()
  const diffMs = now - d
  const diffSeconds = Math.floor(diffMs / 1000)
  const diffMinutes = Math.floor(diffSeconds / 60)
  const diffHours = Math.floor(diffMinutes / 60)
  const diffDays = Math.floor(diffHours / 24)
  
  if (diffSeconds < 60) {
    return 'Только что'
  }
  if (diffMinutes < 60) {
    return `${diffMinutes} мин. назад`
  }
  if (diffHours < 24) {
    return `${diffHours} ч. назад`
  }
  
  const timeStr = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  if (diffDays === 1) {
    return `Вчера в ${timeStr}`
  }
  if (diffDays < 7) {
    return `${diffDays} дн. назад`
  }
  
  const isSameYear = d.getFullYear() === now.getFullYear()
  const dateStr = d.toLocaleDateString('ru-RU', {
    day: 'numeric',
    month: 'short',
    ...(isSameYear ? {} : { year: 'numeric' })
  })
  return `${dateStr} в ${timeStr}`
}

/**
 * Truncate text with ellipsis
 * @param {string} text - Text to truncate
 * @param {number} maxLength - Maximum length
 * @returns {string} Truncated text
 */
export function truncateText(text, maxLength = 50) {
  if (!text || text.length <= maxLength) return text
  return text.substring(0, maxLength - 3) + '...'
}

/**
 * Split artist string into individual artists
 * Handles common separators: &, ,, +, x, and, with, feat., ft., featuring
 * 
 * Examples:
 *   "Excision & Downlink" -> ["Excision", "Downlink"]
 *   "Drake, Future" -> ["Drake", "Future"]
 *   "Artist feat. Other" -> ["Artist", "Other"]
 *   "A x B x C" -> ["A", "B", "C"]
 * 
 * @param {string} artistString - Artist string to split
 * @returns {Array<string>} Array of individual artist names
 */
export function splitArtists(artistString) {
  if (!artistString) return []
  
  // Normalize unicode characters
  let str = artistString
    .replace(/'/g, "'")
    .replace(/"/g, '"')
    .replace(/–/g, '-')
    .replace(/—/g, '-')
  
  // Split by common separators (order matters - more specific first)
  // Pattern: feat., ft., featuring, and, with, x, &, +, ,
  const separatorPattern = /\s*(?:,\s*|\s+&\s+|\s+\+\s+|\s+x\s+|\s+and\s+|\s+with\s+|\s+feat\.?\s+|\s+ft\.?\s+|\s+featuring\s+)/gi
  
  const parts = str.split(separatorPattern)
  
  // Clean up each part
  const artists = parts
    .map(part => part.trim())
    .filter(part => part.length > 0)
  
  // Remove duplicates while preserving order
  const seen = new Set()
  const unique = []
  for (const artist of artists) {
    const lower = artist.toLowerCase()
    if (!seen.has(lower)) {
      seen.add(lower)
      unique.push(artist)
    }
  }
  
  return unique
}

/**
 * Check if artist string contains multiple artists
 * @param {string} artistString - Artist string to check
 * @returns {boolean} True if contains multiple artists
 */
export function hasMultipleArtists(artistString) {
  if (!artistString) return false
  return splitArtists(artistString).length > 1
}

/**
 * Extract featured/remix/prod artists from track title
 * 
 * Examples:
 *   "Sleepless (Loadstar Remix)" -> ["Loadstar"]
 *   "Track feat. Artist1 & Artist2" -> ["Artist1", "Artist2"]
 *   "Song (Prod. Producer)" -> ["Producer"]
 *   "Battle vs. Other" -> ["Other"]
 * 
 * @param {string} title - Track title
 * @returns {Array<string>} Array of extracted artist names
 */
export function extractFeaturedArtists(title) {
  if (!title) return []
  
  const artists = []
  
  // Pattern for remix: "(Artist Remix)" or "(Artist's Remix)" or "[Artist Remix]"
  const remixPatterns = [
    /[\(\[]([^\)\]]+?)(?:'s)?\s+(?:Remix|Rmx|Mix|Edit|Bootleg|Rework|Flip|VIP)[\)\]]/gi,
    /\(Remix\s+by\s+([^\)]+)\)/gi,
    /\[Remix\s+by\s+([^\]]+)\]/gi,
  ]
  for (const pattern of remixPatterns) {
    let match
    while ((match = pattern.exec(title)) !== null) {
      const remixArtist = match[1].trim()
      if (remixArtist && remixArtist.length > 1) {
        // Split by common separators (& , x and) to handle "Seven Lions & Dimibo Remix"
        const remixArtists = remixArtist.split(/\s*(?:&|,|\band\b|\bx\b)\s*/i)
        for (const ra of remixArtists) {
          const cleaned = ra.trim()
          if (cleaned && cleaned.length > 1) {
            artists.push(cleaned)
          }
        }
      }
    }
  }
  
  // Pattern for feat.: "feat. Artist" or "ft. Artist" - outside parentheses
  const featMatch = title.match(/(?:feat\.?|ft\.?|featuring)\s+([^\(\)\[\]]+?)(?:\s*[\(\[]|$)/i)
  if (featMatch) {
    const featPart = featMatch[1].trim()
    // Split by common separators (& , x and) to handle multiple featured artists
    const featArtists = featPart.split(/\s*(?:&|,|\band\b|\bx\b)\s*/i)
    for (const fa of featArtists) {
      const cleaned = fa.trim()
      if (cleaned && cleaned.length > 1) {
        artists.push(cleaned)
      }
    }
  }
  
  // Pattern for feat. inside parentheses: "(Artist1 feat. Artist2)" or "(feat. Artist)"
  // This handles mashups like "Track (excision feat. black kray)"
  const parenFeatPatterns = [
    // "(Artist1 feat. Artist2)" - extract both parts
    /[\(\[]([^\)\]]+?)\s+(?:feat\.?|ft\.?|featuring)\s+([^\)\]]+)[\)\]]/gi,
    // "(feat. Artist)" - only extract featured artist
    /[\(\[](?:feat\.?|ft\.?|featuring)\s+([^\)\]]+)[\)\]]/gi,
  ]
  for (const pattern of parenFeatPatterns) {
    let match
    while ((match = pattern.exec(title)) !== null) {
      // Handle both capture groups if present
      for (let i = 1; i < match.length; i++) {
        if (match[i]) {
          const part = match[i].trim()
          if (part && part.length > 1) {
            // Split by common separators
            const subArtists = part.split(/\s*(?:&|,|\band\b|\bx\b)\s*/i)
            for (const sa of subArtists) {
              const cleaned = sa.trim()
              if (cleaned && cleaned.length > 1) {
                artists.push(cleaned)
              }
            }
          }
        }
      }
    }
  }
  
  // Pattern for prod: "prod. Producer" or "(Prod. by Producer)"
  const prodPatterns = [
    /(?:prod\.?|produced\s+by)\s+([^\(\)\[\]]+?)(?:\s*[\(\[]|$)/gi,
    /[\(\[](?:prod\.?|produced\s+by)\s+([^\)\]]+)[\)\]]/gi,
  ]
  for (const pattern of prodPatterns) {
    let match
    while ((match = pattern.exec(title)) !== null) {
      const prodPart = match[1].trim()
      if (prodPart && prodPart.length > 1) {
        // Split by common separators (& , x and) to handle multiple producers
        const prodArtists = prodPart.split(/\s*(?:&|,|\band\b|\bx\b)\s*/i)
        for (const pa of prodArtists) {
          const cleaned = pa.trim()
          if (cleaned && cleaned.length > 1) {
            artists.push(cleaned)
          }
        }
      }
    }
  }
  
  // Pattern for vs: "vs. Artist" or "vs Artist"
  const vsMatch = title.match(/\bvs\.?\s+([^\(\)\[\]]+?)(?:\s*[\(\[]|$)/i)
  if (vsMatch) {
    const vsPart = vsMatch[1].trim()
    if (vsPart && vsPart.length > 1) {
      // Split by common separators (& , x and) to handle multiple artists
      const vsArtists = vsPart.split(/\s*(?:&|,|\band\b|\bx\b)\s*/i)
      for (const va of vsArtists) {
        const cleaned = va.trim()
        if (cleaned && cleaned.length > 1) {
          artists.push(cleaned)
        }
      }
    }
  }
  
  // Remove duplicates
  const seen = new Set()
  const unique = []
  for (const a of artists) {
    const lower = a.toLowerCase()
    if (!seen.has(lower)) {
      seen.add(lower)
      unique.push(a)
    }
  }
  
  return unique
}

/**
 * Get all artists from track (from artist field + extracted from title + extracted from filename)
 * 
 * @param {string} artistString - Artist field value
 * @param {string} title - Track title (optional)
 * @param {string} fileName - File name (optional, used for tracks without metadata)
 * @returns {Array<string>} Array of all unique artist names
 */
export function getAllTrackArtists(artistString, title = null, fileName = null) {
  const fromArtist = splitArtists(artistString)
  const fromTitle = title ? extractFeaturedArtists(title) : []
  
  // For tracks without artist metadata, extract from filename
  let fromFileName = []
  if (!artistString && fileName) {
    fromFileName = extractAllArtistsFromFilename(fileName)
  }
  
  // Combine and deduplicate
  const seen = new Set()
  const unique = []
  
  for (const rawArtist of [...fromArtist, ...fromTitle, ...fromFileName]) {
    if (!rawArtist || typeof rawArtist !== 'string') continue
    const cleaned = rawArtist
      .replace(/\s*\(\.(?:mp3|flac|wav|ogg|m4a|aac|opus)\)/gi, '')
      .replace(/\.(?:mp3|flac|wav|ogg|m4a|aac|opus)$/gi, '')
      .trim()
    if (!cleaned) continue
    const lower = cleaned.toLowerCase()
    if (!seen.has(lower)) {
      seen.add(lower)
      unique.push(cleaned)
    }
  }
  
  return unique
}

/**
 * Extract all artists from filename (main artist + featured artists)
 * Patterns:
 *   "Artist - Title.mp3" -> ["Artist"]
 *   "Artist - Title (feat. Other).mp3" -> ["Artist", "Other"]
 *   "ganjamonsta - Track (excision feat. black kray).mp3" -> ["ganjamonsta", "excision", "black kray"]
 * @param {string} fileName - Filename
 * @returns {Array<string>} Array of extracted artist names
 */
function extractAllArtistsFromFilename(fileName) {
  if (!fileName) return []
  
  const artists = []
  
  // Remove extension
  const name = fileName.replace(/\.(mp3|flac|wav|ogg|m4a|aac|opus)$/i, '')
  
  // Check for "Artist - Title" pattern
  if (name.includes(' - ')) {
    const parts = name.split(' - ', 2)
    const artistPart = parts[0].trim()
    const titlePart = parts[1] || ''
    
    // Split main artist by common separators
    if (artistPart && artistPart.length > 1) {
      const mainArtists = artistPart.split(/\s*(?:,|&|\+|\band\b|\bx\b)\s*/i)
      for (const ma of mainArtists) {
        const cleaned = ma.trim()
        if (cleaned && cleaned.length > 1) {
          artists.push(cleaned)
        }
      }
    }
    
    // Extract featured artists from title part
    const fromTitle = extractFeaturedArtists(titlePart)
    artists.push(...fromTitle)
  } else {
    // No "Artist - Title" format, try to extract from the name itself
    const fromName = extractFeaturedArtists(name)
    artists.push(...fromName)
  }
  
  // Deduplicate
  const seen = new Set()
  const unique = []
  for (const a of artists) {
    const lower = a.toLowerCase()
    if (!seen.has(lower)) {
      seen.add(lower)
      unique.push(a)
    }
  }
  
  return unique
}

/**
 * Get display title for a track (for MediaSession, notifications, etc.)
 * @param {Object} track - Track object with title property
 * @returns {string} Display title
 */
export function getDisplayTitle(track) {
  if (!track) return ''
  return track.title || track.name || 'Unknown Title'
}

/**
 * Extract artist from filename pattern "Artist - Title.ext"
 * @param {string} fileName - Filename
 * @returns {string|null} Extracted artist or null
 */
function extractArtistFromFilename(fileName) {
  if (!fileName) return null
  
  // Remove extension
  const name = fileName.replace(/\.(mp3|flac|wav|ogg|m4a|aac|opus)$/i, '')
  
  // Check for "Artist - Title" pattern
  if (name.includes(' - ')) {
    const parts = name.split(' - ')
    const artist = parts[0].trim()
    if (artist && artist.length > 1) {
      return artist
    }
  }
  
  return null
}

/**
 * Get display artist for a track (for MediaSession, notifications, etc.)
 * Falls back to extracting artist from filename if no metadata
 * @param {Object} track - Track object with artist property
 * @returns {string} Display artist
 */
export function getDisplayArtist(track) {
  if (!track) return ''
  
  // 1. Use artist metadata if available
  if (track.artist) return track.artist
  
  // 2. Try to extract from filename (for tracks without metadata)
  if (track.file_name) {
    const extracted = extractArtistFromFilename(track.file_name)
    if (extracted) return extracted
  }
  
  return 'Unknown Artist'
}

/**
 * Cover image size presets for different use cases.
 * Deezer provides: 56x56 (small), 120x120, 250x250 (medium), 500x500 (big), 1000x1000 (xl)
 */
export const CoverSize = {
  SMALL: 'small',     // 250x250 - for tiny thumbnails, list rows
  MEDIUM: 'medium',   // 500x500 - for track lists, playlist grids, feed cards
  LARGE: 'large',     // 1000x1000 - for album/playlist detail headers
  XL: 'xl'            // 1000x1000 - for full player, high-res displays, desktop sidebar
}

/**
 * Get optimized cover URL for the specified size.
 * Converts Deezer and Last.fm cover URLs to appropriate resolution.
 * 
 * Deezer URL format: https://e-cdns-images.dzcdn.net/images/cover/{hash}/{size}x{size}-000000-80-0-0.jpg
 * Last.fm URL format: https://lastfm.freetls.fastly.net/i/u/{size}/{hash}.{ext}
 * 
 * @param {string|null} url - Original cover URL
 * @param {string} size - Desired size from CoverSize enum
 * @returns {string|null} Optimized cover URL or original if not recognized
 */
export function getCoverUrl(url, size = CoverSize.MEDIUM) {
  if (!url) return null

  // If already proxied, avoid double proxying
  if (url.startsWith('/api/images/proxy')) return url

  // Map size presets to Deezer dimensions
  const sizeMap = {
    [CoverSize.SMALL]: '250x250',   // 250x250 for crispness on Retina/HiDPI screens
    [CoverSize.MEDIUM]: '500x500',  // 500x500 for cards, grids, desktop feeds
    [CoverSize.LARGE]: '1000x1000', // 1000x1000 for album/playlist detail headers
    [CoverSize.XL]: '1000x1000'     // 1000x1000 for full player and sidebar
  }

  const targetSize = sizeMap[size] || sizeMap[CoverSize.MEDIUM]

  let targetUrl = url

  // Check if this is a Deezer cover or artist image URL
  if (targetUrl.includes('dzcdn.net/images/')) {
    // Replace any size pattern (e.g., 1000x1000, 500x500, etc.) with target size
    targetUrl = targetUrl.replace(/\/\d+x\d+(-|$)/, `/${targetSize}$1`)
  } else if (targetUrl.includes('lastfm') && targetUrl.includes('/i/u/')) {
    // Check if this is a Last.fm image URL (e.g., /i/u/300x300/, /i/u/174s/, /i/u/64s/)
    const lastfmSizeMap = {
      [CoverSize.SMALL]: '300x300',
      [CoverSize.MEDIUM]: '770x0',
      [CoverSize.LARGE]: '770x0',
      [CoverSize.XL]: '770x0'
    }
    const targetLastfm = lastfmSizeMap[size] || '770x0'
    targetUrl = targetUrl.replace(/\/i\/u\/([^\/]+)\//, `/i/u/${targetLastfm}/`)
  }

  // Proxy external HTTP/HTTPS images (e.g., SoundCloud, Spotify, Deezer, YouTube CDNs)
  // through the backend proxy so users in Russia without VPN can view all artwork seamlessly
  if (targetUrl.startsWith('http://') || targetUrl.startsWith('https://')) {
    return `/api/images/proxy?url=${encodeURIComponent(targetUrl)}`
  }

  return targetUrl
}

/**
 * Get srcset for responsive cover images.
 * Provides 1x, 2x variants for different device pixel ratios.
 * 
 * @param {string|null} url - Original cover URL
 * @param {string} baseSize - Base size from CoverSize enum
 * @returns {string|null} srcset string or null
 */
export function getCoverSrcSet(url, baseSize = CoverSize.MEDIUM) {
  if (!url || !url.includes('dzcdn.net/images/')) return null
  
  // Define srcset pairs: [size for 1x, size for 2x]
  const srcsetMap = {
    [CoverSize.SMALL]: ['250x250', '500x500'],
    [CoverSize.MEDIUM]: ['500x500', '1000x1000'],
    [CoverSize.LARGE]: ['1000x1000', '1000x1000'],
    [CoverSize.XL]: ['1000x1000', '1000x1000']  // XL is max
  }
  
  const [size1x, size2x] = srcsetMap[baseSize] || srcsetMap[CoverSize.MEDIUM]
  
  const url1x = url.replace(/\/\d+x\d+(-|$)/, `/${size1x}$1`)
  const url2x = url.replace(/\/\d+x\d+(-|$)/, `/${size2x}$1`)
  
  return `${url1x} 1x, ${url2x} 2x`
}

/**
 * Склонение существительных по числительным для русского языка
 * @param {number} count - Число
 * @param {string} one - Форма для 1 (например: "трек")
 * @param {string} few - Форма для 2-4 (например: "трека")
 * @param {string} many - Форма для 5-0 и 11-19 (например: "треков")
 * @returns {string} Правильная форма слова
 */
export function pluralize(count, one, few, many) {
  const n = Math.abs(Number(count) || 0) % 100
  const n1 = n % 10
  if (n > 10 && n < 20) return many
  if (n1 > 1 && n1 < 5) return few
  if (n1 === 1) return one
  return many
}

/**
 * Русское склонение существительных (принимает 3 формы массивом или 3 аргумента)
 * @param {number} count
 * @param {string|string[]} oneOrForms
 * @param {string} [few]
 * @param {string} [many]
 * @returns {string}
 */
export function pluralizeRu(count, oneOrForms, few, many) {
  const forms = Array.isArray(oneOrForms) ? oneOrForms : [oneOrForms, few, many]
  return pluralize(count, forms[0], forms[1], forms[2])
}

/**
 * Форматирование числа с пробелом разрядов (4 267)
 * @param {number} count
 * @returns {string}
 */
export function formatCountRu(count) {
  return Math.max(0, Math.floor(Number(count) || 0)).toLocaleString('ru-RU')
}

/**
 * Форматирование количества треков с правильным склонением
 * Пример: "1 трек", "2 трека", "5 треков", "21 трек"
 * @param {number} count - Количество треков
 * @returns {string} "X трек" / "X трека" / "X треков"
 */
export function formatTrackCount(count) {
  const num = Number(count) || 0
  return `${formatCountRu(num)} ${pluralize(num, 'трек', 'трека', 'треков')}`
}
