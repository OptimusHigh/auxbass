<template>
  <div
    class="playlist-card"
    @click="handleClick"
    @contextmenu.prevent="$emit('contextmenu', $event)"
    @touchstart="handleTouchStart"
    @touchmove="handleTouchMove"
    @touchend="handleTouchEnd"
    @touchcancel="handleTouchEnd"
  >
    <div class="playlist-cover">
      <!-- Special cover for Liked Songs -->
      <div v-if="playlist.id === 'liked' || playlist.is_liked" class="liked-cover">
        <Heart :size="40" fill="currentColor" />
      </div>
      <div
        v-else-if="playlist.covers?.length"
        class="cover-grid"
        :class="{ 'single-cover': playlist.covers.length === 1 }"
      >
        <img
          v-for="(cover, i) in playlist.covers.slice(0, 4)"
          :key="`${i}-${cover}`"
          :src="getCoverUrl(cover, playlist.covers.length === 1 ? CoverSize.MEDIUM : CoverSize.SMALL)"
          loading="lazy"
          alt=""
        />
      </div>
      <div v-else class="cover-placeholder">
        <Music :size="30" :stroke-width="1.6" />
      </div>

      <!-- Floating Play/Pause button -->
      <button
        type="button"
        class="play-btn"
        :class="{ 'is-playing': isPlaying }"
        @click.stop="handlePlay"
        :title="isPlaying ? 'Пауза' : 'Слушать'"
        :aria-label="isPlaying ? 'Пауза' : 'Слушать'"
      >
        <Pause v-if="isPlaying" :size="18" fill="currentColor" />
        <Play v-else :size="18" fill="currentColor" />
      </button>
    </div>

    <div class="playlist-info">
      <div class="playlist-name" :title="playlist.name">{{ playlist.name }}</div>
      <div class="playlist-meta">
        <span class="playlist-count">{{ formattedTrackCount }}</span>
        <template v-if="subtitleAuthor">
          <span class="meta-dot">·</span>
          <span class="playlist-author">{{ subtitleAuthor }}</span>
        </template>
        <span v-if="playlist.is_public" class="public-badge" title="Публичный плейлист">
          <Globe :size="11" />
        </span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { Music, Globe, Play, Pause, Heart } from 'lucide-vue-next'
import { getCoverUrl, CoverSize, formatTrackCount, triggerHaptic, suppressNextClick, suppressNextContextMenu } from '@/utils'
import { usePlayerStore } from '@/stores/player'
import { computed } from 'vue'

const playerStore = usePlayerStore()

const props = defineProps({
  playlist: {
    type: Object,
    required: true
  }
})

const emit = defineEmits(['click', 'play', 'contextmenu'])

const formattedTrackCount = computed(() => formatTrackCount(props.playlist?.track_count || 0))

const subtitleAuthor = computed(() => {
  if (props.playlist?.is_liked || props.playlist?.id === 'liked') return ''
  if (!props.playlist?.is_owner && props.playlist?.owner_name) {
    return props.playlist.owner_name
  }
  if (props.playlist?.is_subscribed) {
    return 'Добавлен'
  }
  return ''
})

const isPlaying = computed(() => {
  if (!playerStore.isPlaying) return false
  const playlistId = props.playlist?.id
  if (!playlistId) return false
  if (playlistId === 'liked' || props.playlist.is_liked) {
    const ctx = playerStore.playbackContext || playerStore.lazyShuffleContext
    return ctx?.type === 'liked' || ctx?.type === 'library'
  }
  if (playerStore.currentPlaylistId === Number(playlistId)) return true
  const ctx = playerStore.playbackContext || playerStore.lazyShuffleContext
  if (ctx?.type === 'playlist' && String(ctx.id) === String(playlistId)) return true
  return false
})

const handlePlay = () => {
  if (isPlaying.value) {
    playerStore.togglePlay()
  } else {
    emit('play', props.playlist)
  }
}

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
        triggerHaptic()
        suppressNextClick()
        suppressNextContextMenu()
        emit('contextmenu', e)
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
  emit('click', props.playlist)
}
</script>

<style scoped>
.playlist-card {
  box-sizing: border-box;
  cursor: pointer;
  min-width: 0;
  display: flex;
  flex-direction: column;
  padding: 12px;
  border-radius: 12px;
  background: var(--c-bg-1, #121513);
  border: 1px solid rgba(255, 255, 255, 0.05);
  transition:
    background-color 0.16s ease,
    border-color 0.16s ease,
    transform 0.12s ease;
  user-select: none;
}

.playlist-card:hover {
  background: var(--c-bg-2, #181C19);
  border-color: rgba(34, 197, 94, 0.35);
}

.playlist-card:active {
  transform: scale(0.985);
}

.playlist-card .playlist-cover {
  box-sizing: border-box;
  width: 100%;
  height: auto;
  aspect-ratio: 1 / 1;
  background: var(--c-bg-0, #0B0D0C);
  border-radius: 8px;
  overflow: hidden;
  margin-bottom: 10px;
  position: relative;
  flex-shrink: 0;
  box-shadow: none;
  border: none;
}

.cover-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  grid-template-rows: 1fr 1fr;
  width: 100%;
  height: 100%;
}

.cover-grid.single-cover {
  display: block;
}

.cover-grid img {
  display: block;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
  object-fit: cover;
}

.cover-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  background: linear-gradient(145deg, #1B201D 0%, #111412 100%);
  color: rgba(134, 168, 146, 0.45);
}

.playlist-info {
  min-width: 0;
}

.playlist-name {
  font-weight: 600;
  font-size: 14px;
  line-height: 18px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-bottom: 4px;
  color: var(--c-text-1, #F3F5F4);
}

.playlist-meta {
  font-size: 12px;
  line-height: 16px;
  color: var(--c-text-2, #A3ACA7);
  font-variant-numeric: tabular-nums;
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
}

.playlist-count {
  flex-shrink: 0;
}

.meta-dot {
  opacity: 0.6;
  flex-shrink: 0;
}

.playlist-author {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.public-badge {
  display: inline-flex;
  align-items: center;
  color: var(--c-text-3, #6E7872);
  flex-shrink: 0;
  margin-left: auto;
}

.play-btn {
  position: absolute;
  right: 8px;
  bottom: 8px;
  width: 40px;
  height: 40px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-accent, #22C55E);
  border: none;
  color: var(--c-accent-text, #041208);
  cursor: pointer;
  opacity: 0;
  transform: translateY(6px);
  transition:
    opacity 0.18s ease,
    transform 0.18s ease,
    background-color 0.15s ease,
    box-shadow 0.15s ease;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 2;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.55);
}

.playlist-card:hover .play-btn,
.playlist-card:focus-within .play-btn,
.play-btn.is-playing {
  opacity: 1;
  transform: translateY(0);
}

.play-btn:hover {
  background: var(--c-accent-light, #00E676);
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.65);
}

.play-btn:active {
  transform: scale(0.94);
  background: var(--c-accent-dark, #16A34A);
}

.play-btn svg.lucide-play {
  margin-left: 2px;
}

/* Hide non-playing play button on mobile touch devices */
@media (max-width: 768px) {
  .play-btn:not(.is-playing) {
    display: none;
  }
}

/* Liked songs cover styling */
.playlist-card .liked-cover {
  width: 100%;
  height: 100%;
  border-radius: 0;
  background: linear-gradient(135deg, #166534 0%, #064E3B 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  box-shadow: none;
  transition: filter 0.2s ease;
}

.playlist-card:hover .liked-cover {
  filter: brightness(1.06);
}
</style>
