<template>
  <div class="spotify-results-mode">
    <!-- Sub-tab Switcher -->
    <div class="sc-tab-switcher">
      <button 
        class="sc-subtab-btn" 
        :class="{ active: spSubTab === 'search' }"
        @click="$emit('setSpSubTab', 'search')"
      >
        <Globe :size="15" />
        <span>Глобальный поиск</span>
        <span v-if="spotifyResults.length > 0" class="sc-subtab-count sp-count">{{ spotifyResults.length }}</span>
      </button>
      <button 
        class="sc-subtab-btn" 
        :class="{ active: spSubTab === 'exportify' }"
        @click="$emit('setSpSubTab', 'exportify')"
      >
        <FileSpreadsheet :size="15" />
        <span>Импорт Exportify (CSV)</span>
      </button>
    </div>

    <!-- 1. SEARCH MODE -->
    <template v-if="spSubTab === 'search'">
      <div class="section-header">
        <span class="section-title">
          <span class="sp-badge">SP</span> Spotify (Глобальный поиск)
        </span>
        <span class="section-count">{{ spotifyResults.length }}</span>
      </div>

      <div v-if="isSpotifySearching" class="section-loading-indicator">
        <div class="spinner small"></div>
        <span>Поиск на Spotify...</span>
      </div>

      <div v-else-if="spotifyResults.length > 0" class="sc-results-list full-list">
        <ExternalTrackItem
          v-for="item in spotifyResults"
          :key="item.url"
          :item="item"
          variant="spotify"
          :show-badges="true"
          :is-importing="importingTrackUrl === item.url"
          :is-downloading="tasksStore.isTrackDownloading(item.url)"
          :is-queued="tasksStore.isTrackQueued(item.url)"
          :is-in-library="isTrackInLibrary(item)"
          @play="$emit('quickPlaySpotify', item)"
          @add="$emit('quickAddSpotify', item)"
        />

        <!-- Load More Spotify Button -->
        <div class="sc-load-more-wrap">
          <button 
            v-if="spotifyResults.length < 60"
            class="sc-load-more-btn sp-load-more"
            :disabled="isLoadingMoreSpotify"
            @click="$emit('loadMoreSpotify')"
          >
            <div v-if="isLoadingMoreSpotify" class="spinner small"></div>
            <template v-else>Загрузить ещё (до 60)</template>
          </button>
          <span v-else class="sc-end-notice">Показаны 60 лучших результатов Spotify</span>
        </div>
      </div>

      <NoResultsBox 
        v-else-if="!isSpotifySearching" 
        :text="searchQuery.trim() ? 'В каталоге ничего не найдено' : 'Введите поисковый запрос выше для поиска треков в каталоге Spotify'" 
      />
    </template>

    <!-- 2. EXPORTIFY CSV MODE -->
    <template v-else-if="spSubTab === 'exportify'">
      <div class="sp-exportify-view-card">
        <div class="sp-exportify-header-banner">
          <div class="sp-exportify-icon-large">
            <FileSpreadsheet :size="32" />
          </div>
          <div class="sp-exportify-banner-text">
            <h3 class="sp-exportify-title">Импорт медиатеки Spotify через Exportify</h3>
            <p class="sp-exportify-subtitle">
              100% бесплатно и без ограничений: выгрузите любимые треки или плейлисты в CSV и импортируйте их в высоком качестве 320 kbps с автоматическим распознаванием дубликатов.
            </p>
          </div>
        </div>

        <div class="sp-exportify-steps-grid">
          <div class="sp-step-card">
            <span class="sp-step-badge">1</span>
            <h4>Экспорт на exportify.app</h4>
            <p>Откройте бесплатный веб-сервис в браузере (работает в 1 клик):</p>
            <a href="https://exportify.app" target="_blank" rel="noopener noreferrer" class="sp-ext-link-btn">
              <span>exportify.app</span>
              <ExternalLink :size="13" />
            </a>
          </div>
          <div class="sp-step-card">
            <span class="sp-step-badge">2</span>
            <h4>Скачайте CSV-файл</h4>
            <p>Нажмите <b>«Export»</b> напротив <b>«Liked Songs»</b> или любого плейлиста.</p>
          </div>
          <div class="sp-step-card highlight">
            <span class="sp-step-badge">3</span>
            <h4>Загрузите сюда</h4>
            <p>Откройте окно импорта и перетащите скачанный файл:</p>
            <button class="sp-open-modal-btn" @click="tasksStore.openExportifyModal()">
              <Upload :size="15" />
              <span>Открыть окно импорта CSV</span>
            </button>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { Globe, FileSpreadsheet, ExternalLink, Upload } from 'lucide-vue-next'
import ExternalTrackItem from '@/components/ExternalTrackItem.vue'
import NoResultsBox from '@/components/NoResultsBox.vue'
import { useTasksStore } from '@/stores/tasks'

const props = defineProps({
  spotifyResults: { type: Array, required: true },
  searchQuery: { type: String, required: true },
  spSubTab: { type: String, required: true },
  isSpotifySearching: { type: Boolean, required: true },
  isLoadingMoreSpotify: { type: Boolean, required: true },
  importingTrackUrl: { type: String, default: null }
})

