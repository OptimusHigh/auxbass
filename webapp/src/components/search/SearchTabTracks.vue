<template>
  <div class="tracks-results-mode">
    <!-- Initial loading skeleton when searching tracks -->
    <div v-if="isTracksSearching && allTracksList.length === 0" class="search-skeleton-list">
      <TrackSkeleton v-for="n in 8" :key="n" />
    </div>

    <!-- Empty state when all track sources are exhausted -->
    <NoResultsBox 
      v-else-if="!isTracksSearching && !isFriendsLoading && !isGlobalLoading && allTracksList.length === 0" 
      text="Треки не найдены" 
      hint="Попробуйте изменить поисковый запрос или выбрать другой тег" 
    />

    <template v-else>
      <!-- 1. My Library Tracks -->
      <section v-if="libraryResults.length > 0" class="result-section">
        <div class="section-header">
          <span class="section-title">
            <Music :size="16" /> Моя библиотека
          </span>
          <span class="section-count">
            {{ libraryResults.length }}<template v-if="libraryTotal > libraryResults.length"> из {{ libraryTotal }}</template>
          </span>
        </div>
        <div class="track-results-list">
          <TrackItem
            v-for="(track, index) in libraryResults"
            :key="track.id"
            :track="track"
            :isPlaying="playerStore.currentTrack?.id === track.id"
            :isLiked="libraryStore.isTrackLiked(track.id)"
            :showAddToLibrary="false"
            :inLibrary="true"
            @click="$emit('playTrack', track, libraryResults, index)"
            @like="$emit('likeTrack', track)"
            @menu="(e) => $emit('menu', e, 'track', track)"
            @download="$emit('downloadTrack', track)"
            @hdNotice="$emit('hdNotice')"
          />
        </div>
        <button 
          v-if="hasMoreLibrary" 
          class="load-more-btn" 
          :disabled="isLibraryLoadingMore" 
          @click="$emit('loadMoreLibrary')"
        >
          <div v-if="isLibraryLoadingMore" class="spinner small"></div>
          <span>{{ isLibraryLoadingMore ? 'Загрузка...' : `Показать ещё (${libraryResults.length} из ${libraryTotal})` }}</span>
        </button>
      </section>

      <!-- 2. Friends' Tracks -->
      <section v-if="friendsResults.length > 0" class="result-section">
        <div class="section-header friends-section">
          <span class="section-title">
            <Users :size="16" /> У друзей
          </span>
          <span class="section-count">
            {{ friendsResults.length }}<template v-if="friendsTotal > friendsResults.length"> из {{ friendsTotal }}</template>
          </span>
        </div>
        <div class="track-results-list">
          <TrackItem
            v-for="(track, index) in friendsResults"
            :key="'friends-' + track.id"
            :track="track"
            :isPlaying="playerStore.currentTrack?.id === track.id"
            :isLiked="libraryStore.isTrackLiked(track.id)"
            :showAddToLibrary="true"
            :inLibrary="Boolean(track.in_library || libraryStore.isInLibrary(track.id))"
            @click="$emit('playTrack', track, allTracksList, index)"
            @like="$emit('likeTrack', track)"
            @menu="(e) => $emit('menu', e, 'track', track)"
            @download="$emit('downloadTrack', track)"
            @hdNotice="$emit('hdNotice')"
            @addToLibrary="$emit('addToLibrary', track)"
          />
        </div>
        <button 
          v-if="hasMoreFriends" 
          class="load-more-btn" 
          :disabled="isFriendsLoadingMore" 
          @click="$emit('loadMoreFriends')"
        >
          <div v-if="isFriendsLoadingMore" class="spinner small"></div>
          <span>{{ isFriendsLoadingMore ? 'Загрузка...' : 'Показать ещё у друзей' }}</span>
        </button>
      </section>

      <!-- Loading friends -->
      <div v-if="isFriendsLoading" class="section-loading-indicator">
        <div class="spinner small"></div>
        <span>Поиск у друзей...</span>
      </div>

      <!-- 3. Global Network Tracks -->
      <section v-if="globalResults.length > 0" class="result-section">
        <div class="section-header global-section">
          <span class="section-title">
            <Globe :size="16" /> Общая сеть
          </span>
          <span class="section-count">
            {{ globalResults.length }}<template v-if="globalTotal > globalResults.length"> из {{ globalTotal }}</template>
          </span>
        </div>
        <div class="track-results-list">
          <TrackItem
            v-for="(track, index) in globalResults"
            :key="'global-' + track.id"
            :track="track"
            :isPlaying="playerStore.currentTrack?.id === track.id"
            :isLiked="libraryStore.isTrackLiked(track.id)"
            :showAddToLibrary="true"
            :inLibrary="Boolean(track.in_library || libraryStore.isInLibrary(track.id))"
            @click="$emit('playTrack', track, allTracksList, index)"
            @like="$emit('likeTrack', track)"
            @menu="(e) => $emit('menu', e, 'track', track)"
            @download="$emit('downloadTrack', track)"
            @hdNotice="$emit('hdNotice')"
            @addToLibrary="$emit('addToLibrary', track)"
          />
        </div>
        <button 
          v-if="hasMoreGlobal" 
          class="load-more-btn" 
          :disabled="isGlobalLoadingMore" 
          @click="$emit('loadMoreGlobal')"
        >
          <div v-if="isGlobalLoadingMore" class="spinner small"></div>
          <span>{{ isGlobalLoadingMore ? 'Загрузка...' : 'Показать ещё в общей сети' }}</span>
        </button>
      </section>

      <!-- Loading global -->
      <div v-if="isGlobalLoading" class="section-loading-indicator">
        <div class="spinner small"></div>
        <span>Поиск в общей сети...</span>
      </div>
    </template>
  </div>
