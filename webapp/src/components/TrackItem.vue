<template>
  <div 
    class="track-item" 
    :class="{ 
      playing: isPlaying, 
      paused: isPlaying && isActive === false,
      compact: compact, 
      unavailable: track.is_unavailable, 
      disliked: track.is_disliked,
      'with-add': showAddToLibrary
    }" 
    @click="handleClick"
    @contextmenu.prevent="$emit('menu', $event)"
    @touchstart="handleTouchStart"
    @touchmove="handleTouchMove"
    @touchend="handleTouchEnd"
    @touchcancel="handleTouchEnd"
  >
    <!-- Col 1: # / Active Equalizer -->
    <div class="track-index-col">
      <div v-if="isPlaying" class="playing-indicator" :class="{ paused: isActive === false }" aria-label="Играет">
        <div class="bar"></div>
        <div class="bar"></div>
        <div class="bar"></div>
      </div>
      <span v-else-if="trackNumber !== null && trackNumber !== undefined" class="track-number">{{ trackNumber }}</span>
      <span v-else class="track-number track-bullet">•</span>
    </div>

    <!-- Col 2: Cover + Title / Artist -->
    <div class="track-main-col">
      <div v-if="!hideCover" ref="coverElRef" class="track-cover" :style="coverStyle">
        <img 
          v-if="resolvedSrc && !track.is_unavailable && !imageError && !isCoverError" 
          :src="resolvedSrc" 
          alt=""
          class="cover-image"
          @error="imageError = true"
        />
        <span v-else class="cover-text">{{ track.is_unavailable ? '' : coverInitials }}<X v-if="track.is_unavailable" :size="15" /></span>

        <!-- Unavailable overlay -->
        <div v-if="track.is_unavailable" class="unavailable-overlay">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor">
            <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"/>
          </svg>
        </div>
      </div>

      <!-- Mini cover bar for hideCover mode (e.g. AlbumDetailView) -->
      <div v-else class="track-cover-mini" :style="coverStyle"></div>

      <div class="track-info">
        <div class="track-title">{{ getDisplayTitle(track) }}</div>
        <div class="track-meta">
          <span v-if="track.is_disliked" class="disliked-badge" title="Не нравится"><ThumbsDown :size="11" /> Не нравится</span>
          <span v-if="!hideArtist" class="track-artist">{{ getDisplayArtist(track) }}</span>
        </div>
      </div>
    </div>

    <!-- Col 3: Album / Tag -->
    <div class="track-album-col">
      <span v-if="albumName" class="track-album-text" :title="albumName">{{ albumName }}</span>
      <span
        v-if="firstTag && !compact"
        class="track-tag-badge"
        @click.stop="handleTagClick(firstTag)"
        :title="`Искать по тегу #${firstTag}`"
      >#{{ firstTag }}</span>
      <span v-if="!albumName && !(firstTag && !compact)" class="col-empty">—</span>
    </div>

    <!-- Col 4: Play Count -->
    <div class="track-plays-col">
      <span v-if="track.play_count > 0" class="play-count">{{ formatPlays(track.play_count) }}</span>
      <span v-else class="col-empty">—</span>
    </div>

    <!-- Col 5: Duration (or HD Download) -->
    <div class="track-duration-col">
      <template v-if="isHdFormat && !track.streamable_id && !track.is_unavailable">
        <span class="hd-badge-mini" :title="`Lossless (${fileSizeMB} MB) — только скачивание`">HD</span>
        <button
          class="track-download"
          @click.stop="$emit('download')"
          :title="`Скачать HD версию (${fileSizeMB} MB)`"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
            <path d="M19 9h-4V3H9v6H5l7 7 7-7zM5 18v2h14v-2H5z"/>
          </svg>
        </button>
      </template>
      <div v-else class="track-duration" :class="{ 'is-mix': isMix }">
        <Disc3 v-if="isMix" :size="12" class="mix-icon" title="Микс" />
        <span>{{ formatDuration(track.duration) }}</span>
      </div>
    </div>

    <!-- Col 6: Like -->
    <div class="track-like-col">
      <button 
        class="track-like" 
        :class="{ liked: isLiked }" 
        @click.stop="handleLikeClick"
        :title="isLiked ? 'Убрать из любимых' : 'Добавить в любимые'"
        aria-label="Нравится"
      >
        <svg v-if="isLiked" width="17" height="17" viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
        </svg>
        <svg v-else width="17" height="17" viewBox="0 0 24 24" fill="currentColor">
          <path d="M16.5 3c-1.74 0-3.41.81-4.5 2.09C10.91 3.81 9.24 3 7.5 3 4.42 3 2 5.42 2 8.5c0 3.78 3.4 6.86 8.55 11.54L12 21.35l1.45-1.32C18.6 15.36 22 12.28 22 8.5 22 5.42 19.58 3 16.5 3zm-4.4 15.55l-.1.1-.1-.1C7.14 14.24 4 11.39 4 8.5 4 6.5 5.5 5 7.5 5c1.54 0 3.04.99 3.57 2.36h1.87C13.46 5.99 14.96 5 16.5 5c2 0 3.5 1.5 3.5 3.5 0 2.89-3.14 5.74-7.9 10.05z"/>
        </svg>
      </button>
    </div>

    <!-- Col 7 (optional): Add to library for global tracks -->
    <div v-if="showAddToLibrary" class="track-add-col">
      <button 
        v-if="!inLibrary" 
        class="track-add-library" 
        @click.stop="$emit('addToLibrary')"
        title="Добавить в библиотеку"
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
          <path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"/>
        </svg>
      </button>
      <span v-else class="in-library-badge" title="В библиотеке">
        <Check :size="15" />
      </span>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { formatDuration, getTrackCoverStyle, getTrackInitials, getDisplayTitle, getDisplayArtist, getCoverUrl, CoverSize, triggerHaptic, suppressNextClick, suppressNextContextMenu } from '@/utils'
