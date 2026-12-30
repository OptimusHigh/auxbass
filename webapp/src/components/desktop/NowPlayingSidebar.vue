<template>
  <aside class="now-playing-sidebar">
    <!-- Header -->
    <div class="sidebar-header">
      <span class="header-title">Сейчас играет</span>
      <div class="sidebar-header-actions">
        <button 
          class="now-playing-icon-btn" 
          @click="$emit('expand')"
          title="Открыть полноэкранный плеер"
          aria-label="Открыть полноэкранный плеер"
        >
          <Maximize2 :size="15" />
        </button>
        <button 
          class="now-playing-icon-btn now-playing-close-btn" 
          @click="uiStore.toggleNowPlayingSidebar()"
          title="Скрыть «Сейчас играет» (Ctrl+J)"
          aria-label="Скрыть «Сейчас играет»"
        >
          <PanelRightClose :size="15" />
        </button>
      </div>
    </div>

    <!-- Large Cover Art -->
    <div class="cover-container">
      <div
        class="cover-art"
        :style="coverStyle"
        @click="$emit('expand')"
        @contextmenu.prevent.stop="openCoverMenu($event)"
        title="Открыть плеер (ПКМ — меню обложки)"
      >
        <img 
          v-if="track?.cover_url && !imageError" 
          :src="getCoverUrl(track.cover_url, CoverSize.XL)" 
          alt="Cover" 
          class="cover-image"
          @error="imageError = true"
        />
        <span v-else class="cover-text">{{ coverInitials }}</span>
      </div>
    </div>

    <!-- Track Info (Clean Hierarchy, No Heavy Borders) -->
    <div class="track-info">
      <h2 class="track-title" :title="getDisplayTitle(track)">{{ getDisplayTitle(track) }}</h2>
      
      <!-- Artists (clickable, split into separate links) -->
      <div v-if="parsedArtists.length > 0" class="artists-container">
        <User :size="14" class="artists-icon" />
        <span class="artists-links">
          <template v-for="(artist, index) in parsedArtists" :key="artist">
            <button 
              class="artist-link-inline"
              @click="goToArtistByName(artist)"
              @contextmenu.prevent="openMenu('artist', { name: artist }, 'sidebar', $event)"
            >{{ artist }}</button>
            <span v-if="index < parsedArtists.length - 1" class="artist-separator">, </span>
          </template>
        </span>
      </div>
      <span v-else class="info-text muted">Неизвестный исполнитель</span>

      <!-- Album (clickable) -->
      <button 
        v-if="track?.album?.id || track?.album_id || track?.album?.name || track?.album_name" 
        class="album-pill-link"
        @click="goToAlbum"
        @contextmenu.prevent="openMenu('album', { id: track.album?.id || track.album_id, name: track.album?.name || track.album_name, album_artist: track.artist }, 'sidebar', $event)"
      >
        <Disc3 :size="13" />
        <span>{{ track.album?.name || track.album_name || 'Альбом' }}</span>
      </button>
    </div>

    <!-- Divider -->
    <div class="sidebar-divider"></div>

    <!-- Source Info -->
    <div v-if="track?.uploader || track?.forward_source" class="source-info">
      <h3 class="section-title">Источник</h3>

      <!-- Uploader (clickable) -->
      <button 
        v-if="track?.uploader" 
        class="info-link uploader-link"
        @click="goToUploader"
      >
        <User :size="14" />
        <span>{{ uploaderName }}</span>
      </button>

      <!-- Forward source -->
      <a 
        v-if="track?.forward_source?.forward_from_username" 
        class="info-link forward-link"
        :href="forwardSourceUrl"
        target="_blank"
        rel="noopener noreferrer"
      >
        <MessageSquare :size="14" />
        <span>От: {{ forwardSourceName }}</span>
        <ExternalLink :size="11" class="external-icon" />
      </a>
      <div 
        v-else-if="track?.forward_source?.forward_from_name" 
        class="info-text forward-text"
      >
        <MessageSquare :size="14" />
        <span>От: {{ track.forward_source.forward_from_name }}</span>
      </div>
    </div>

    <!-- Divider -->
    <div v-if="track?.uploader || track?.forward_source" class="sidebar-divider"></div>

    <!-- Stats -->
    <div class="track-stats">
      <div class="stat-item">
        <Play :size="13" fill="currentColor" />
        <span class="tabular-nums">{{ formatPlayCount(track?.play_count || 0) }} {{ pluralPlays(track?.play_count || 0) }}</span>
      </div>
      <div v-if="track?.duration" class="stat-item">
        <Clock :size="13" />
        <span class="tabular-nums">{{ formatDuration(track.duration) }}</span>
      </div>
    </div>

    <!-- Actions -->
    <div class="track-actions">
      <button 
        class="action-btn" 
        :class="{ active: showLyrics }"
        @click="showLyrics = !showLyrics"
        :title="showLyrics ? 'Скрыть текст' : 'Показать текст песни'"
      >
        <FileText :size="15" />
        <span>{{ showLyrics ? 'Скрыть текст' : 'Текст песни' }}</span>
      </button>

      <button 
        class="action-btn" 
        :class="{ active: isLiked }"
        @click="handleToggleLike"
        :title="isLiked ? 'Убрать из любимых' : 'Добавить в любимые'"
      >
        <Heart :size="15" :fill="isLiked ? 'currentColor' : 'none'" />
        <span>{{ isLiked ? 'В любимом' : 'Нравится' }}</span>
      </button>
    </div>

    <!-- Lyrics Section (if enabled) -->
    <div v-if="showLyrics" class="sidebar-lyrics-section">
      <LyricsViewer
        v-if="track"
        :track="track"
        :currentTime="playerStore.progress"
        :isPlaying="isPlaying"
        :embedded="true"
        @seek="playerStore.seek($event)"
      />
    </div>

    <!-- Divider -->
    <div class="sidebar-divider"></div>

    <!-- Queue Section -->
    <div class="queue-section">
      <div class="section-header">
        <h3 class="section-title">Очередь</h3>
        <span class="queue-count tabular-nums">{{ formatTrackCount(queueLength) }}</span>
      </div>

      <div v-if="upcomingTracks.length === 0" class="empty-queue">
        <span>Очередь пуста</span>
      </div>

      <div v-else class="queue-list">
        <div 
          v-for="(queueTrack, index) in upcomingTracks" 
          :key="`${queueTrack.id}-${index}`"
          class="queue-item"
          :class="{ current: index === 0 }"
          @click="playFromQueueHandler(index)"
          @contextmenu.prevent="openMenu('track', queueTrack, 'queue', $event)"
        >
          <div class="queue-item-number">
            <div v-if="index === 0" class="queue-eq" :class="{ paused: !isPlaying }">
              <span></span><span></span><span></span>
            </div>
            <span v-else class="tabular-nums">{{ index }}</span>
          </div>
          <div class="queue-item-cover">
            <img 
              v-if="queueTrack.cover_url" 
              :src="getCoverUrl(queueTrack.cover_url, CoverSize.SMALL)" 
              alt=""
              class="queue-cover-image"
            />
            <span v-else class="queue-cover-placeholder">♪</span>
          </div>
          <div class="queue-item-info">
            <div class="queue-item-title">{{ getDisplayTitle(queueTrack) }}</div>
            <div class="queue-item-artist">{{ getDisplayArtist(queueTrack) }}</div>
          </div>
          <span v-if="queueTrack.duration && index > 0" class="queue-item-duration tabular-nums">{{ formatDuration(queueTrack.duration) }}</span>
          <button 
            v-if="index > 0 && !playerStore.isLazyShuffleMode()"
            class="queue-item-remove"
            @click.stop="removeFromQueueHandler(index)"
            title="Убрать из очереди"
          >
            <X :size="13" />
          </button>
        </div>
      </div>
    </div>
  </aside>
