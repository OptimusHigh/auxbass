<template>
  <div v-if="show" class="modal-overlay" @click.self="$emit('close')">
    <div class="modal album-builder-modal">
      <div class="builder-header">
        <div class="builder-title-wrap">
          <Disc3 :size="18" class="title-icon" />
          <h2>{{ isEditing ? 'Редактирование сборки' : 'Собрать альбом / релиз' }}</h2>
        </div>
        <button type="button" class="close-btn" @click="$emit('close')" aria-label="Закрыть">
          <X :size="20" />
        </button>
      </div>

      <div class="builder-body">
        <!-- Top metadata block -->
        <div class="meta-grid">
          <div class="cover-column">
            <div class="cover-preview">
              <img v-if="coverPreviewUrl" :src="coverPreviewUrl" alt="Cover" />
              <div v-else class="cover-placeholder">
                <Disc3 :size="28" />
              </div>
              <div v-if="coverLoading" class="cover-spinner-overlay">
                <div class="spinner-sm"></div>
              </div>
            </div>
            <button
              type="button"
              class="neu-btn-sm cover-upload-btn"
              @click="triggerCoverInput"
              :disabled="coverLoading"
            >
              <Upload :size="13" />
              <span>{{ coverUrl ? 'Сменить' : 'Обложка' }}</span>
            </button>
            <input
              ref="coverInputRef"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              class="hidden-input"
              @change="handleCoverSelected"
            />
          </div>

          <div class="fields-column">
            <div class="field-row">
              <label class="field-label">Артист</label>
              <input
                v-model="form.artist"
                type="text"
                class="neu-input"
                placeholder="Например: Kai Angel"
              />
            </div>
            <div class="field-row">
              <label class="field-label">Название релиза / сборки</label>
              <input
                v-model="form.name"
                type="text"
                class="neu-input"
                placeholder="Например: GOD SYSTEM или Live in Moscow"
              />
            </div>
            <div class="field-row-split">
              <div class="field-row">
                <label class="field-label">Тип</label>
                <select v-model="form.kind" class="neu-input">
                  <option value="album">Альбом (LP)</option>
                  <option value="ep">EP</option>
                  <option value="single">Сингл</option>
                  <option value="live">Лайв / Концерт</option>
                  <option value="compilation">Сборник</option>
                  <option value="unreleased">Unreleased / Сливы</option>
                </select>
              </div>
              <div class="field-row">
                <label class="field-label">Дата / Год</label>
                <input
                  v-model="form.release_date"
                  type="text"
                  class="neu-input"
                  placeholder="2024 или 2024-03-22"
                />
              </div>
            </div>
          </div>
        </div>

        <!-- Custom description + auto-draft action -->
        <div class="field-row">
          <div class="label-with-action">
            <label class="field-label">Описание от автора</label>
            <button
              type="button"
              class="auto-draft-btn"
              @click="runAutoDraft"
              :disabled="draftLoading || !form.artist.trim()"
              title="Подобрать треки автоматически из библиотеки и Deezer/Last.fm"
            >
              <Sparkles :size="14" />
              <span>{{ draftLoading ? 'Подбираем...' : 'Автоподбор треков' }}</span>
            </button>
          </div>
          <textarea
            v-model="form.description"
            rows="2"
            class="neu-input neu-textarea"
            placeholder="Расскажите о сборке: какие версии треков, откуда лайв, особенности..."
          ></textarea>
        </div>

        <!-- Track picker tabs -->
        <div class="builder-tabs">
          <button
            type="button"
            class="builder-tab"
            :class="{ active: activeTab === 'selected' }"
            @click="activeTab = 'selected'"
          >
            <ListMusic :size="14" />
            <span>Треклист</span>
            <span class="tab-count">{{ selectedTracks.length }}</span>
          </button>
          <button
            type="button"
            class="builder-tab"
            :class="{ active: activeTab === 'pool' }"
            @click="switchToPool"
          >
            <Plus :size="14" />
            <span>Добавить треки</span>
            <span v-if="artistTracks.length" class="tab-count">{{ artistTracks.length }}</span>
          </button>
        </div>

        <!-- Tab 1: Selected tracks with reorder & remove -->
        <div v-if="activeTab === 'selected'" class="tracks-scroll">
          <div v-if="selectedTracks.length === 0" class="empty-box">
            <Music :size="28" class="empty-ico" />
            <p>В сборке пока нет треков</p>
            <span class="empty-hint">Нажмите «Автоподбор треков» или выберите треки во вкладке «Добавить треки»</span>
          </div>
          <div
            v-for="(item, index) in selectedTracks"
            :key="item.id"
            class="builder-track-row"
            :class="{ 'is-playing': isPlayingTrack(item.id) }"
          >
            <span class="row-num">{{ index + 1 }}</span>
            <button
              type="button"
              class="row-cover play-cover-btn"
              :class="{ 'is-playing': isPlayingTrack(item.id), 'is-hd': isHdTrack(item) }"
              @click.stop="togglePreviewPlay(item, selectedTracks)"
              :title="isHdTrack(item) ? 'HD трек (только скачивание)' : (isPlayingTrack(item.id) ? 'Пауза' : 'Прослушать')"
            >
              <img v-if="item.cover_url" :src="getCoverUrl(item.cover_url, CoverSize.SMALL)" alt="" />
              <Music v-else :size="14" />
              <span class="cover-play-overlay">
                <Pause v-if="isPlayingTrack(item.id)" :size="14" fill="currentColor" />
                <Play v-else :size="14" fill="currentColor" />
              </span>
            </button>
            <div class="row-info">
              <div class="row-title-line">
                <span class="row-title">{{ item.title || item.file_name || 'Без названия' }}</span>
                <span v-if="isHdTrack(item)" class="hd-badge-mini" :title="hdTitle(item)">HD</span>
              </div>
              <div class="row-sub">
                {{ item.artist || form.artist }}
                <span v-if="item._reason" class="reason-pill">{{ item._reason }}</span>
              </div>
            </div>
            <span class="row-dur">{{ formatDuration(item.duration) }}</span>
            <div class="row-actions">
              <button
                type="button"
                class="icon-action preview-btn"
                :class="{ active: isPlayingTrack(item.id) }"
                @click.stop="togglePreviewPlay(item, selectedTracks)"
                :title="isHdTrack(item) ? 'HD трек (отправить в Telegram)' : (isPlayingTrack(item.id) ? 'Пауза' : 'Слушать')"
              >
                <Download v-if="isHdTrack(item)" :size="14" />
                <Pause v-else-if="isPlayingTrack(item.id)" :size="14" fill="currentColor" />
                <Play v-else :size="14" fill="currentColor" />
              </button>
              <button
                type="button"
                class="icon-action"
                :disabled="index === 0"
                @click="moveTrack(index, -1)"
                title="Вверх"
              >
                <ChevronUp :size="15" />
              </button>
              <button
                type="button"
                class="icon-action"
                :disabled="index === selectedTracks.length - 1"
                @click="moveTrack(index, 1)"
                title="Вниз"
              >
                <ChevronDown :size="15" />
              </button>
              <button
                type="button"
                class="icon-action danger"
                @click="removeTrack(index)"
                title="Убрать"
              >
                <Trash2 :size="14" />
              </button>
            </div>
          </div>
        </div>

        <!-- Tab 2: Available tracks pool + global search -->
        <div v-else class="pool-container">
          <div class="pool-search-bar">
            <Search :size="14" class="search-ico" />
            <input
              v-model="poolQuery"
              type="text"
              class="pool-search-input"
              placeholder="Фильтр по трекам артиста или поиск по базе..."
              @input="onPoolSearch"
            />
          </div>
          <div class="tracks-scroll">
            <div v-if="poolLoading" class="empty-box">
              <div class="spinner-sm"></div>
              <p>Загружаем треки...</p>
            </div>
            <div v-else-if="filteredPoolTracks.length === 0" class="empty-box">
              <p>Подходящих треков не найдено</p>
            </div>
            <div
              v-for="track in filteredPoolTracks"
              :key="track.id"
              class="builder-track-row pool-row"
              :class="{ added: isSelected(track.id), 'is-playing': isPlayingTrack(track.id) }"
              @click="togglePoolTrack(track)"
            >
              <button
                type="button"
                class="row-cover play-cover-btn"
                :class="{ 'is-playing': isPlayingTrack(track.id), 'is-hd': isHdTrack(track) }"
                @click.stop="togglePreviewPlay(track, filteredPoolTracks)"
                :title="isHdTrack(track) ? 'HD трек (только скачивание)' : (isPlayingTrack(track.id) ? 'Пауза' : 'Прослушать')"
              >
                <img v-if="track.cover_url" :src="getCoverUrl(track.cover_url, CoverSize.SMALL)" alt="" />
                <Music v-else :size="14" />
                <span class="cover-play-overlay">
                  <Pause v-if="isPlayingTrack(track.id)" :size="14" fill="currentColor" />
                  <Play v-else :size="14" fill="currentColor" />
                </span>
              </button>
              <div class="row-info">
                <div class="row-title-line">
                  <span class="row-title">{{ track.title || track.file_name || 'Без названия' }}</span>
                  <span v-if="isHdTrack(track)" class="hd-badge-mini" :title="hdTitle(track)">HD</span>
                </div>
                <div class="row-sub">
                  {{ track.artist || 'Неизвестен' }}
                  <span v-if="track.album_name" class="album-hint">• {{ track.album_name }}</span>
                </div>
              </div>
              <span class="row-dur">{{ formatDuration(track.duration) }}</span>
              <button
                type="button"
                class="icon-action preview-btn"
                :class="{ active: isPlayingTrack(track.id) }"
                @click.stop="togglePreviewPlay(track, filteredPoolTracks)"
                :title="isHdTrack(track) ? 'HD трек (отправить в Telegram)' : (isPlayingTrack(track.id) ? 'Пауза' : 'Слушать')"
              >
                <Download v-if="isHdTrack(track)" :size="14" />
                <Pause v-else-if="isPlayingTrack(track.id)" :size="14" fill="currentColor" />
                <Play v-else :size="14" fill="currentColor" />
              </button>
              <button type="button" class="toggle-add-btn" :class="{ active: isSelected(track.id) }">
                <Check v-if="isSelected(track.id)" :size="14" />
                <Plus v-else :size="14" />
              </button>
            </div>
          </div>
        </div>

        <p v-if="errorMsg" class="error-banner">{{ errorMsg }}</p>
      </div>

      <!-- Footer -->
      <div class="builder-footer">
        <button
          v-if="isEditing"
          type="button"
          class="btn-danger-ghost"
          @click="handleDelete"
          :disabled="saving"
        >
          <Trash2 :size="14" />
          <span>Удалить</span>
        </button>
        <div class="footer-spacer"></div>
        <button
          type="button"
          class="btn-secondary"
          @click="submit('draft')"
          :disabled="saving"
        >
          Сохранить черновик
        </button>
        <button
          type="button"
          class="btn-primary"
          @click="submit('published')"
          :disabled="saving || selectedTracks.length === 0"
        >
          {{ saving ? 'Сохраняем...' : 'Утвердить и опубликовать' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch } from 'vue'
import { albumsApi } from '@/api/albums'
import api from '@/api/client'
import { usePlayerStore } from '@/stores/player'
import { useTrackActions } from '@/composables/useTrackActions'
import { getCoverUrl, CoverSize, formatDuration } from '@/utils'
import {
  Disc3, X, Upload, Sparkles, ListMusic, Plus, Check, Music,
  ChevronUp, ChevronDown, Trash2, Search, Play, Pause, Download
} from 'lucide-vue-next'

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

const togglePreviewPlay = (track, list = []) => {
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
  const streamableList = (list || []).filter(t => !isHdTrack(t) && !t.is_unavailable)
  playerStore.playTrack(track, streamableList.length ? streamableList : [track], {
    type: 'album-builder',
    id: props.initialAlbum?.id || 'draft',
    name: form.name || 'Предпрослушивание',
  })
}

const props = defineProps({
  show: { type: Boolean, default: false },
  initialArtist: { type: String, default: '' },
  initialAlbum: { type: Object, default: null },
})

const emit = defineEmits(['close', 'saved', 'deleted'])

const isEditing = computed(() => Boolean(props.initialAlbum?.id))

const form = reactive({
  artist: '',
  name: '',
  kind: 'album',
  release_date: '',
  description: '',
  deezer_album_id: null,
})

const coverUrl = ref('')
const pendingCoverFile = ref(null)
const pendingCoverPreview = ref('')
const coverLoading = ref(false)
const coverInputRef = ref(null)

const activeTab = ref('selected')
const selectedTracks = ref([])
const artistTracks = ref([])
const searchPoolTracks = ref([])
const poolQuery = ref('')
const poolLoading = ref(false)
const draftLoading = ref(false)
const saving = ref(false)
const errorMsg = ref('')

const coverPreviewUrl = computed(() => {
  if (pendingCoverPreview.value) return pendingCoverPreview.value
  if (coverUrl.value) return getCoverUrl(coverUrl.value, CoverSize.MEDIUM)
  if (selectedTracks.value[0]?.cover_url) {
    return getCoverUrl(selectedTracks.value[0].cover_url, CoverSize.MEDIUM)
  }
  return ''
})

const selectedIdSet = computed(() => new Set(selectedTracks.value.map(t => t.id)))
const isSelected = (id) => selectedIdSet.value.has(id)

const filteredPoolTracks = computed(() => {
  const q = poolQuery.value.trim().toLowerCase()
  const base = searchPoolTracks.value.length > 0 && q.length >= 2
    ? searchPoolTracks.value
    : artistTracks.value
  if (!q) return base
  return base.filter(t =>
    (t.title || '').toLowerCase().includes(q)
    || (t.artist || '').toLowerCase().includes(q)
    || (t.album_name || '').toLowerCase().includes(q)
  )
})

const resetState = async () => {
  errorMsg.value = ''
  activeTab.value = 'selected'
  poolQuery.value = ''
  searchPoolTracks.value = []
  pendingCoverFile.value = null
  pendingCoverPreview.value = ''

  if (props.initialAlbum?.id) {
    const alb = props.initialAlbum
    form.artist = alb.artist || props.initialArtist || ''
    form.name = alb.name || ''
    form.kind = alb.kind || 'album'
    form.release_date = alb.release_date || ''
    form.description = alb.description || ''
    form.deezer_album_id = alb.deezer_album_id || null
    coverUrl.value = alb.cover_url || ''
    selectedTracks.value = (alb.tracks || []).map(t => ({ ...t }))
  } else {
    form.artist = props.initialArtist || ''
    form.name = ''
    form.kind = 'album'
    form.release_date = ''
    form.description = ''
    form.deezer_album_id = null
    coverUrl.value = ''
    selectedTracks.value = []
  }

  if (form.artist.trim()) {
    await loadArtistPool(form.artist.trim())
  } else {
    artistTracks.value = []
  }
}

watch(() => props.show, (val) => {
  if (val) resetState()
})

const loadArtistPool = async (artistName) => {
  poolLoading.value = true
  try {
    const [libRes, globRes] = await Promise.allSettled([
      api.get(`/artists/${encodeURIComponent(artistName)}/tracks`, { params: { offset: 0, limit: 100, scope: 'library' } }),
      api.get(`/artists/${encodeURIComponent(artistName)}/tracks`, { params: { offset: 0, limit: 100, scope: 'global' } }),
    ])
    const merged = []
    const seen = new Set()
    for (const r of [libRes, globRes]) {
      if (r.status === 'fulfilled') {
        for (const t of (r.value.data?.items || [])) {
          if (!seen.has(t.id)) {
            seen.add(t.id)
            merged.push(t)
          }
        }
      }
    }
    artistTracks.value = merged
  } catch (e) {
    console.error('Failed to load artist pool:', e)
  } finally {
    poolLoading.value = false
  }
}

const switchToPool = async () => {
  activeTab.value = 'pool'
  if (artistTracks.value.length === 0 && form.artist.trim()) {
    await loadArtistPool(form.artist.trim())
  }
}

let searchTimer = null
const onPoolSearch = () => {
  clearTimeout(searchTimer)
  const q = poolQuery.value.trim()
  if (q.length < 2) {
    searchPoolTracks.value = []
    return
  }
  searchTimer = setTimeout(async () => {
    try {
      const res = await api.get('/library/global', { params: { search: q, limit: 40, offset: 0 } })
      searchPoolTracks.value = res.data?.items || []
    } catch {
      searchPoolTracks.value = []
    }
  }, 300)
}

const runAutoDraft = async () => {
  if (!form.artist.trim()) return
  draftLoading.value = true
  errorMsg.value = ''
  try {
    const res = await albumsApi.autoDraft({
      artist: form.artist.trim(),
      name: form.name.trim() || null,
      kind: form.kind,
      release_date: form.release_date.trim() || null,
      use_external_tracklist: true,
    })
    const draft = res.data
    if (!form.name.trim() && draft.name) form.name = draft.name
    if (!form.release_date && draft.release_date) form.release_date = draft.release_date
    if (!coverUrl.value && draft.cover_url) coverUrl.value = draft.cover_url
    if (draft.deezer_album_id) form.deezer_album_id = draft.deezer_album_id

    if (draft.tracks?.length) {
      const reasonMap = {
        tracklist: 'по треклисту',
        enrichment: 'по тегам',
        'keyword:live': 'лайв',
        'keyword:unreleased': 'unreleased',
      }
      selectedTracks.value = draft.tracks.map(item => ({
        ...item.track,
        _reason: reasonMap[item.match_reason] || item.match_reason,
      }))
    }
    if (draft.available_artist_tracks?.length) {
      artistTracks.value = draft.available_artist_tracks
    }
    activeTab.value = 'selected'
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || 'Не удалось выполнить автоподбор'
  } finally {
    draftLoading.value = false
  }
}

const togglePoolTrack = (track) => {
  const idx = selectedTracks.value.findIndex(t => t.id === track.id)
  if (idx >= 0) {
    selectedTracks.value.splice(idx, 1)
  } else {
    selectedTracks.value.push({ ...track })
  }
}

const moveTrack = (index, delta) => {
  const target = index + delta
  if (target < 0 || target >= selectedTracks.value.length) return
  const arr = [...selectedTracks.value]
  const [moved] = arr.splice(index, 1)
  arr.splice(target, 0, moved)
  selectedTracks.value = arr
}

const removeTrack = (index) => {
  selectedTracks.value.splice(index, 1)
}

const triggerCoverInput = () => {
  coverInputRef.value?.click()
}

const handleCoverSelected = async (e) => {
  const file = e.target.files?.[0]
  if (!file) return
  if (isEditing.value) {
    coverLoading.value = true
    try {
      const fd = new FormData()
      fd.append('file', file)
      const res = await albumsApi.uploadCover(props.initialAlbum.id, fd)
      if (res.data?.cover_url) {
        coverUrl.value = res.data.cover_url
      }
    } catch (err) {
      errorMsg.value = err.response?.data?.detail || 'Не удалось загрузить обложку'
    } finally {
      coverLoading.value = false
    }
  } else {
    pendingCoverFile.value = file
    pendingCoverPreview.value = URL.createObjectURL(file)
  }
}

const submit = async (targetStatus) => {
  errorMsg.value = ''
  if (!form.artist.trim() || !form.name.trim()) {
    errorMsg.value = 'Укажите артиста и название сборки'
    return
  }
  if (targetStatus === 'published' && selectedTracks.value.length === 0) {
    errorMsg.value = 'Добавьте хотя бы один трек перед публикацией'
    return
  }

  saving.value = true
  try {
    const payload = {
      name: form.name.trim(),
      artist: form.artist.trim(),
      kind: form.kind,
      status: targetStatus,
      description: form.description.trim() || null,
      release_date: form.release_date.trim() || null,
      cover_url: coverUrl.value || null,
      track_ids: selectedTracks.value.map(t => t.id),
    }

    let savedAlbum
    if (isEditing.value) {
      const res = await albumsApi.update(props.initialAlbum.id, payload)
      savedAlbum = res.data
    } else {
      payload.deezer_album_id = form.deezer_album_id || null
      const res = await albumsApi.create(payload)
      savedAlbum = res.data

      if (pendingCoverFile.value && savedAlbum?.id) {
        const fd = new FormData()
        fd.append('file', pendingCoverFile.value)
        const covRes = await albumsApi.uploadCover(savedAlbum.id, fd).catch(() => null)
        if (covRes?.data?.cover_url) {
          savedAlbum.cover_url = covRes.data.cover_url
        }
      }
    }

    emit('saved', savedAlbum)
    emit('close')
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || 'Ошибка сохранения сборки'
  } finally {
    saving.value = false
  }
}

const handleDelete = async () => {
  if (!isEditing.value) return
  saving.value = true
  try {
    await albumsApi.remove(props.initialAlbum.id)
    emit('deleted', props.initialAlbum.id)
    emit('close')
  } catch (err) {
    errorMsg.value = err.response?.data?.detail || 'Не удалось удалить сборку'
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

.album-builder-modal {
  width: 100%;
  max-width: 640px;
  max-height: 90vh;
  background: var(--c-bg-1);
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: var(--r-lg, 16px);
  box-shadow: 12px 12px 28px var(--sh-dark), -4px -4px 12px var(--sh-light);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.builder-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  background: var(--c-bg-2);
}

.builder-title-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
}

.title-icon {
  color: var(--c-accent);
}

.builder-header h2 {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--c-text-1);
}

.close-btn {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.05);
  background: var(--c-bg-2);
  color: var(--c-text-2);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 3px 3px 6px var(--sh-dark), -2px -2px 4px var(--sh-light);
  transition: background-color 0.15s ease, color 0.15s ease;
}

