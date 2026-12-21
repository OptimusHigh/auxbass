<template>
  <div class="youtube-results-mode">
    <!-- Section Header -->
    <div class="section-header">
      <span class="section-title">
        <span class="yt-badge">YT</span> YouTube Music (Глобальный поиск)
      </span>
      <span class="section-count">{{ youtubeResults.length }}</span>
    </div>

    <!-- Loading Indicator -->
    <div v-if="isYouTubeSearching" class="section-loading-indicator">
      <div class="spinner small"></div>
      <span>Поиск на YouTube Music...</span>
    </div>

    <!-- Results List -->
    <div v-else-if="youtubeResults.length > 0" class="sc-results-list full-list">
      <ExternalTrackItem
        v-for="item in youtubeResults"
        :key="item.url"
        :item="item"
        variant="youtube"
        :show-badges="true"
        :is-importing="importingTrackUrl === item.url"
        :is-downloading="tasksStore.isTrackDownloading(item.url)"
        :is-queued="tasksStore.isTrackQueued(item.url)"
        :is-in-library="isTrackInLibrary(item)"
        @play="$emit('quickPlayYouTube', item)"
        @add="$emit('quickAddYouTube', item)"
      />

      <!-- Load More Button -->
      <div class="sc-load-more-wrap">
        <button 
          v-if="youtubeResults.length < 60"
          class="sc-load-more-btn yt-load-more"
          :disabled="isLoadingMoreYouTube"
          @click="$emit('loadMoreYouTube')"
        >
          <div v-if="isLoadingMoreYouTube" class="spinner small"></div>
          <template v-else>Загрузить ещё (до 60)</template>
        </button>
        <span v-else class="sc-end-notice">Показаны 60 лучших результатов YouTube Music</span>
      </div>
    </div>

    <!-- No Results Box -->
    <NoResultsBox 
      v-else-if="!isYouTubeSearching" 
      :text="searchQuery.trim() ? 'В каталоге YouTube Music ничего не найдено' : 'Введите поисковый запрос выше для поиска треков в YouTube Music'" 
    />
  </div>
</template>

<script setup>
import ExternalTrackItem from '@/components/ExternalTrackItem.vue'
import NoResultsBox from '@/components/NoResultsBox.vue'
import { useTasksStore } from '@/stores/tasks'

defineProps({
  youtubeResults: { type: Array, required: true },
  searchQuery: { type: String, required: true },
  isYouTubeSearching: { type: Boolean, required: true },
  isLoadingMoreYouTube: { type: Boolean, required: true },
  importingTrackUrl: { type: String, default: null }
})

defineEmits([
  'resetToAllSearch',
  'loadMoreYouTube',
  'quickPlayYouTube',
  'quickAddYouTube'
])

const tasksStore = useTasksStore()

const isTrackInLibrary = (item) => {
  if (!item) return false
  return item.in_library || tasksStore.isTrackCompleted(item.url)
}
</script>

<style scoped>
.youtube-results-mode {
  padding-bottom: 32px;
}

.yt-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #ff0033;
  color: #fff;
  font-size: 9px;
  font-weight: 800;
  padding: 2px 5px;
  border-radius: 4px;
  letter-spacing: 0.04em;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 700;
  color: var(--c-text-1, #ffffff);
  letter-spacing: -0.01em;
}

.section-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  padding: 2px 8px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-0, #0d0d0d);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 2px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--c-text-2, #b3b3b3);
}

.section-loading-indicator {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 16px;
  color: var(--c-text-2, #b3b3b3);
  font-size: 13px;
}

.sc-results-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sc-results-list.full-list {
  margin-top: 12px;
}

.sc-load-more-wrap {
  display: flex;
  justify-content: center;
  margin-top: 16px;
  margin-bottom: 24px;
}

.sc-load-more-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 24px;
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-full, 9999px);
  color: #ff4e64;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  box-shadow:
    4px 4px 10px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 5px var(--sh-light, rgba(255, 255, 255, 0.055));
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    box-shadow var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  font-family: inherit;
}

.sc-load-more-btn:hover:not(:disabled) {
  background: #ff0033;
  color: #fff;
  transform: translateY(-1px);
  box-shadow:
    5px 5px 12px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    0 4px 14px rgba(255, 0, 51, 0.35);
}

.sc-load-more-btn:active:not(:disabled) {
  transform: scale(0.97);
}

.sc-load-more-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.sc-end-notice {
  font-size: 12px;
  color: var(--c-text-3, #808080);
  font-style: italic;
}

.spinner.small {
  width: 16px;
  height: 16px;
  border: 2px solid var(--c-bg-4, #2a2a2a);
  border-top-color: #ff0033;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@media (prefers-reduced-motion: reduce) {
  .sc-load-more-btn {
    transition: none;
  }
}

/* @keyframes spin — defined in design-system.css */
</style>
