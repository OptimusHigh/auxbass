<template>
  <div class="library-artists">
    <!-- Info banner for global scope -->
    <InfoBanner
      v-if="scope === 'global'"
      :icon="User"
      title="Общая коллекция артистов"
      description="Все артисты, доступные в системе"
    />

    <!-- Action Bar: Sort & Expandable Search -->
    <div v-if="!hideToolbar" class="library-toolbar" :class="{ 'search-active': isSearchOpen }">
      <!-- Back button + section title -->
      <div v-if="showBack || title" class="toolbar-title">
        <button
          v-if="showBack"
          class="toolbar-back-btn"
          @click="emit('back')"
          title="Назад в медиатеку"
          aria-label="Назад в медиатеку"
        >
          <ChevronLeft :size="18" />
        </button>
        <h1 v-if="title" class="toolbar-heading">
          <template v-if="effectiveSearchQuery && artistsTotal > 0">
            Найдено <span class="title-count">{{ formatCountRu(artistsTotal) }}</span> {{ pluralizeRu(artistsTotal, 'артист', 'артиста', 'артистов') }}
          </template>
          <template v-else-if="artistsTotal > 0">
            <span class="title-count">{{ formatCountRu(artistsTotal) }}</span> {{ pluralizeRu(artistsTotal, 'артист', 'артиста', 'артистов') }}
          </template>
          <template v-else>{{ title }}</template>
        </h1>
      </div>

      <!-- Sort controls (hidden when search is open) -->
      <div v-if="!isSearchOpen" class="toolbar-controls">
        <SortChips
          :currentOption="currentOption"
          :sortOrder="sortOrder"
          @next="onNextSort"
          @toggle-order="onToggleOrder"
        />
      </div>

      <!-- Expandable Search -->
      <ExpandableSearch
        v-model="localQuery"
        v-model:open="isSearchOpen"
        placeholder="Поиск исполнителей..."
        title="Поиск исполнителей"
        @input="onSearchInput"
        @clear="onSearchClear"
      />
    </div>

    <!-- Spotify-style virtual grid -->
    <VirtualGrid
      ref="virtualGridRef"
      type="artist"
      :fetchFn="fetchArtists"
      :pageSize="30"
      :skeletonCount="12"
      @click="goToArtist"
      @contextmenu="handleContextMenu"
      @update:total="artistsTotal = $event"
    >
      <template #empty>
        <span class="empty-icon"><User :size="48" /></span>
        <template v-if="effectiveSearchQuery || localQuery">
          <h3>Артисты не найдены</h3>
          <p class="empty-subtext">По запросу «{{ localQuery || effectiveSearchQuery }}» среди исполнителей ничего не найдено</p>
          <button 
            type="button" 
            class="btn-global-search" 
            @click="goToGlobalSearch"
          >
            <Search :size="16" />
            <span>Искать в глобальном поиске</span>
          </button>
        </template>
        <p v-else>{{ scope === 'global' ? 'Нет артистов в коллекции' : 'Нет исполнителей' }}</p>
      </template>
    </VirtualGrid>
  </div>
</template>

<script setup>
import { ref, watch, computed, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useSort } from '@/composables'
import { useContextMenu } from '@/composables/useContextMenu'
import SortChips from '@/components/SortChips.vue'
import ExpandableSearch from '@/components/ui/ExpandableSearch.vue'
import VirtualGrid from '@/components/VirtualGrid.vue'
import InfoBanner from '@/components/InfoBanner.vue'
import api, { artistsApi } from '@/api/client'
import { pluralizeRu, formatCountRu } from '@/utils'
import { User, Search, ChevronLeft } from 'lucide-vue-next'

// Universal context menu
const { openMenu } = useContextMenu()

