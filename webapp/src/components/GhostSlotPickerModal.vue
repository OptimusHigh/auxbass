<template>
  <div v-if="show" class="modal-overlay" @click.self="$emit('close')">
    <div class="modal slot-picker-modal">
      <div class="picker-header">
        <div class="picker-title-wrap">
          <span class="slot-badge">#{{ slot?.track_number || '?' }}</span>
          <div class="picker-title-text">
            <h3>{{ slot?.title || 'Выбор трека на позицию' }}</h3>
            <span class="picker-sub">{{ slot?.artist || albumArtist }}</span>
          </div>
        </div>
        <button type="button" class="close-btn" @click="$emit('close')" aria-label="Закрыть">
          <X :size="18" />
        </button>
      </div>

      <!-- Search bar inside slot picker -->
      <div class="picker-search">
        <Search :size="15" class="search-ico" />
        <input
          ref="searchInputRef"
          v-model="query"
          type="text"
          class="search-input"
          placeholder="Поиск трека в базе (название, артист, тег)..."
          @input="onQueryInput"
        />
        <button v-if="query" type="button" class="clear-q" @click="clearQuery">
          <X :size="14" />
        </button>
      </div>

      <!-- Bound track quick bar (if slot currently has a track) -->
      <div v-if="slot?.track" class="current-bound-bar">
        <div class="bound-info">
          <CheckCircle2 :size="15" class="bound-ico" />
          <span class="bound-label">Сейчас привязан: <strong>{{ slot.track.title }}</strong></span>
        </div>
        <button type="button" class="unbind-btn" @click="unbindSlot" :disabled="saving">
          <Unlink :size="13" />
          <span>Отвязать</span>
        </button>
      </div>

      <!-- Candidates list -->
      <div class="candidates-list">
        <div v-if="loading" class="state-box">
          <div class="spinner-sm"></div>
          <span>Ищем подходящие треки...</span>
        </div>
        <div v-else-if="candidates.length === 0" class="state-box">
          <Music :size="28" class="empty-ico" />
          <p>Подходящие треки не найдены</p>
          <span class="hint">Попробуйте изменить запрос или отправьте файл боту в Telegram</span>
        </div>
        <div
          v-for="cand in candidates"
          :key="cand.track.id"
          role="button"
          tabindex="0"
          class="candidate-row"
          :class="{ current: slot?.track_id === cand.track.id, 'is-playing': isPlayingTrack(cand.track.id) }"
          @click="!saving && selectCandidate(cand.track)"
          @keydown.enter.prevent="!saving && selectCandidate(cand.track)"
        >
          <button
            type="button"
            class="cand-cover play-cover-btn"
            :class="{ 'is-playing': isPlayingTrack(cand.track.id) }"
            @click.stop="togglePreviewPlay(cand.track)"
            :title="isHdTrack(cand.track) ? 'HD трек (только скачивание)' : (isPlayingTrack(cand.track.id) ? 'Пауза' : 'Прослушать')"
          >
            <img v-if="cand.track.cover_url" :src="getCoverUrl(cand.track.cover_url, CoverSize.SMALL)" alt="" />
            <Music v-else :size="15" />
            <span class="cover-play-overlay">
              <Pause v-if="isPlayingTrack(cand.track.id)" :size="14" fill="currentColor" />
              <Play v-else :size="14" fill="currentColor" />
            </span>
          </button>
          <div class="cand-info">
            <div class="cand-title-row">
              <span class="cand-title">{{ cand.track.title || cand.track.file_name || 'Без названия' }}</span>
              <span v-if="isHdTrack(cand.track)" class="hd-badge-mini" :title="hdTitle(cand.track)">HD</span>
              <span v-if="cand.match_reason === 'exact_title'" class="match-pill exact">Точное совпадение</span>
              <span v-else-if="cand.match_reason === 'similar_title'" class="match-pill similar">Похожий</span>
              <span v-if="cand.track.in_library" class="lib-pill">В библиотеке</span>
            </div>
            <div class="cand-sub">
              {{ cand.track.artist || 'Неизвестен' }}
              <span v-if="cand.track.duration"> • {{ formatDuration(cand.track.duration) }}</span>
              <span v-if="cand.track.album_name"> • {{ cand.track.album_name }}</span>
            </div>
          </div>
          <button
            type="button"
            class="cand-preview-btn"
            :class="{ active: isPlayingTrack(cand.track.id) }"
            @click.stop="togglePreviewPlay(cand.track)"
            :title="isHdTrack(cand.track) ? 'HD трек (отправить в Telegram)' : (isPlayingTrack(cand.track.id) ? 'Пауза' : 'Слушать')"
          >
            <Download v-if="isHdTrack(cand.track)" :size="14" />
            <Pause v-else-if="isPlayingTrack(cand.track.id)" :size="14" fill="currentColor" />
            <Play v-else :size="14" fill="currentColor" />
          </button>
          <span class="pick-action">
            <Check v-if="slot?.track_id === cand.track.id" :size="16" />
            <Plus v-else :size="16" />
          </span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, nextTick } from 'vue'
