<template>
  <div v-if="show" class="modal-overlay" @click.self="$emit('close')">
    <div class="modal edit-playlist-modal">
      <!-- Header -->
      <div class="edit-header">
        <div class="edit-header-title">
          <h2>Редактирование</h2>
          <span v-if="isSystem" class="system-badge-pill" title="Системный плейлист Minecraft">
            <Lock :size="11" />
            <span>Системный</span>
          </span>
        </div>
        <button class="close-modal-btn" @click="$emit('close')"><X :size="20" /></button>
      </div>
      
      <!-- Playlist cover, name and settings -->
      <div class="edit-settings">
        <div class="cover-uploader">
          <div class="cover-preview-box" :class="{ 'is-locked-box': isSystem }">
            <img v-if="currentCoverUrl" :src="currentCoverUrl" alt="Cover" class="cover-preview-img" />
            <div v-else class="cover-placeholder-box">
              <ImageIcon :size="22" />
            </div>
            <div v-if="coverLoading" class="cover-spinner-overlay">
              <div class="search-spinner-inline"></div>
            </div>
            <div v-if="isSystem" class="cover-lock-watermark" title="Обложка защищена и формируется автоматически">
              <Lock :size="13" />
            </div>
          </div>
          <div v-if="isSystem" class="cover-system-badge" title="Обложка защищена">
            <span>Обложка</span>
          </div>
          <div v-else class="cover-action-buttons">
            <button type="button" class="cover-btn upload" @click="triggerFileInput" :disabled="coverLoading" title="Загрузить обложку">
              <Upload :size="13" />
              <span>{{ customCoverUrl ? 'Заменить' : 'Обложка' }}</span>
            </button>
            <button v-if="customCoverUrl" type="button" class="cover-btn remove" @click="removeCover" :disabled="coverLoading" title="Сбросить на коллаж">
              <Trash2 :size="13" />
            </button>
            <input
              ref="fileInputRef"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              class="hidden-cover-input"
              @change="handleCoverFileChange"
            />
          </div>
        </div>

        <div class="edit-details">
          <div class="edit-name-wrapper" :class="{ 'is-locked': isSystem }">
            <input
              v-model="name"
              type="text"
              placeholder="Название плейлиста"
              class="edit-name-input"
              :disabled="isSystem"
              :title="isSystem ? 'Имя системного плейлиста нельзя изменить' : ''"
            />
            <span v-if="isSystem" class="name-lock-badge" title="Имя защищено от изменений">
              <Lock :size="14" />
            </span>
          </div>
          <div class="edit-options">
            <label class="checkbox-label compact">
              <input type="checkbox" v-model="isPublic" />
              <span>Публичный</span>
            </label>
            <span v-if="isSystem" class="system-field-hint">
              Аватар и имя зафиксированы
            </span>
          </div>
        </div>
      </div>
      
      <!-- Navigation Tabs -->
      <div class="edit-nav-tabs">
        <button
          type="button"
          class="edit-nav-tab"
          :class="{ active: activeTab === 'current' }"
          @click="switchToCurrent"
        >
          <ListMusic :size="15" />
          <span>В плейлисте</span>
          <span class="tab-badge">{{ tracks.length }}</span>
        </button>

        <button
          type="button"
          class="edit-nav-tab add-tab"
          :class="{ active: activeTab === 'add' }"
          @click="switchToAdd"
        >
          <Plus :size="15" />
          <span>Добавить треки</span>
        </button>
      </div>

      <!-- Search input in Add tab -->
      <div v-if="activeTab === 'add'" class="search-input-wrapper">
        <SearchBar
          v-model="searchQuery"
          placeholder="Поиск по медиатеке..."
          :loading="searching"
          @input="debouncedSearch"
          @clear="clearSearch"
        />
      </div>
      
      <!-- Content area -->
      <div class="edit-content" ref="scrollContentRef">
        <!-- Tab 1: Current playlist tracks -->
        <div v-if="activeTab === 'current'" class="current-tracks">
          <div class="tracks-header-row">
            <div class="section-label">Треки в плейлисте ({{ tracks.length }})</div>
            <button type="button" class="btn-quick-add" @click="switchToAdd">
              <Plus :size="13" />
              <span>Добавить треки</span>
            </button>
          </div>

          <div v-if="tracks.length" class="tracks-editor">
            <EditableTrackItem
              v-for="(track, index) in tracks"
              :key="'edit-' + track.id"
              :track="track"
              :index="index"
              :isDragging="dragIndex === index"
              :isDragOver="dragOverIndex === index"
              @dragstart="handleDragStart($event, index)"
              @dragend="handleDragEnd"
              @dragover="handleDragOver($event, index)"
              @drop="onDrop($event, index)"
              @handleTouchStart="handleTouchStart($event, index)"
              @handleTouchMove="handleTouchMove"
              @handleTouchEnd="onTouchEnd"
              @remove="removeTrackFromList(track, index)"
            />
          </div>
          <div v-else class="empty-playlist-hint">
            <span><Music :size="32" /></span>
            <p>В плейлисте пока нет треков</p>
            <button type="button" class="empty-add-cta" @click="switchToAdd">
              <Plus :size="15" />
              <span>Выбрать треки из медиатеки</span>
            </button>
          </div>
        </div>

        <!-- Tab 2: Add tracks from library -->
        <div v-else class="add-tracks-view">
          <div class="section-label">
            {{ searchQuery ? `Результаты поиска (${librarySearchTotal})` : `Моя медиатека (${librarySearchTotal})` }}
          </div>

          <div v-if="librarySearchItems.length > 0" class="search-results">
            <TrackSearchItem
              v-for="track in librarySearchItems"
              :key="'lib-' + track.id"
              :track="track"
              :isInPlaylist="isTrackInPlaylist(track.id)"
              :isAdding="addingTrackId === track.id"
              :isRemoving="removingTrackId === track.id"
              @add="addTrack"
              @remove="removeTrack"
            />
            <!-- Infinite scroll trigger for library search -->
            <div ref="searchLoadTrigger" v-if="hasMoreSearchResults" class="load-trigger"></div>
            <TrackSkeleton v-for="i in searchSkeletonCount" :key="'search-skel-' + i" />
            <!-- Spacer for full scroll height of remaining library results -->
            <div
              v-if="librarySearchTotal - librarySearchItems.length > 0"
              class="scroll-spacer"
              :style="{ height: (librarySearchTotal - librarySearchItems.length) * 54 + 'px' }"
            ></div>
          </div>
          
          <div v-else-if="!searching" class="no-results search-empty-modal">
            <p v-if="searchQuery">В медиатеке ничего не найдено по запросу «{{ searchQuery }}»</p>
            <p v-else>В вашей медиатеке пока нет треков</p>
            <button type="button" class="btn-global-search-modal" @click="goToGlobalSearch">
              <Search :size="14" />
              <span>Искать в глобальном поиске</span>
            </button>
          </div>

          <div v-else class="loading-skeletons">
            <TrackSkeleton v-for="i in 5" :key="'init-skel-' + i" />
          </div>
        </div>
      </div>
      
      <!-- Footer -->
      <div class="edit-footer" :class="{ 'is-system-footer': isSystem }">
        <div v-if="isSystem" class="system-footer-note">
          <Lock :size="13" />
          <span>Системный плейлист</span>
        </div>
        <button 
          v-else
          class="delete-playlist-btn" 
          :class="{ 'confirm-state': deleteConfirmPending }"
          @click="handleDeleteClick"
        >
          <Trash2 :size="16" />
          <span class="delete-text">{{ deleteConfirmPending ? 'Точно удалить?' : 'Удалить плейлист' }}</span>
        </button>
        <button 
          class="save-btn" 
          v-smooth-size
          @click="save"
          :disabled="(!name.trim() && !isSystem) || saving"
        >
          <span v-if="saving">Сохранение...</span>
          <span v-else>Сохранить</span>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { usePlayerStore } from '@/stores/player'