.close-btn:hover {
  background: var(--c-bg-3);
  color: var(--c-text-1);
}

.close-btn:active {
  transform: scale(0.95);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark), inset -1px -1px 3px var(--sh-inset-light);
}

.builder-body {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  overflow-y: auto;
  flex: 1;
}

.meta-grid {
  display: grid;
  grid-template-columns: 112px 1fr;
  gap: 16px;
}

@media (max-width: 520px) {
  .meta-grid {
    grid-template-columns: 1fr;
  }
}

.cover-column {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.cover-preview {
  position: relative;
  width: 112px;
  height: 112px;
  border-radius: var(--r-md, 12px);
  overflow: hidden;
  background: var(--c-bg-2);
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark), inset -2px -2px 4px var(--sh-inset-light);
  display: flex;
  align-items: center;
  justify-content: center;
}

.cover-preview img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cover-placeholder {
  color: var(--c-text-3);
}

.cover-spinner-overlay {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.55);
  display: flex;
  align-items: center;
  justify-content: center;
}

.cover-upload-btn {
  width: 100%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 7px 10px;
  border-radius: var(--r-md, 10px);
  background: var(--c-bg-2);
  color: var(--c-text-1);
  border: 1px solid rgba(255, 255, 255, 0.04);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 3px 3px 6px var(--sh-dark), -2px -2px 4px var(--sh-light);
}