</template>

<script setup>
import { ref, computed, watch, defineEmits } from 'vue'
import { useRouter } from 'vue-router'
import { usePlayerStore } from '@/stores/player'
import { useLibraryStore } from '@/stores/library'
import { useUIStore } from '@/stores/ui'
import { useContextMenu } from '@/composables/useContextMenu'
import { splitArtists, getDisplayTitle, getDisplayArtist, getAllTrackArtists, getCoverUrl, CoverSize, formatDuration } from '@/utils/formatters'
import { PanelRightClose, Maximize2, User, Disc3, Play, Clock, FileText, Heart, MessageSquare, ExternalLink, X } from 'lucide-vue-next'
import LyricsViewer from '@/components/LyricsViewer.vue'
import { albumsApi } from '@/api/client'

const uiStore = useUIStore()
const emit = defineEmits(['goToUser', 'expand'])

const router = useRouter()
const playerStore = usePlayerStore()
const libraryStore = useLibraryStore()
const { openMenu } = useContextMenu()

const showLyrics = ref(false)

// Computed from stores
const track = computed(() => playerStore.currentTrack)
const isPlaying = computed(() => playerStore.isPlaying)

// Parse artists into separate names (from artist + title + file_name)
const parsedArtists = computed(() => {
  const t = track.value
  if (!t) return []
  return getAllTrackArtists(t.artist, t.title, t.file_name)
})