import { useLibraryStore } from '@/stores/library'
import { useDragReorder } from '@/composables/useDragReorder'
import { useVirtualScroll } from '@/composables/useVirtualScroll'
import { playlistsApi } from '@/api/client'
import api from '@/api/client'
import TrackSearchItem from './TrackSearchItem.vue'
import EditableTrackItem from './EditableTrackItem.vue'
import TrackSkeleton from './TrackSkeleton.vue'
import SearchBar from './ui/SearchBar.vue'
import { X, Music, Upload, Trash2, Search, Image as ImageIcon, Lock, Plus, ListMusic } from 'lucide-vue-next'
import { getCoverUrl, CoverSize } from '@/utils'
import { useAuthStore } from '@/stores/auth'
import { useUIStore } from '@/stores/ui'

const props = defineProps({
  show: Boolean,
  playlist: Object
})

const emit = defineEmits(['close', 'save', 'delete', 'update:tracks'])

const playerStore = usePlayerStore()
const libraryStore = useLibraryStore()
const authStore = useAuthStore()
const uiStore = useUIStore()

// Form state
const name = ref('')
const isPublic = ref(false)
const tracks = ref([])
const saving = ref(false)

const isSystem = computed(() => Boolean(props.playlist?.is_system || props.playlist?.system_type === 'minecraft' || props.playlist?.system_type === 'minecraft_main'))