import { useLazyCover } from '@/composables/useCoverLoader'
import { X, Check, ThumbsDown, Disc3 } from 'lucide-vue-next'

const props = defineProps({
  track: {
    type: Object,
    required: true
  },
  isPlaying: {
    type: Boolean,
    default: false
  },
  isActive: {
    type: Boolean,
    default: undefined
  },
  isLiked: {
    type: Boolean,
    default: false
  },
  compact: {
    type: Boolean,
    default: false
  },
  trackNumber: {
    type: [Number, String],
    default: null
  },
  hideCover: {
    type: Boolean,
    default: false
  },
  hideArtist: {
    type: Boolean,
    default: false
  },
  showAlbum: {
    type: Boolean,
    default: false
  },
  showAddToLibrary: {
    type: Boolean,
    default: false
  },
  inLibrary: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['click', 'menu', 'like', 'addToLibrary', 'download', 'hdNotice'])

const isMix = computed(() => {
  const d = props.track?.duration
  return Boolean(d && d >= 900)
})

const router = useRouter()
const imageError = ref(false)
const coverElRef = ref(null)

const targetCoverUrl = computed(() => {
  if (props.hideCover || props.track?.is_unavailable || !props.track?.cover_url) {
    return null
  }
  return getCoverUrl(props.track.cover_url, CoverSize.SMALL)
})

const { resolvedSrc, isError: isCoverError } = useLazyCover(coverElRef, targetCoverUrl)

watch(() => [props.track?.id, props.track?.cover_url], () => {
  imageError.value = false
})

// Long-press handling for mobile touch
let longPressTimer = null
let touchMoved = false
let touchStartX = 0
let touchStartY = 0
let isLongPressTriggered = false

const handleTouchStart = (e) => {
  touchMoved = false
  isLongPressTriggered = false
  if (e.touches.length === 1) {
    touchStartX = e.touches[0].clientX
    touchStartY = e.touches[0].clientY
    longPressTimer = setTimeout(() => {
      if (!touchMoved) {
        isLongPressTriggered = true
        window.getSelection?.()?.removeAllRanges?.()
        triggerHaptic()
        suppressNextClick()
        suppressNextContextMenu()
        emit('menu', e)
      }
    }, 450)
  }
}

const handleTouchMove = (e) => {
  if (e.touches.length === 1) {
    const dx = Math.abs(e.touches[0].clientX - touchStartX)
    const dy = Math.abs(e.touches[0].clientY - touchStartY)
    if (dx > 10 || dy > 10) {
      touchMoved = true
      clearTimeout(longPressTimer)
    }
  }
}

const handleTouchEnd = () => {
  clearTimeout(longPressTimer)
}

const handleClick = (e) => {
  if (isLongPressTriggered) {
    isLongPressTriggered = false
    e?.preventDefault?.()
    e?.stopPropagation?.()
    return
  }
  
  if (props.track.is_unavailable) {
    // Don't play unavailable tracks, just emit for potential action
    emit('menu', e)
    return
  }
  
  emit('click')
}

const coverStyle = computed(() => getTrackCoverStyle(props.track))

const coverInitials = computed(() => getTrackInitials(props.track))

// HD MIME types that cannot be streamed directly (lossless formats)
const HD_MIME_TYPES = [
  'audio/flac', 'audio/x-flac',           // FLAC
  'audio/wav', 'audio/x-wav',             // WAV
  'audio/aiff', 'audio/x-aiff',           // AIFF
  'audio/x-m4a', 'audio/mp4',             // M4A (ALAC)
  'audio/alac', 'audio/x-alac'            // ALAC
]

// Check if track is HD format (FLAC, WAV, M4A/ALAC, etc.)
const isHdFormat = computed(() => {
  if (!props.track?.mime_type) return false
  return HD_MIME_TYPES.includes(props.track.mime_type.toLowerCase())
})

// Check if track is not streamable (HD or too large >20MB)
const isNotStreamable = computed(() => {
  // HD format
  if (isHdFormat.value) return true
  // Too large
  if (props.track?.file_size && props.track.file_size > 20 * 1024 * 1024) return true
  // Explicitly marked as not streamable
  if (props.track?.is_streamable === false) return true
  return false
})

// Check if file is too large for streaming (>20MB) - legacy, now uses isNotStreamable
const isLargeFile = computed(() => {
  return isNotStreamable.value
})

const fileSizeMB = computed(() => {
  if (!props.track?.file_size) return 0
  return (props.track.file_size / (1024 * 1024)).toFixed(1)
})

const albumName = computed(() => {
  return props.track?.album?.name || props.track?.album_name || null
})

const firstTag = computed(() => {
  return props.track?.tags?.[0] || null
})

const handleTagClick = (tag) => {
  if (!tag) return
  const cleanTag = tag.replace(/^#/, '')
  router.push({ path: '/search', query: { tag: cleanTag } })
}

const formatPlays = (count) => {
  if (!count) return '—'
  if (count >= 1000000) return `${(count / 1000000).toFixed(1)}M`
  if (count >= 10000) return `${(count / 1000).toFixed(1)}K`
  return Number(count).toLocaleString('ru-RU')
}

const handleLikeClick = () => {
  triggerHaptic('light')
  emit('like')
}
</script>

<style scoped>
/* ═══════════════════════════════════════════════════════════
   🎵 TRACK ITEM - Clean Dark Utility (Strict CSS Grid)
   ═══════════════════════════════════════════════════════════ */

.track-item {
  display: grid;
  grid-template-columns: var(--track-grid-cols);
  align-items: center;
  gap: var(--track-grid-gap, 12px);
  height: 58px;
  padding: 6px var(--track-row-pad-x, 12px);
  margin: 0;
  border-radius: var(--r-sm);
  cursor: pointer;
  transition: background-color 0.14s ease, opacity 0.14s ease;
  background: transparent;
  border: none;
  box-sizing: border-box;
  -webkit-user-select: none;
  user-select: none;
  -webkit-touch-callout: none;
}

.track-item.with-add {
  grid-template-columns: var(--track-grid-cols-with-add);
}

.track-item:hover {
  background: var(--c-bg-2);
}

.track-item:active {
  background: var(--c-bg-3);
}

.track-item.playing {
  background: var(--c-accent-tint);
}

.track-item.playing:hover {
  background: rgba(34, 197, 94, 0.17);
}

.track-item.compact {
  height: 52px;
  padding: 5px 10px;
}

/* ─── Col 1: Track Number / Active Equalizer ─── */
.track-index-col {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-width: 0;
}

.track-number {
  text-align: center;
  color: var(--c-text-3);
  font-size: 13px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.track-bullet {
  opacity: 0.45;
}

.playing-indicator {
  display: flex;
  align-items: flex-end;
  justify-content: center;
  gap: 2.5px;
  height: 15px;
  width: 18px;
}

.playing-indicator .bar {
  width: 3px;
  background: var(--c-accent-light);
  border-radius: 1.5px;
  animation: equalizer 0.75s ease-in-out infinite;
  box-shadow: 0 0 6px var(--c-accent-glow);
  transform-origin: bottom;
}

.playing-indicator .bar:nth-child(1) {
  height: 8px;
  animation-delay: 0s;
}

.playing-indicator .bar:nth-child(2) {
  height: 14px;
  animation-delay: 0.2s;
}

.playing-indicator .bar:nth-child(3) {
  height: 10px;
  animation-delay: 0.38s;
}

.playing-indicator.paused .bar {
  animation-play-state: paused;
  opacity: 0.7;
}

@keyframes equalizer {
  0%, 100% { transform: scaleY(1); }
  50% { transform: scaleY(0.35); }
}

/* ─── Col 2: Cover + Title / Artist ─── */
.track-main-col {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.track-cover {
  width: 42px;
  height: 42px;
  border-radius: var(--r-sm);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  position: relative;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.06);
}

.compact .track-cover {
  width: 38px;
  height: 38px;
}

.cover-image {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cover-text {
  font-size: 14px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.8);
}

.compact .cover-text {
  font-size: 13px;
}

.track-cover-mini {
  width: 4px;
  height: 28px;
  border-radius: 2px;
  flex-shrink: 0;
}

.track-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.track-title {
  font-size: 13.5px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--c-text-1);
  transition: color 0.14s ease;
}

.compact .track-title {
  font-size: 13px;
}

.track-item.playing .track-title {
  color: var(--c-accent-light);
}

.track-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  overflow: hidden;
  max-width: 100%;
}

.track-artist {
  font-size: 12px;
  color: var(--c-text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

.compact .track-artist {
  font-size: 11.5px;
}

/* ─── Col 3: Album / Tag ─── */
.track-album-col {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  overflow: hidden;
}

.track-album-text {
  font-size: 12.5px;
  color: var(--c-text-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

.track-tag-badge {
  display: inline-flex;
  align-items: center;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: var(--r-full);
  background: var(--c-accent-tint);
  border: 1px solid rgba(34, 197, 94, 0.25);
  color: var(--c-accent-light);
  cursor: pointer;
  white-space: nowrap;
  transition: background-color 0.14s ease, border-color 0.14s ease;
  flex-shrink: 0;
}

.track-tag-badge:hover {
  background: rgba(34, 197, 94, 0.22);
  border-color: rgba(34, 197, 94, 0.45);
}

/* ─── Col 4: Play Count ─── */
.track-plays-col {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  min-width: 0;
}

.play-count {
  font-size: 12.5px;
  color: var(--c-text-3);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.col-empty {
  font-size: 12px;
  color: var(--c-text-4);
}

/* ─── Col 5: Duration / HD Download ─── */
.track-duration-col {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 4px;
  min-width: 0;
}

.track-duration {
  font-size: 12.5px;
  font-weight: 500;
  color: var(--c-text-2);
  font-variant-numeric: tabular-nums;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.mix-icon {
  color: var(--c-accent);
  opacity: 0.85;
}

.hd-badge-mini {
  padding: 1px 4px;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.3px;
  background: rgba(245, 158, 11, 0.18);
  border: 1px solid rgba(245, 158, 11, 0.35);
  color: var(--c-warning, #F59E0B);
  border-radius: 3px;
  flex-shrink: 0;
}

.track-download {
  position: relative;
  width: 28px;
  height: 28px;
  background: var(--c-bg-2);
  border: var(--border-subtle);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-warning, #F59E0B);
  cursor: pointer;
  transition: background-color 0.14s ease, color 0.14s ease;
  flex-shrink: 0;
  border-radius: var(--r-sm);
}

.track-download:hover,
.track-download:active {
  background: var(--c-warning, #F59E0B);
  color: #000;
}

/* ─── Col 6: Like Button ─── */
.track-like-col {
  display: flex;
  align-items: center;
  justify-content: center;
}

.track-like {
  position: relative;
  width: 30px;
  height: 30px;
  background: none;
  border: none;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-3);
  cursor: pointer;
  opacity: 0.55;
  transition: background-color 0.14s ease, color 0.14s ease, opacity 0.14s ease;
  flex-shrink: 0;
  border-radius: var(--r-full);
}

.track-item:hover .track-like {
  opacity: 0.85;
}

.track-like:hover,
.track-like:active {
  opacity: 1;
  background: var(--c-bg-3);
  color: var(--c-text-1);
}

.track-like.liked {
  color: var(--c-accent);
  opacity: 1;
}

.track-like.liked svg {
  filter: drop-shadow(0 0 5px var(--c-accent-glow));
  animation: like-pop var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

@keyframes like-pop {
  0% { transform: scale(1); }
  50% { transform: scale(1.24); }
  100% { transform: scale(1); }
}

/* ─── Col 7: Add to Library Button ─── */
.track-add-col {
  display: flex;
  align-items: center;
  justify-content: center;
}

.track-add-library {
  position: relative;
  width: 28px;
  height: 28px;
  background: var(--c-accent);
  border: none;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-accent-text);
  cursor: pointer;
  transition: background-color 0.14s ease, transform 0.1s ease;
  flex-shrink: 0;
  border-radius: var(--r-full);
}

.track-add-library:hover {
  background: var(--c-accent-light);
}

.track-add-library:active {
  transform: scale(0.94);
}

.in-library-badge {
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-accent);
  flex-shrink: 0;
}

.track-item.disliked {
  opacity: 0.5;
}

.track-item.disliked:hover {
  opacity: 0.85;
}

.disliked-badge {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--c-error);
  font-size: 11px;
  font-weight: 500;
  flex-shrink: 0;
}

/* ─── Unavailable Track Styles ─── */
.track-item.unavailable {
  opacity: 0.4;
}

.track-item.unavailable .track-title {
  text-decoration: line-through;
  color: var(--c-text-3);
}

.track-item.unavailable .track-cover {
  filter: grayscale(100%);
}

.unavailable-overlay {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-error);
}

/* ─── Responsive Breakpoints ─── */
@media (max-width: 1040px) {
  .track-item {
    grid-template-columns: 34px minmax(0, 1.5fr) minmax(90px, 0.7fr) 54px 34px;
  }
  .track-item.with-add {
    grid-template-columns: 34px minmax(0, 1.5fr) minmax(90px, 0.7fr) 54px 34px 34px;
  }
  .track-plays-col {
    display: none;
  }
}

@media (max-width: 767px) {
  .track-item,
  .track-item.with-add {
    display: flex;
    align-items: center;
    gap: 10px;
    height: 60px;
    padding: 8px 10px;
  }

  .track-index-col,
  .track-album-col,
  .track-plays-col {
    display: none;
  }

  .track-main-col {
    flex: 1;
    min-width: 0;
  }

  .track-duration-col {
    flex-shrink: 0;
  }

  .track-like-col {
    flex-shrink: 0;
  }

  .track-like::after,
  .track-download::after,
  .track-add-library::after {
    content: '';
    position: absolute;
    inset: -6px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .track-item,
  .track-title,
  .track-tag-badge,
  .track-download,
  .track-like,
  .track-add-library {
    transition-duration: 0.01ms !important;
  }

  .playing-indicator .bar,
  .track-like.liked svg {
    animation: none !important;
  }
}
</style>