const emit = defineEmits([
  'resetToAllSearch',
  'setSpSubTab',
  'loadMoreSpotify',
  'quickPlaySpotify',
  'quickAddSpotify'
])

const tasksStore = useTasksStore()

const isTrackInLibrary = (item) => {
  if (!item) return false
  return item.in_library || tasksStore.isTrackCompleted(item.url)
}
</script>

<style scoped>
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
  color: var(--c-accent-light, #1ed760);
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
  background: var(--c-accent, #1db954);
  color: var(--c-accent-text, #000000);
  transform: translateY(-1px);
  box-shadow:
    5px 5px 12px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    0 0 14px var(--c-accent-glow, rgba(29, 185, 84, 0.4));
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
}

/* Spotify Sub-tabs — Dark Neumorphism Recessed Well */
.sc-tab-switcher {
  display: flex;
  gap: 6px;
  margin-bottom: 16px;
  background: var(--c-bg-0, #0d0d0d);
  padding: 4px;
  border-radius: var(--r-md, 12px);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  box-shadow:
    inset 2px 2px 5px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 3px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
}

.sc-subtab-btn {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: var(--r-sm, 8px);
  border: 1px solid transparent;
  background: transparent;
  color: var(--c-text-2, #b3b3b3);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    box-shadow var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  font-family: inherit;
}

.sc-subtab-btn:hover:not(.active) {
  color: var(--c-text-1, #ffffff);
}

.sc-subtab-btn:active {
  transform: scale(0.98);
}

.sc-subtab-btn.active {
  background: var(--c-bg-3, #222222);
  color: var(--c-accent, #1db954);
  border: var(--border-neu-glow, 1px solid rgba(29, 185, 84, 0.25));
  box-shadow:
    2px 2px 6px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -1px -1px 3px var(--sh-light, rgba(255, 255, 255, 0.055)),
    0 0 10px var(--c-accent-glow, rgba(29, 185, 84, 0.4));
}

.sc-subtab-count {
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  padding: 1px 6px;
  border-radius: var(--r-full, 9999px);
}

/* Spotify Styling */
.sp-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #1ed760;
  color: #000;
  font-size: 10px;
  font-weight: 800;
  padding: 1px 5px;
  border-radius: 4px;
  letter-spacing: 0.5px;
}

.sp-count {
  background: var(--c-bg-2, #1a1a1a);
  color: var(--c-accent, #1db954);
}

.sc-subtab-btn.active .sp-count {
  background: var(--c-bg-0, #0d0d0d);
}

/* Exportify View Card */
.sp-exportify-view-card {
  display: flex;
  flex-direction: column;
  gap: 20px;
  padding: 10px 0;
}

.sp-exportify-header-banner {
  display: flex;
  align-items: center;
  gap: 16px;
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-lg, 16px);
  box-shadow:
    5px 5px 12px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 6px var(--sh-light, rgba(255, 255, 255, 0.055));
  padding: 20px 24px;
}

.sp-exportify-icon-large {
  width: 56px;
  height: 56px;
  border-radius: var(--r-lg, 16px);
  background: var(--c-bg-1, #121212);
  border: var(--border-neu-glow, 1px solid rgba(29, 185, 84, 0.25));
  color: var(--c-accent, #1db954);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.sp-exportify-title {
  margin: 0 0 6px 0;
  font-size: 17px;
  font-weight: 700;
  color: var(--c-text-1, #ffffff);
}

.sp-exportify-subtitle {
  margin: 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--c-text-2, #b3b3b3);
}

.sp-exportify-steps-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 14px;
}

.sp-step-card {
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-md, 12px);
  box-shadow:
    4px 4px 10px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 5px var(--sh-light, rgba(255, 255, 255, 0.055));
  padding: 18px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.sp-step-card.highlight {
  border: var(--border-neu-glow, 1px solid rgba(29, 185, 84, 0.25));
}

.sp-step-badge {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--c-accent, #1db954);
  color: var(--c-accent-text, #000000);
  font-weight: 700;
  font-size: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.sp-step-card h4 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--c-text-1, #ffffff);
}

.sp-step-card p {
  margin: 0;
  font-size: 12px;
  color: var(--c-text-2, #b3b3b3);
  line-height: 1.4;
}

.sp-ext-link-btn {
  margin-top: auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--c-accent, #1db954);
  text-decoration: underline;
  font-size: 13px;
  font-weight: 600;
}

.sp-open-modal-btn {
  margin-top: auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  background: var(--c-accent, #1db954);
  color: var(--c-accent-text, #000000);
  border: none;
  padding: 9px 14px;
  border-radius: var(--r-full, 9999px);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  box-shadow:
    3px 3px 8px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    0 0 12px var(--c-accent-glow, rgba(29, 185, 84, 0.4));
  font-family: inherit;
}

.sp-open-modal-btn:hover {
  background: var(--c-accent-light, #1ed760);
  transform: translateY(-1px);
}

.sp-open-modal-btn:active {
  transform: scale(0.97);
}

@media (prefers-reduced-motion: reduce) {
  .sc-load-more-btn,
  .sc-subtab-btn,
  .sp-open-modal-btn {
    transition: none;
  }
}
</style>