// Navigation tabs: 'current' | 'add'
const activeTab = ref('current')

const switchToAdd = async () => {
  activeTab.value = 'add'
  if (librarySearchItems.value.length === 0 && !librarySearchLoading.value) {
    await resetLibrarySearch()
  }
}

const switchToCurrent = () => {
  activeTab.value = 'current'
}

const scrollContentRef = ref(null)

// Delete confirmation (double-click pattern)
const deleteConfirmPending = ref(false)
let deleteConfirmTimer = null

const handleDeleteClick = () => {
  if (deleteConfirmPending.value) {
    // Second click — confirm deletion
    clearTimeout(deleteConfirmTimer)
    deleteConfirmPending.value = false
    emit('delete')
  } else {
    // First click — enter confirm state
    deleteConfirmPending.value = true
    deleteConfirmTimer = setTimeout(() => {
      deleteConfirmPending.value = false
    }, 3000)
  }
}

const router = useRouter()
const searchQuery = ref('')

// Infinite scroll for library search results
const {
  items: librarySearchItems,
  total: librarySearchTotal,
  hasMore: hasMoreSearchResults,
  loading: librarySearchLoading,
  loadTriggerRef: searchLoadTrigger,
  loadingSkeletonCount: searchSkeletonCount,
  reset: resetLibrarySearch,
  clear: clearLibrarySearch,
} = useVirtualScroll({
  fetchFn: async ({ offset, limit }) => {
    const page = Math.floor(offset / limit) + 1
    const res = await api.get('/library', {
      params: { search: searchQuery.value, per_page: limit, page }
    })
    return { items: res.data.items || [], total: res.data.total || 0 }
  },
  limit: 30,
  immediate: false,
  scrollContainer: scrollContentRef,
  skeletonCount: 4
})

// Computed search state
const searching = computed(() => librarySearchLoading.value)

// Debounced search: library via virtual scroll
let searchDebounceTimer = null
const debouncedSearch = () => {
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer)
  searchDebounceTimer = setTimeout(async () => {
    const query = searchQuery.value.trim()
    if (!query) {
      clearLibrarySearch()
      return
    }
    await resetLibrarySearch()
  }, 300)
}

const clearSearch = () => {
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer)
  searchQuery.value = ''
  clearLibrarySearch()
}

const goToGlobalSearch = () => {
  const q = searchQuery.value.trim()
  emit('close')
  if (q) {
    router.push({ path: '/search', query: { q } })
  }
}

const addingTrackId = ref(null)
const removingTrackId = ref(null)

// Reorder & Touch handlers
const onTracksReorder = async (reordered) => {
  tracks.value = reordered
  emit('update:tracks', reordered)
  try {
    await playlistsApi.reorder(props.playlist.id, reordered.map(t => t.id))
  } catch (error) {
    console.error('Failed to reorder tracks:', error)
    uiStore.toast.error('Ошибка', 'Не удалось сохранить порядок треков')
  }
}

const {
  dragIndex,
  dragOverIndex,
  handleDragStart,
  handleDragEnd,
  handleDragOver,
  handleDrop,
  handleTouchStart,
  handleTouchMove,
  handleTouchEnd
} = useDragReorder()

const onDrop = async (event, toIndex) => {
  const reordered = await handleDrop(event, toIndex, tracks.value)
  if (reordered) {
    await onTracksReorder(reordered)
  }
}

const onTouchEnd = async () => {
  const reordered = await handleTouchEnd(tracks.value)
  if (reordered) {
    await onTracksReorder(reordered)
  }
}

// Cover management
const customCoverUrl = ref(null)
const coverLoading = ref(false)
const fileInputRef = ref(null)