.cover-upload-btn:hover {
  background: var(--c-bg-3);
}

.cover-upload-btn:active {
  transform: scale(0.96);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark);
}

.hidden-input {
  display: none;
}

.fields-column {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.field-row {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.field-row-split {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.field-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--c-text-2);
}

.label-with-action {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.neu-input {
  width: 100%;
  box-sizing: border-box;
  padding: 9px 12px;
  border-radius: var(--r-md, 10px);
  background: var(--c-bg-0);
  color: var(--c-text-1);
  border: 1px solid rgba(255, 255, 255, 0.05);
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark), inset -2px -2px 4px var(--sh-inset-light);
  font-size: 13px;
  font-family: inherit;
  outline: none;
}

.neu-input:focus {
  border-color: rgba(34, 197, 94, 0.45);
}

.neu-textarea {
  resize: vertical;
  min-height: 56px;
}

.auto-draft-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: var(--r-full, 9999px);
  border: 1px solid rgba(34, 197, 94, 0.35);
  background: rgba(34, 197, 94, 0.14);
  color: var(--c-accent-light, #00E676);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease, box-shadow 0.15s ease;
}

.auto-draft-btn:hover:not(:disabled) {
  background: rgba(34, 197, 94, 0.24);
  box-shadow: 0 0 12px var(--c-accent-glow);
}

.auto-draft-btn:active:not(:disabled) {
  transform: scale(0.96);
}

.auto-draft-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.builder-tabs {
  display: flex;
  gap: 8px;
}

.builder-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border-radius: var(--r-md, 10px);
  background: var(--c-bg-2);
  color: var(--c-text-2);
  border: 1px solid rgba(255, 255, 255, 0.04);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 4px 4px 8px var(--sh-dark), -2px -2px 4px var(--sh-light);
}