const props = defineProps({
  searchQuery: {
    type: String,
    default: ''
  },
  title: {
    type: String,
    default: ''
  },
  scope: {
    type: String,
    default: 'library',
    validator: v => ['library', 'global'].includes(v)
  },
  showBack: {
    type: Boolean,
    default: true
  },
  hideToolbar: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['back', 'update:searchQuery'])

// localQuery controls the raw input value
const localQuery = ref(props.searchQuery || '')
const isSearchOpen = ref(Boolean(props.searchQuery?.trim()))

// effectiveSearchQuery is the debounced query that drives search results
const effectiveSearchQuery = ref(props.searchQuery || '')
const artistsTotal = ref(0)

let searchDebounceTimer = null
const onSearchInput = () => {
  clearTimeout(searchDebounceTimer)
  searchDebounceTimer = setTimeout(() => {
    const trimmed = (localQuery.value || '').trim()
    effectiveSearchQuery.value = trimmed
    emit('update:searchQuery', trimmed)
  }, 300)
}

const onSearchClear = () => {
  clearTimeout(searchDebounceTimer)
  localQuery.value = ''
  effectiveSearchQuery.value = ''
  emit('update:searchQuery', '')
}

// Watch external prop updates without overwriting active user typing
watch(() => props.searchQuery, (newVal) => {
  const val = newVal || ''
  if (props.hideToolbar) {
    effectiveSearchQuery.value = val.trim()
    return
  }
  if (val !== localQuery.value && val.trim() !== effectiveSearchQuery.value) {
    localQuery.value = val
    effectiveSearchQuery.value = val.trim()
    if (val.trim()) {
      isSearchOpen.value = true
    }
  }
})

const goToGlobalSearch = () => {
  const q = (localQuery.value || effectiveSearchQuery.value || '').trim()
  if (q) {
    router.push({ path: '/search', query: { q } })
  }
}

const router = useRouter()
const virtualGridRef = ref(null)

// Sort state (persisted to localStorage) - separate key per scope
const sortStorageKey = computed(() => 
  props.scope === 'global' ? 'global-artists-sort' : 'library-artists-sort'
)

const { 
  sortBy, 
  sortOrder, 
  currentOption, 
  nextSort, 
  toggleOrder 
} = useSort(sortStorageKey.value, 'artists', { sortBy: 'name', sortOrder: 'asc' })

// Fetch function for virtual grid
const fetchArtists = async ({ offset, limit }) => {
  const params = {
    offset,
    limit,
    sort_by: sortBy.value,
    sort_order: sortOrder.value
  }
  
  if (effectiveSearchQuery.value) {
    params.search = effectiveSearchQuery.value
  }
  
  // Use global or library endpoint based on scope
  const response = props.scope === 'global' 
    ? await artistsApi.getGlobal(params)
    : await artistsApi.getAll(params)
  
  return response.data
}

// Sort handlers
const onNextSort = () => {
  nextSort()
  virtualGridRef.value?.reset()
}

const onToggleOrder = () => {
  toggleOrder()
  virtualGridRef.value?.reset()
}

// Watch search query to reload
watch(effectiveSearchQuery, () => {
  virtualGridRef.value?.reset()
})

onUnmounted(() => {
  if (searchDebounceTimer) {
    clearTimeout(searchDebounceTimer)
    searchDebounceTimer = null
  }
})

// Navigation
const goToArtist = (artist) => {
  const query = props.scope === 'global' ? { scope: 'global' } : {}
  router.push({ 
    path: `/artist/${encodeURIComponent(artist.name)}`,
    query
  })
}

// Context menu
const handleContextMenu = ({ item, event }) => {
  openMenu('artist', item, props.scope, event)
}

// Watch scope changes to reload
watch(() => props.scope, () => {
  virtualGridRef.value?.reset()
})

// Expose for parent
defineExpose({
  reset: () => virtualGridRef.value?.reset()
})
</script>

<style scoped>
.library-artists {
  padding-bottom: 20px;
}

.library-toolbar {
  position: sticky;
  top: 0;
  z-index: 25;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 40px;
  padding: 12px 16px;
  margin-inline: -16px;
  margin-bottom: 14px;
  background: rgba(14, 16, 16, 0.88);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  container-type: inline-size;
  container-name: library-toolbar;
}

@media (min-width: 768px) {
  .library-toolbar {
    padding: 12px 24px;
    margin-inline: -24px;
  }
}

.library-toolbar.search-active {
  justify-content: stretch;
}

.toolbar-title {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1 1 auto;
  min-width: 0;
}

.library-toolbar.search-active .toolbar-title {
  flex: 0 1 auto;
  max-width: 45%;
}

@container library-toolbar (max-width: 520px) {
  .library-toolbar.search-active .toolbar-heading {
    display: none;
  }
}

@media (max-width: 767px) {
  .toolbar-title {
    display: none;
  }
}

.toolbar-back-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--c-bg-2, #1a1a1a);
  border: 1px solid rgba(255, 255, 255, 0.04);
  box-shadow:
    3px 3px 6px var(--sh-dark, rgba(0, 0, 0, 0.5)),
    -2px -2px 4px var(--sh-light, rgba(255, 255, 255, 0.04));
  color: var(--c-text-1, #fff);
  cursor: pointer;
  transition:
    background-color var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    border-color var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    box-shadow var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  user-select: none;
}

.toolbar-back-btn:hover {
  background: var(--c-bg-3, #222);
  border-color: rgba(255, 255, 255, 0.12);
  transform: scale(1.05);
}

.toolbar-back-btn:active {
  transform: scale(0.94);
  background: var(--c-bg-4, #2a2a2a);
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.6)),
    inset -1px -1px 3px var(--sh-inset-light, rgba(255, 255, 255, 0.04));
}

.toolbar-heading {
  font-size: 20px;
  font-weight: 800;
  letter-spacing: -0.5px;
  color: var(--c-text-1, #fff);
  margin: 0;
  line-height: 1.2;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

@media (min-width: 1024px) {
  .toolbar-heading {
    font-size: 24px;
  }
}

.toolbar-controls {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: nowrap;
  flex-shrink: 0;
}

.stats {
  color: var(--c-text-2);
  font-size: 13px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  flex-shrink: 0;
}

@media (max-width: 480px) {
  .stats {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .toolbar-back-btn {
    transition: none;
  }

  .toolbar-back-btn:hover,
  .toolbar-back-btn:active {
    transform: none;
  }
}
</style>