const currentCoverUrl = computed(() => {
  if (customCoverUrl.value) {
    return getCoverUrl(customCoverUrl.value, CoverSize.MEDIUM)
  }
  if (props.playlist?.custom_cover_url) {
    return getCoverUrl(props.playlist.custom_cover_url, CoverSize.MEDIUM)
  }
  if (props.playlist?.cover_url) {
    return getCoverUrl(props.playlist.cover_url, CoverSize.MEDIUM)
  }
  if (props.playlist?.covers?.length) {
    return getCoverUrl(props.playlist.covers[0], CoverSize.MEDIUM)
  }
  return null
})

const triggerFileInput = () => {
  if (isSystem.value) return
  fileInputRef.value?.click()
}

const handleCoverFileChange = async (e) => {
  if (isSystem.value) return
  const file = e.target.files?.[0]
  if (!file) return
  if (!file.type.startsWith('image/')) {
    uiStore.toast.error('Ошибка', 'Выберите файл изображения (JPG, PNG, WebP)')
    return
  }
  coverLoading.value = true
  try {
    const res = await playlistsApi.uploadCover(props.playlist.id, file)
    customCoverUrl.value = res.data.custom_cover_url
    await libraryStore.notifyPlaylistChange(props.playlist.id)
    uiStore.toast.success('Успешно', 'Обложка плейлиста обновлена')
  } catch (error) {
    console.error('Failed to upload cover:', error)
    uiStore.toast.error('Ошибка', 'Не удалось загрузить обложку')
  } finally {
    coverLoading.value = false
    if (fileInputRef.value) fileInputRef.value.value = ''
  }
}

const removeCover = async () => {
  if (isSystem.value) return
  coverLoading.value = true
  try {
    await playlistsApi.deleteCover(props.playlist.id)
    customCoverUrl.value = null
    await libraryStore.notifyPlaylistChange(props.playlist.id)
    uiStore.toast.success('Успешно', 'Обложка сброшена на коллаж треков')
  } catch (error) {
    console.error('Failed to delete cover:', error)
    uiStore.toast.error('Ошибка', 'Не удалось удалить обложку')
  } finally {
    coverLoading.value = false
  }
}

// Watch for playlist changes
watch(() => props.playlist, (pl) => {
  if (pl && !props.show) {
    name.value = pl.name || ''
    isPublic.value = pl.is_public || false
    customCoverUrl.value = pl.custom_cover_url || null
    tracks.value = [...(pl.tracks || [])]
  }
}, { immediate: true })

watch(() => props.show, async (show) => {
  if (show && props.playlist) {
    name.value = props.playlist.name || ''
    isPublic.value = props.playlist.is_public || false
    customCoverUrl.value = props.playlist.custom_cover_url || null
    tracks.value = [...(props.playlist.tracks || [])]
    if (tracks.value.length === 0) {
      activeTab.value = 'add'
      await resetLibrarySearch()
    } else {
      activeTab.value = 'current'
    }
  }
  if (!show) {
    activeTab.value = 'current'
    clearSearch()
    clearLibrarySearch()
    deleteConfirmPending.value = false
    if (deleteConfirmTimer) clearTimeout(deleteConfirmTimer)
  }
})

// Track management
const isTrackInPlaylist = (trackId) => tracks.value.some(t => t.id === trackId)

const addTrack = async (track) => {
  if (addingTrackId.value) return
  addingTrackId.value = track.id
  try {
    await playlistsApi.addTrack(props.playlist.id, track.id)
    tracks.value.push(track)
    emit('update:tracks', tracks.value)
    await libraryStore.notifyPlaylistChange(props.playlist.id)
    uiStore.toast.success('Добавлено', `Трек "${track.title || 'Без названия'}" добавлен`)
  } catch (error) {
    console.error('Failed to add track:', error)
    const msg = error.response?.data?.detail || 'Не удалось добавить трек'
    uiStore.toast.error('Ошибка', msg)
  } finally {
    addingTrackId.value = null
  }
}

const removeTrack = async (track) => {
  if (removingTrackId.value) return
  removingTrackId.value = track.id
  try {
    await playlistsApi.removeTrack(props.playlist.id, track.id)
    tracks.value = tracks.value.filter(t => t.id !== track.id)
    emit('update:tracks', tracks.value)
    await libraryStore.notifyPlaylistChange(props.playlist.id)
    uiStore.toast.success('Удалено', 'Трек убран из плейлиста')
  } catch (error) {
    console.error('Failed to remove track:', error)
    uiStore.toast.error('Ошибка', 'Не удалось удалить трек')
  } finally {
    removingTrackId.value = null
  }
}