.builder-tab.active {
  color: var(--c-accent);
  background: var(--c-bg-1);
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark), inset -2px -2px 4px var(--sh-inset-light), 0 0 10px rgba(34, 197, 94, 0.18);
}

.tab-count {
  padding: 1px 7px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-3);
  color: var(--c-text-1);
  font-size: 11px;
}

.pool-container {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.pool-search-bar {
  position: relative;
  display: flex;
  align-items: center;
}

.search-ico {
  position: absolute;
  left: 12px;
  color: var(--c-text-3);
}

.pool-search-input {
  width: 100%;
  padding: 9px 12px 9px 34px;
  border-radius: var(--r-md, 10px);
  background: var(--c-bg-0);
  color: var(--c-text-1);
  border: 1px solid rgba(255, 255, 255, 0.05);
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark);
  font-size: 13px;
  outline: none;
}

.tracks-scroll {
  max-height: 240px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-right: 4px;
}

.builder-track-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 10px;
  border-radius: var(--r-md, 10px);
  background: var(--c-bg-2);
  border: 1px solid rgba(255, 255, 255, 0.03);
}

.builder-track-row.is-playing {
  background: rgba(34, 197, 94, 0.08);
  border-color: rgba(34, 197, 94, 0.35);
}

.pool-row {
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.pool-row:hover {
  background: var(--c-bg-3);
}

.pool-row.added {
  background: rgba(34, 197, 94, 0.08);
  border-color: rgba(34, 197, 94, 0.25);
}

.row-num {
  width: 20px;
  text-align: center;
  font-size: 12px;
  color: var(--c-text-3);
  font-family: var(--font-mono);
}

.row-cover {
  position: relative;
  width: 34px;
  height: 34px;
  padding: 0;
  border: none;
  border-radius: 6px;
  overflow: hidden;
  background: var(--c-bg-3);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-3);
  flex-shrink: 0;
}