</template>

<script setup>
import { Music, Users, Globe } from 'lucide-vue-next'
import TrackItem from '@/components/TrackItem.vue'
import TrackSkeleton from '@/components/TrackSkeleton.vue'
import NoResultsBox from '@/components/NoResultsBox.vue'
import { usePlayerStore } from '@/stores/player'
import { useLibraryStore } from '@/stores/library'

const props = defineProps({
  isTracksSearching: { type: Boolean, required: true },
  allTracksList: { type: Array, required: true },
  
  libraryResults: { type: Array, required: true },
  libraryTotal: { type: Number, required: true },
  hasMoreLibrary: { type: Boolean, required: true },
  isLibraryLoadingMore: { type: Boolean, required: true },
  
  friendsResults: { type: Array, required: true },
  friendsTotal: { type: Number, required: true },
  hasMoreFriends: { type: Boolean, required: true },
  isFriendsLoadingMore: { type: Boolean, required: true },
  isFriendsLoading: { type: Boolean, required: true },
  
  globalResults: { type: Array, required: true },
  globalTotal: { type: Number, required: true },
  hasMoreGlobal: { type: Boolean, required: true },
  isGlobalLoadingMore: { type: Boolean, required: true },
  isGlobalLoading: { type: Boolean, required: true }
})

const emit = defineEmits([
  'playTrack',
  'likeTrack',
  'menu',
  'downloadTrack',
  'hdNotice',
  'addToLibrary',
  'loadMoreLibrary',
  'loadMoreFriends',
  'loadMoreGlobal'
])

const playerStore = usePlayerStore()
const libraryStore = useLibraryStore()
</script>

<style scoped>
.result-section {
  margin-bottom: 28px;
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

.track-results-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.section-header.friends-section,
.section-header.global-section {
  margin-top: 24px;
  padding-top: 14px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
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

.load-more-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  width: 100%;
  padding: 12px;
  margin-top: 12px;
  margin-bottom: 8px;
  background: var(--c-bg-2, #1a1a1a);
  color: var(--c-accent, #1db954);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-md, 12px);
  box-shadow:
    4px 4px 10px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 5px var(--sh-light, rgba(255, 255, 255, 0.055));
  font-size: 13px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  cursor: pointer;
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    box-shadow var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  font-family: inherit;
}

.load-more-btn:hover:not(:disabled) {
  background: var(--c-bg-3, #222222);
  transform: translateY(-1px);
}

.load-more-btn:active:not(:disabled) {
  transform: scale(0.98);
  box-shadow:
    inset 2px 2px 5px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 3px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
}

.load-more-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.search-skeleton-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

@media (prefers-reduced-motion: reduce) {
  .load-more-btn {
    transition: none;
  }
}
</style>