const removeTrackFromList = async (track, index) => {
  try {
    await playlistsApi.removeTrack(props.playlist.id, track.id)
    const idx = tracks.value.findIndex(t => t.id === track.id)
    if (idx !== -1) tracks.value.splice(idx, 1)
    emit('update:tracks', tracks.value)
    await libraryStore.notifyPlaylistChange(props.playlist.id)
    uiStore.toast.success('Удалено', 'Трек убран из плейлиста')
  } catch (error) {
    console.error('Failed to remove track:', error)
    uiStore.toast.error('Ошибка', 'Не удалось удалить трек')
  }
}

// Save
const save = async () => {
  const targetName = isSystem.value ? (props.playlist?.name || name.value.trim()) : name.value.trim()
  if (!targetName || saving.value) return
  saving.value = true
  try {
    const payload = {
      is_public: isPublic.value
    }
    if (!isSystem.value) {
      payload.name = targetName
    } else {
      payload.name = props.playlist?.name || targetName
    }

    const response = await libraryStore.updatePlaylist(props.playlist.id, payload)

    if (tracks.value.length > 0) {
      await playlistsApi.reorder(props.playlist.id, tracks.value.map(t => t.id))
    }
    
    emit('save', { 
      name: payload.name, 
      isPublic: isPublic.value, 
      covers: response?.covers || [],
      customCoverUrl: customCoverUrl.value,
      tracks: [...tracks.value]
    })
  } catch (error) {
    console.error('Failed to save:', error)
    uiStore.toast.error('Ошибка', 'Не удалось сохранить плейлист')
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.78);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: var(--z-modal, 1200);
  padding: 16px;
}

.edit-playlist-modal {
  background: var(--c-bg-1);
  border-radius: var(--r-xl);
  border: var(--border-neu);
  box-shadow:
    12px 12px 32px rgba(0, 0, 0, 0.85),
    -4px -4px 12px var(--sh-light);
  height: 85vh;
  max-height: 720px;
  min-height: 420px;
  width: calc(100% - 32px);
  max-width: 500px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

@media (max-width: 480px) {
  .modal-overlay {
    padding: 0;
  }

  .edit-playlist-modal {
    width: 100%;
    height: 100%;
    max-height: none;
    min-height: 100%;
    border-radius: 0;
    border: none;
    box-shadow: none;
  }
}

@media (max-height: 600px) {
  .modal-overlay {
    padding: 0;
  }

  .edit-playlist-modal {
    height: 100%;
    max-height: none;
    min-height: 100%;
    border-radius: 0;
    border: none;
  }
}

@media (min-width: 600px) {
  .edit-playlist-modal {
    width: 85vw;
    max-width: 520px;
  }
}

@media (min-width: 900px) {
  .edit-playlist-modal {
    width: 52vw;
    max-width: 720px;
    height: 82vh;
    max-height: 760px;
  }
}

/* Header */
.edit-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px 12px;
  background: var(--c-bg-1);
  flex-shrink: 0;
}

.edit-header-title {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.edit-header-title h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
  color: var(--c-text-1);
  letter-spacing: -0.01em;
}

.system-badge-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 9px;
  font-size: 11px;
  font-weight: 600;
  border-radius: var(--r-full);
  background: rgba(29, 185, 84, 0.12);
  color: var(--c-accent);
  border: var(--border-neu-glow);
  white-space: nowrap;
}