.play-cover-btn {
  cursor: pointer;
}

.row-cover img {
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

.row-cover:hover .cover-play-overlay,
.row-cover.is-playing .cover-play-overlay {
  opacity: 1;
}

.row-cover.is-playing {
  box-shadow: 0 0 0 1.5px var(--c-accent);
}

.row-info {
  flex: 1;
  min-width: 0;
}

.row-title-line {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.row-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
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

.preview-btn.active {
  color: var(--c-accent);
  background: rgba(34, 197, 94, 0.16);
  border-color: rgba(34, 197, 94, 0.4);
}

.row-sub {
  font-size: 11px;
  color: var(--c-text-2);
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.reason-pill {
  padding: 1px 6px;
  border-radius: 6px;
  background: rgba(34, 197, 94, 0.15);
  color: var(--c-accent);
  font-size: 10px;
}

.album-hint {
  color: var(--c-text-3);
}

.row-dur {
  font-size: 12px;
  color: var(--c-text-3);
  font-family: var(--font-mono);
}

.row-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}

.icon-action,
.toggle-add-btn {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.04);
  background: var(--c-bg-3);
  color: var(--c-text-2);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.icon-action:hover:not(:disabled) {
  color: var(--c-text-1);
  background: var(--c-bg-4);
}

.icon-action.danger:hover {
  color: var(--c-error);
}

.icon-action:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.toggle-add-btn.active {
  background: var(--c-accent);
  color: var(--c-accent-text, #041208);
}

.empty-box {
  padding: 28px 16px;
  text-align: center;
  color: var(--c-text-2);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.empty-ico {
  color: var(--c-text-3);
  opacity: 0.6;
}

.empty-box p {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
}

.empty-hint {
  font-size: 12px;
  color: var(--c-text-3);
  max-width: 340px;
}

.error-banner {
  margin: 0;
  padding: 8px 12px;
  border-radius: var(--r-md, 10px);
  background: rgba(239, 68, 68, 0.14);
  border: 1px solid rgba(239, 68, 68, 0.3);
  color: #FCA5A5;
  font-size: 12px;
}

.builder-footer {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 20px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  background: var(--c-bg-2);
}

.footer-spacer {
  flex: 1;
}

.btn-secondary,
.btn-primary,
.btn-danger-ghost {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 9px 14px;
  border-radius: var(--r-md, 10px);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid rgba(255, 255, 255, 0.06);
}

.btn-secondary {
  background: var(--c-bg-3);
  color: var(--c-text-1);
  box-shadow: 3px 3px 6px var(--sh-dark), -2px -2px 4px var(--sh-light);
}

.btn-secondary:hover:not(:disabled) {
  background: var(--c-bg-4);
}

.btn-primary {
  background: var(--c-accent);
  color: var(--c-accent-text, #041208);
  border: none;
  box-shadow: 4px 4px 10px var(--sh-dark), 0 0 14px var(--c-accent-glow);
}

.btn-primary:hover:not(:disabled) {
  background: var(--c-accent-light);
}

.btn-primary:active:not(:disabled),
.btn-secondary:active:not(:disabled) {
  transform: scale(0.97);
}

.btn-primary:disabled,
.btn-secondary:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.btn-danger-ghost {
  background: transparent;
  border-color: rgba(239, 68, 68, 0.25);
  color: #F87171;
}

.btn-danger-ghost:hover {
  background: rgba(239, 68, 68, 0.14);
}

.spinner-sm {
  width: 18px;
  height: 18px;
  border: 2px solid rgba(255, 255, 255, 0.15);
  border-top-color: var(--c-accent);
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}
</style>