// Queue computed (supports both regular queue and lazyShuffleMode)
const queue = computed(() => playerStore.queue || [])
const queueIndex = computed(() => playerStore.queueIndex ?? -1)
const queueLength = computed(() => {
  if (playerStore.isLazyShuffleMode && playerStore.isLazyShuffleMode()) {
    return playerStore.lazyShuffleIds?.length || 0
  }
  return queue.value.length
})

// Get upcoming tracks (current + next 10)
const upcomingTracks = computed(() => {
  if (playerStore.isLazyShuffleMode && playerStore.isLazyShuffleMode()) {
    const list = []
    if (track.value) list.push(track.value)
    if (Array.isArray(playerStore.lazyUpcomingTracks)) {
      list.push(...playerStore.lazyUpcomingTracks.slice(0, 10))
    }
    return list
  }
  if (queue.value.length === 0) return []
  const startIdx = Math.max(0, queueIndex.value)
  return queue.value.slice(startIdx, startIdx + 11)
})

const isLiked = computed(() => {
  if (!track.value?.id) return false
  if (libraryStore.isTrackLiked(track.value.id)) return true
  return track.value.is_liked === true
})

// Cover style
const imageError = ref(false)
watch(() => track.value?.id || track.value?.cover_url, () => {
  imageError.value = false
})

const coverStyle = computed(() => {
  if (track.value?.cover_url && !imageError.value) return {}
  const str = getDisplayTitle(track.value)
  let hash = 0
  for (let i = 0; i < str.length; i++) {
    hash = str.charCodeAt(i) + ((hash << 5) - hash)
  }
  const hue = Math.abs(hash % 360)
  return {
    background: `linear-gradient(135deg, hsl(${hue}, 60%, 35%) 0%, hsl(${(hue + 40) % 360}, 50%, 25%) 100%)`
  }
})

const coverInitials = computed(() => {
  const title = getDisplayTitle(track.value)
  return title.substring(0, 2).toUpperCase()
})

// Uploader name
const uploaderName = computed(() => {
  const u = track.value?.uploader
  if (!u) return ''
  return u.first_name || u.username || `User ${u.id}`
})

// Forward source
const forwardSourceName = computed(() => {
  const fs = track.value?.forward_source
  if (!fs) return ''
  return fs.forward_from_name || fs.forward_from_username || ''
})

const forwardSourceUrl = computed(() => {
  const fs = track.value?.forward_source
  if (!fs?.forward_from_username) return '#'
  return `https://t.me/${fs.forward_from_username}`
})

// Formatters