.close-modal-btn {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: var(--c-bg-2);
  border: var(--border-neu);
  color: var(--c-text-2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow:
    4px 4px 8px var(--sh-dark),
    -2px -2px 5px var(--sh-light);
  transition: transform 0.15s ease, color 0.15s ease, box-shadow 0.15s ease;
}

.close-modal-btn:hover {
  color: var(--c-text-1);
}

.close-modal-btn:active {
  transform: scale(0.94);
  box-shadow:
    inset 2px 2px 5px var(--sh-inset-dark),
    inset -1px -1px 3px var(--sh-inset-light);
}

/* Settings Card */
.edit-settings {
  margin: 4px 20px 12px;
  padding: 14px;
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 14px;
  background: var(--c-bg-2);
  border-radius: var(--r-lg);
  border: var(--border-neu);
  box-shadow:
    5px 5px 12px var(--sh-dark),
    -2px -2px 6px var(--sh-light);
  flex-shrink: 0;
}

.cover-uploader {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.cover-preview-box {
  width: 68px;
  height: 68px;
  border-radius: var(--r-md);
  overflow: hidden;
  background: var(--c-bg-0);
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  border: var(--border-neu);
  box-shadow:
    4px 4px 10px var(--sh-dark),
    -2px -2px 5px var(--sh-light);
}

.cover-preview-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cover-placeholder-box {
  color: var(--c-text-3);
  display: flex;
  align-items: center;
  justify-content: center;
}

.cover-spinner-overlay {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.65);
  display: flex;
  align-items: center;
  justify-content: center;
}

.cover-action-buttons {
  display: flex;
  align-items: center;
  gap: 6px;
}

.cover-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  font-size: 11px;
  font-weight: 600;
  border-radius: var(--r-sm);
  border: var(--border-neu);
  background: var(--c-bg-3);
  color: var(--c-text-1);
  cursor: pointer;
  box-shadow:
    2px 2px 5px var(--sh-dark),
    -1px -1px 3px var(--sh-light);
  transition: transform 0.15s ease, background 0.15s ease, box-shadow 0.15s ease;
}

.cover-btn:hover:not(:disabled) {
  background: var(--c-bg-4);
}

.cover-btn:active:not(:disabled) {
  transform: scale(0.95);
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark),
    inset -1px -1px 2px var(--sh-inset-light);
}

.cover-btn.remove {
  color: var(--c-error);
  padding: 5px 7px;
}

.hidden-cover-input {
  display: none;
}

.cover-preview-box.is-locked-box {
  border-color: rgba(255, 255, 255, 0.08);
}

.cover-lock-watermark {
  position: absolute;
  bottom: 4px;
  right: 4px;
  width: 20px;
  height: 20px;
  border-radius: var(--r-xs);
  background: rgba(13, 13, 13, 0.88);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-accent);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.cover-system-badge {
  font-size: 11px;
  color: var(--c-text-3);
  font-weight: 500;
  text-align: center;
}