import { albumsApi } from '@/api/albums'
import { usePlayerStore } from '@/stores/player'
import { useTrackActions } from '@/composables/useTrackActions'
import { getCoverUrl, CoverSize, formatDuration } from '@/utils'
import { X, Search, Music, Plus, Check, CheckCircle2, Unlink, Play, Pause, Download } from 'lucide-vue-next'

const playerStore = usePlayerStore()
const { handleDirectDownload, handleHdNotice } = useTrackActions()

const HD_MIME_TYPES = [
  'audio/flac', 'audio/x-flac',
  'audio/wav', 'audio/x-wav',
  'audio/aiff', 'audio/x-aiff',
  'audio/x-m4a', 'audio/mp4',
  'audio/alac', 'audio/x-alac',
]

const isHdTrack = (track) => {
  if (!track) return false
  if (track.mime_type && HD_MIME_TYPES.includes(track.mime_type.toLowerCase())) return true
  if (track.file_size && track.file_size > 20 * 1024 * 1024) return true
  if (track.is_streamable === false && !track.is_unavailable) return true
  return false
}

const hdTitle = (track) => {
  const mb = track?.file_size ? (track.file_size / (1024 * 1024)).toFixed(1) : '20+'
  return `Lossless / HD (${mb} MB) — только скачивание`
}

const isPlayingTrack = (trackId) => {
  return Boolean(playerStore.isPlaying && playerStore.currentTrack?.id === trackId)
}

const togglePreviewPlay = (track) => {
  if (!track) return
  if (isHdTrack(track) && !track.streamable_id) {
    handleHdNotice(track)
    handleDirectDownload(track)
    return
  }
  if (playerStore.currentTrack?.id === track.id) {
    playerStore.togglePlay()
    return
  }
  const streamableList = candidates.value
    .map(c => c.track)
    .filter(t => !isHdTrack(t) && !t.is_unavailable)
  playerStore.playTrack(track, streamableList.length ? streamableList : [track], {
    type: 'slot-picker',
    id: props.albumId,
    name: props.slot?.title || 'Предпрослушивание',
  })
}

const props = defineProps({
  show: { type: Boolean, default: false },
  albumId: { type: Number, required: true },
  albumArtist: { type: String, default: '' },
  slot: { type: Object, default: null },
})

const emit = defineEmits(['close', 'updated'])

const query = ref('')
const candidates = ref([])
const loading = ref(false)
const saving = ref(false)
const searchInputRef = ref(null)

let debounceTimer = null

const fetchCandidates = async (searchText = '') => {
  if (!props.albumId || !props.slot) return
  loading.value = true
  try {
    const params = {
      track_number: props.slot.track_number,
      title: props.slot.title,
      limit: 30,
    }
    if (searchText.trim()) {
      params.q = searchText.trim()
    }
    const res = await albumsApi.getSlotCandidates(props.albumId, params)
    candidates.value = res.data || []
  } catch (err) {
    console.error('Failed to load slot candidates:', err)
    candidates.value = []
  } finally {
    loading.value = false
  }
}

watch(() => [props.show, props.slot?.track_number], ([isShown]) => {
  if (isShown && props.slot) {
    query.value = ''
    fetchCandidates('')
    nextTick(() => searchInputRef.value?.focus?.())
  }
})

const onQueryInput = () => {
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    fetchCandidates(query.value)
  }, 250)
}

const clearQuery = () => {
  query.value = ''
  fetchCandidates('')
}

const selectCandidate = async (track) => {
  if (!props.slot || saving.value) return
  saving.value = true
  try {
    const res = await albumsApi.bindSlot(props.albumId, {
      track_number: props.slot.track_number,
      track_id: track.id,
    })
    emit('updated', res.data)
    emit('close')
  } catch (err) {
    console.error('Failed to bind slot:', err)
  } finally {
    saving.value = false
  }
}

const unbindSlot = async () => {
  if (!props.slot || saving.value) return
  saving.value = true
  try {
    const res = await albumsApi.bindSlot(props.albumId, {
      track_number: props.slot.track_number,
      track_id: null,
    })
    emit('updated', res.data)
    emit('close')
  } catch (err) {
    console.error('Failed to unbind slot:', err)
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.72);
  backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  z-index: var(--z-modal, 1200);
}

.slot-picker-modal {
  width: 100%;
  max-width: 540px;
  max-height: 82vh;
  background: var(--c-bg-1);
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: var(--r-lg, 16px);
  box-shadow: 12px 12px 28px var(--sh-dark), -4px -4px 12px var(--sh-light);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.picker-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  background: var(--c-bg-2);
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.picker-title-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.slot-badge {
  padding: 4px 9px;
  border-radius: 8px;
  background: var(--c-bg-0);
  color: var(--c-accent);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark);
  flex-shrink: 0;
}

.picker-title-text {
  min-width: 0;
}

.picker-title-text h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--c-text-1);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.picker-sub {
  font-size: 12px;
  color: var(--c-text-2);
}

.close-btn {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.05);
  background: var(--c-bg-2);
  color: var(--c-text-2);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
  box-shadow: 3px 3px 6px var(--sh-dark), -2px -2px 4px var(--sh-light);
}