const formatPlayCount = (count) => {
  if (!count) return '0'
  if (count >= 1000000) return (count / 1000000).toFixed(1) + 'M'
  if (count >= 10000) return (count / 1000).toFixed(1) + 'K'
  return Number(count).toLocaleString('ru-RU')
}

const pluralPlays = (count) => {
  const n = Math.abs(Number(count) || 0)
  const rem10 = n % 10
  const rem100 = n % 100
  if (rem10 === 1 && rem100 !== 11) return 'прослушивание'
  if (rem10 >= 2 && rem10 <= 4 && (rem100 < 10 || rem100 >= 20)) return 'прослушивания'
  return 'прослушиваний'
}

const formatTrackCount = (count) => {
  const n = Math.abs(Number(count) || 0)
  const rem10 = n % 10
  const rem100 = n % 100
  if (rem10 === 1 && rem100 !== 11) return `${n} трек`
  if (rem10 >= 2 && rem10 <= 4 && (rem100 < 10 || rem100 >= 20)) return `${n} трека`
  return `${n.toLocaleString('ru-RU')} треков`
}

// Navigation
const goToArtist = () => {
  if (track.value?.artist) {
    router.push(`/artist/${encodeURIComponent(track.value.artist)}`)
  }
}

// Navigate to specific artist by name
const goToArtistByName = (artistName) => {
  if (artistName) {
    router.push(`/artist/${encodeURIComponent(artistName)}`)
  }
}

const goToAlbum = async () => {
  const albumId = track.value?.album?.id || track.value?.album_id
  if (albumId) {
    router.push(`/album/${albumId}`)
    return
  }
  const t = track.value
  const albumName = t?.album?.name || t?.album_name || (typeof t?.album === 'string' ? t.album : null)
  if (t?.id || albumName) {
    try {
      const res = await albumsApi.resolve({
        track_id: t?.id,
        album_name: albumName,
        artist: t?.artist
      })
      if (res?.data?.album_id) {
        router.push(`/album/${res.data.album_id}`)
      } else {
        uiStore.toast.info('Альбом', 'Альбом не найден')
      }
    } catch (err) {
      console.error('Failed to resolve album:', err)
      uiStore.toast.error('Ошибка', 'Не удалось открыть альбом')
    }
  }
}

// Go to uploader profile
const goToUploader = () => {
  if (track.value?.uploader) {
    emit('goToUser', track.value.uploader)
  }
}

// Queue actions
const playFromQueueHandler = (index) => {
  // index is position in upcomingTracks (0 = current, 1 = next, etc.)
  // playFromQueue expects relative index from current+1
  // so for current track (index 0), we need relativeIndex = -1
  // for next track (index 1), we need relativeIndex = 0
  playerStore.playFromQueue(index - 1)
}

const removeFromQueueHandler = (index) => {
  // index is position in upcomingTracks (0 = current, 1 = next, etc.)
  // removeFromQueue expects relative index from current+1
  // so for index 1 (first upcoming), relativeIndex = 0
  if (index > 0) {
    playerStore.removeFromQueue(index - 1)
  }
}

// Cover context menu
const openCoverMenu = (e) => {
  const t = track.value
  if (!t) return
  const rawCover = t.cover_url && !imageError.value ? t.cover_url : ''
  const coverUrl = rawCover ? getCoverUrl(rawCover, CoverSize.XL) : ''
  let absoluteCoverUrl = ''
  if (coverUrl) {
    try {
      absoluteCoverUrl = new URL(coverUrl, window.location.origin).href
    } catch (_) {
      absoluteCoverUrl = coverUrl
    }
  }
  openMenu(
    'cover',
    {
      track: t,
      coverUrl,
      absoluteCoverUrl,
      title: getDisplayTitle(t),
      artist: getDisplayArtist(t),
    },
    'now-playing-cover',
    e
  )
}

// Like handler
const handleToggleLike = async () => {
  if (track.value?.id) {
    const current = isLiked.value
    await libraryStore.toggleLike(track.value.id, current)
  }
}
</script>

<style scoped src="./NowPlayingSidebar.css"></style>