.edit-details {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.edit-name-wrapper {
  position: relative;
  display: flex;
  align-items: center;
  width: 100%;
}

.edit-name-input {
  width: 100%;
  padding: 10px 14px;
  background: var(--c-bg-0);
  border: var(--border-neu-inset);
  border-radius: var(--r-md);
  color: var(--c-text-1);
  font-size: 15px;
  font-weight: 500;
  box-shadow:
    inset 3px 3px 7px var(--sh-inset-dark),
    inset -2px -2px 4px var(--sh-inset-light);
  transition: box-shadow 0.2s ease;
}

.edit-name-input::placeholder {
  color: var(--c-text-3);
}

.edit-name-input:focus {
  outline: none;
  box-shadow:
    inset 3px 3px 7px var(--sh-inset-dark),
    inset -2px -2px 4px var(--sh-inset-light),
    0 0 0 2px var(--c-accent-glow);
}

.edit-name-wrapper.is-locked .edit-name-input {
  padding-right: 36px;
  opacity: 0.75;
  color: var(--c-text-2);
  cursor: not-allowed;
}

.name-lock-badge {
  position: absolute;
  right: 12px;
  color: var(--c-text-3);
  display: flex;
  align-items: center;
  justify-content: center;
  pointer-events: none;
}

.edit-options {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.system-field-hint {
  font-size: 11px;
  color: var(--c-text-3);
}

.checkbox-label {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  color: var(--c-text-2);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  user-select: none;
}

.checkbox-label.compact input[type="checkbox"] {
  appearance: none;
  width: 40px;
  height: 22px;
  background: var(--c-bg-0);
  border: var(--border-neu-inset);
  border-radius: var(--r-full);
  position: relative;
  cursor: pointer;
  box-shadow:
    inset 2px 2px 5px var(--sh-inset-dark),
    inset -1px -1px 3px var(--sh-inset-light);
  transition: background 0.2s ease, box-shadow 0.2s ease;
}

.checkbox-label.compact input[type="checkbox"]::before {
  content: '';
  position: absolute;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--c-text-2);
  top: 2px;
  left: 2px;
  box-shadow: 1px 1px 3px rgba(0, 0, 0, 0.6);
  transition: transform 0.2s cubic-bezier(0.4, 0, 0.2, 1), background 0.2s ease;
}

.checkbox-label.compact input[type="checkbox"]:checked {
  background: var(--c-accent);
  border-color: rgba(29, 185, 84, 0.4);
  box-shadow:
    inset 1px 1px 3px rgba(0, 0, 0, 0.35),
    0 0 10px rgba(29, 185, 84, 0.35);
}

.checkbox-label.compact input[type="checkbox"]:checked::before {
  transform: translateX(18px);
  background: #fff;
}

/* Segmented Navigation Tabs */
.edit-nav-tabs {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 20px 10px;
  padding: 4px;
  background: var(--c-bg-0);
  border-radius: var(--r-lg);
  border: var(--border-neu-inset);
  box-shadow:
    inset 3px 3px 7px var(--sh-inset-dark),
    inset -2px -2px 5px var(--sh-inset-light);
  flex-shrink: 0;
}

.edit-nav-tab {
  flex: 1;
  min-width: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 9px 10px;
  border-radius: var(--r-md);
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  border: 1px solid transparent;
  background: transparent;
  color: var(--c-text-2);
  cursor: pointer;
  transition: all 0.2s ease;
}

.edit-nav-tab:hover:not(.active) {
  color: var(--c-text-1);
}

.edit-nav-tab.active {
  background: var(--c-bg-2);
  color: var(--c-accent);
  border-color: rgba(29, 185, 84, 0.25);
  box-shadow:
    3px 3px 8px var(--sh-dark),
    -1px -1px 4px var(--sh-light),
    0 0 12px rgba(29, 185, 84, 0.12);
}

.edit-nav-tab.add-tab:not(.active) {
  color: var(--c-accent);
  opacity: 0.85;
}

.edit-nav-tab.add-tab:not(.active):hover {
  opacity: 1;
}

.tab-badge {
  background: var(--c-bg-3);
  color: var(--c-text-1);
  font-size: 11px;
  font-weight: 700;
  padding: 1px 7px;
  border-radius: var(--r-full);
  font-variant-numeric: tabular-nums;
}

.edit-nav-tab.active .tab-badge {
  background: rgba(29, 185, 84, 0.16);
  color: var(--c-accent);
}

/* Search Bar */
.search-input-wrapper {
  padding: 2px 20px 10px;
  flex-shrink: 0;
}

.search-input-wrapper :deep(.search-bar) {
  margin-bottom: 0;
}

/* Scrollable Content */
.edit-content {
  flex: 1;
  overflow-y: auto;
  padding: 0 20px;
}

.tracks-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  padding-top: 4px;
}

.section-label {
  font-size: 11px;
  font-weight: 700;
  color: var(--c-text-3);
  text-transform: uppercase;
  letter-spacing: 0.6px;
  margin-bottom: 10px;
  padding-top: 4px;
}

.tracks-header-row .section-label {
  margin-bottom: 0;
  padding-top: 0;
}