.close-btn:hover {
  background: var(--c-bg-3);
  color: var(--c-text-1);
}

.picker-search {
  position: relative;
  display: flex;
  align-items: center;
  padding: 12px 18px 8px;
}

.search-ico {
  position: absolute;
  left: 30px;
  color: var(--c-text-3);
  pointer-events: none;
}

.search-input {
  width: 100%;
  padding: 10px 34px 10px 36px;
  border-radius: var(--r-md, 10px);
  background: var(--c-bg-0);
  color: var(--c-text-1);
  border: 1px solid rgba(255, 255, 255, 0.06);
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark), inset -2px -2px 4px var(--sh-inset-light);
  font-size: 13px;
  outline: none;
}

.search-input:focus {
  border-color: rgba(34, 197, 94, 0.45);
}

.clear-q {
  position: absolute;
  right: 26px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: none;
  background: var(--c-bg-3);
  color: var(--c-text-2);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.current-bound-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin: 4px 18px 8px;
  padding: 8px 12px;
  border-radius: var(--r-md, 10px);
  background: rgba(34, 197, 94, 0.09);
  border: 1px solid rgba(34, 197, 94, 0.25);
}

.bound-info {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
  color: var(--c-text-1);
  min-width: 0;
}

.bound-ico {
  color: var(--c-accent);
  flex-shrink: 0;
}

.bound-label {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.unbind-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border-radius: 8px;
  border: 1px solid rgba(239, 68, 68, 0.3);
  background: rgba(239, 68, 68, 0.12);
  color: #FCA5A5;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  flex-shrink: 0;
}

.unbind-btn:hover {
  background: rgba(239, 68, 68, 0.22);
}

.candidates-list {
  padding: 6px 18px 18px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
}

.candidate-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border-radius: var(--r-md, 10px);
  background: var(--c-bg-2);
  border: 1px solid rgba(255, 255, 255, 0.04);
  cursor: pointer;
  transition: background-color 0.15s ease, box-shadow 0.15s ease;
}

.candidate-row:hover {
  background: var(--c-bg-3);
  box-shadow: 4px 4px 8px var(--sh-dark), -2px -2px 4px var(--sh-light);
}

.candidate-row:active {
  transform: scale(0.985);
}

.candidate-row.current {
  border-color: rgba(34, 197, 94, 0.45);
  background: rgba(34, 197, 94, 0.1);
}

.candidate-row.is-playing {
  border-color: rgba(34, 197, 94, 0.55);
}

.cand-cover {
  position: relative;
  padding: 0;
  border: none;
  width: 38px;
  height: 38px;
  border-radius: 7px;
  overflow: hidden;
  background: var(--c-bg-3);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-3);
  flex-shrink: 0;
  cursor: pointer;
}

.cand-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cover-play-overlay {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.52);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 0.15s ease;
}

.cand-cover:hover .cover-play-overlay,
.cand-cover.is-playing .cover-play-overlay {
  opacity: 1;
}

.cand-cover.is-playing {
  box-shadow: 0 0 0 1.5px var(--c-accent);
}

.hd-badge-mini {
  padding: 1px 5px;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.3px;
  background: rgba(245, 158, 11, 0.18);
  border: 1px solid rgba(245, 158, 11, 0.4);
  color: var(--c-warning, #F59E0B);
  border-radius: 4px;
  flex-shrink: 0;
}

.cand-preview-btn {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.05);
  background: var(--c-bg-3);
  color: var(--c-text-2);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}

.cand-preview-btn:hover {
  background: var(--c-bg-4);
  color: var(--c-text-1);
}

.cand-preview-btn.active {
  color: var(--c-accent);
  background: rgba(34, 197, 94, 0.16);
  border-color: rgba(34, 197, 94, 0.4);
}

.cand-info {
  flex: 1;
  min-width: 0;
}

.cand-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.cand-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.match-pill,
.lib-pill {
  padding: 1px 6px;
  border-radius: 6px;
  font-size: 10px;
  font-weight: 600;
  flex-shrink: 0;
}

.match-pill.exact {
  background: rgba(34, 197, 94, 0.18);
  color: var(--c-accent-light, #00E676);
}

.match-pill.similar {
  background: rgba(245, 158, 11, 0.16);
  color: #FBBF24;
}

.lib-pill {
  background: rgba(255, 255, 255, 0.08);
  color: var(--c-text-2);
}

.cand-sub {
  font-size: 11px;
  color: var(--c-text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-top: 2px;
}

.pick-action {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: var(--c-bg-3);
  color: var(--c-accent);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.state-box {
  padding: 30px 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  text-align: center;
  color: var(--c-text-2);
  font-size: 13px;
}

.state-box p {
  margin: 0;
  font-weight: 600;
}

.hint {
  font-size: 12px;
  color: var(--c-text-3);
}

.empty-ico {
  color: var(--c-text-3);
  opacity: 0.6;
}

.spinner-sm {
  width: 20px;
  height: 20px;
  border: 2px solid rgba(255, 255, 255, 0.14);
  border-top-color: var(--c-accent);
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
</style>