.btn-quick-add {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 12px;
  border-radius: var(--r-full);
  background: rgba(29, 185, 84, 0.12);
  border: var(--border-neu-glow);
  color: var(--c-accent);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-quick-add:hover {
  background: var(--c-accent);
  color: var(--c-accent-text, #000);
  box-shadow: 0 0 12px var(--c-accent-glow);
}

.empty-add-cta {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-top: 14px;
  padding: 10px 20px;
  border-radius: var(--r-full);
  background: var(--c-accent);
  color: var(--c-accent-text, #000);
  font-size: 13px;
  font-weight: 700;
  border: none;
  cursor: pointer;
  box-shadow:
    4px 4px 10px var(--sh-dark),
    0 0 14px var(--c-accent-glow);
  transition: transform 0.15s ease;
}

.empty-add-cta:hover {
  transform: scale(1.03);
}

.empty-add-cta:active {
  transform: scale(0.97);
}

.loading-skeletons {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.search-results, .current-tracks {
  padding-bottom: 16px;
}

.no-results {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px 16px;
  color: var(--c-text-3);
}

.search-empty-modal {
  flex-direction: column;
  gap: 12px;
  text-align: center;
  font-size: 13px;
}

.btn-global-search-modal {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 9px 18px;
  border-radius: var(--r-full);
  background: rgba(29, 185, 84, 0.14);
  border: var(--border-neu-glow);
  color: var(--c-accent);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-global-search-modal:hover {
  background: var(--c-accent);
  color: var(--c-accent-text, #000);
}

.empty-playlist-hint {
  text-align: center;
  padding: 36px 16px;
  color: var(--c-text-3);
}

.empty-playlist-hint span {
  display: block;
  margin-bottom: 10px;
  color: var(--c-text-3);
}

.empty-playlist-hint p {
  margin: 0;
  font-size: 14px;
}

/* Footer */
.edit-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 20px;
  padding-bottom: calc(14px + env(safe-area-inset-bottom, 0px));
  border-top: 1px solid rgba(255, 255, 255, 0.04);
  background: var(--c-bg-2);
  box-shadow: 0 -4px 16px rgba(0, 0, 0, 0.45);
  flex-shrink: 0;
}

.system-footer-note {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--c-text-3);
}

.delete-playlist-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 10px 14px;
  background: var(--c-bg-3);
  border: var(--border-neu);
  border-radius: var(--r-md);
  color: var(--c-text-2);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  box-shadow:
    3px 3px 8px var(--sh-dark),
    -1px -1px 4px var(--sh-light);
  transition: all 0.15s ease;
}

.delete-playlist-btn:hover {
  color: var(--c-error);
  border-color: rgba(244, 67, 54, 0.35);
}

.delete-playlist-btn:active {
  transform: scale(0.96);
  box-shadow:
    inset 2px 2px 5px var(--sh-inset-dark),
    inset -1px -1px 3px var(--sh-inset-light);
}

.delete-playlist-btn.confirm-state {
  border-color: var(--c-error);
  color: #fff;
  background: var(--c-error);
  box-shadow: 0 0 14px rgba(244, 67, 54, 0.4);
  animation: pulse-danger 0.3s ease;
}

@keyframes pulse-danger {
  0% { transform: scale(1); }
  50% { transform: scale(1.04); }
  100% { transform: scale(1); }
}

.save-btn {
  padding: 11px 24px;
  background: linear-gradient(135deg, var(--c-accent-light) 0%, var(--c-accent) 100%);
  border: none;
  border-radius: var(--r-md);
  color: var(--c-accent-text, #000);
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  margin-left: auto;
  box-shadow:
    4px 4px 10px var(--sh-dark),
    0 0 16px rgba(29, 185, 84, 0.3);
  transition: transform 0.15s ease, box-shadow 0.15s ease, opacity 0.15s ease;
}

.save-btn:hover:not(:disabled) {
  box-shadow:
    5px 5px 12px var(--sh-dark),
    0 0 20px var(--c-accent-glow);
}

.save-btn:active:not(:disabled) {
  transform: scale(0.96);
}

.save-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
  box-shadow: none;
}

/* Mobile compact styles */
@media (max-width: 480px) {
  .edit-header {
    padding: 14px 16px 10px;
  }

  .edit-header-title h2 {
    font-size: 17px;
  }

  .edit-settings {
    margin: 2px 16px 10px;
    padding: 12px;
    gap: 12px;
  }

  .edit-nav-tabs {
    margin: 0 16px 8px;
  }

  .edit-nav-tab {
    font-size: 12.5px;
    padding: 8px 8px;
    gap: 5px;
  }

  .search-input-wrapper {
    padding: 2px 16px 8px;
  }

  .edit-content {
    padding: 0 16px;
  }

  .edit-footer {
    padding: 12px 16px;
    padding-bottom: calc(12px + env(safe-area-inset-bottom, 0px));
    gap: 10px;
  }

  .delete-playlist-btn {
    padding: 10px 12px;
    font-size: 12.5px;
  }

  .save-btn {
    padding: 10px 20px;
    font-size: 13.5px;
  }
}

/* Very small screens (360px and below) */
@media (max-width: 360px) {
  .edit-header {
    padding: 12px 12px 8px;
  }

  .edit-settings {
    margin: 2px 12px 8px;
    padding: 10px;
    gap: 10px;
  }

  .cover-preview-box {
    width: 60px;
    height: 60px;
  }

  .edit-nav-tabs {
    margin: 0 12px 8px;
  }

  .edit-nav-tab {
    font-size: 12px;
    padding: 7px 6px;
    gap: 4px;
  }

  .search-input-wrapper {
    padding: 2px 12px 8px;
  }

  .edit-content {
    padding: 0 12px;
  }

  .edit-footer {
    padding: 10px 12px;
    padding-bottom: calc(10px + env(safe-area-inset-bottom, 0px));
  }

  .delete-playlist-btn .delete-text {
    display: none;
  }
}
</style>
