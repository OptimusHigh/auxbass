<template>
  <div class="yandex-results-mode">
    <!-- Sub-tab Switcher (3 tabs) -->
    <div class="ym-tab-switcher">
      <button
        class="ym-subtab-btn"
        :class="{ active: ymSubTab === 'search' }"
        @click="$emit('setYmSubTab', 'search')"
      >
        <Globe :size="15" />
        <span>Поиск</span>
        <span v-if="yandexResults.length > 0" class="ym-subtab-count">{{ yandexResults.length }}</span>
      </button>
      <button
        class="ym-subtab-btn"
        :class="{ active: ymSubTab === 'likes' }"
        @click="$emit('setYmSubTab', 'likes')"
      >
        <Heart :size="15" />
        <span>Лайки</span>
        <span v-if="ymAccount?.likes_count || ymLikes.length" class="ym-subtab-count">
          {{ ymAccount?.likes_count || ymLikes.length }}
        </span>
      </button>
      <button
        class="ym-subtab-btn"
        :class="{ active: ymSubTab === 'playlists' }"
        @click="$emit('setYmSubTab', 'playlists')"
      >
        <Folder :size="15" />
        <span>Плейлисты</span>
        <span v-if="ymPlaylists.length > 0" class="ym-subtab-count">{{ ymPlaylists.length }}</span>
      </button>
    </div>

    <!-- Account Connected Header Card (visible across likes, playlists) -->
    <div v-if="ymAccount?.connected && ymSubTab !== 'search'" class="ym-likes-header-card">
      <div class="ym-likes-user-bar">
        <img
          v-if="ymAccount.avatar_url"
          :src="getCoverUrl(ymAccount.avatar_url, CoverSize.SMALL)"
          alt=""
          class="ym-likes-avatar"
          referrerpolicy="no-referrer"
        />
        <div v-else class="ym-likes-avatar-placeholder">
          <Music :size="18" />
        </div>
        <div class="ym-likes-user-meta">
          <span class="ym-likes-username">{{ ymAccount.display_name || ymAccount.username || 'Яндекс Аккаунт' }}</span>
          <div class="ym-user-badges-row">
            <button
              class="ym-meta-stat-pill"
              :class="{ active: ymSubTab === 'likes' }"
              @click="$emit('setYmSubTab', 'likes')"
              title="Перейти к лайкам"
            >
              <Heart :size="11" />
              <span>{{ ymAccount.likes_count || ymLikes.length }} лайков</span>
            </button>
            <button
              class="ym-meta-stat-pill"
              :class="{ active: ymSubTab === 'playlists' }"
              @click="$emit('setYmSubTab', 'playlists')"
              title="Перейти к плейлистам"
            >
              <Folder :size="11" />
              <span>{{ ymPlaylists.length ? `${ymPlaylists.length} плейлистов` : 'Плейлисты' }}</span>
            </button>
          </div>
        </div>
      </div>

      <div class="ym-likes-header-actions">
        <template v-if="ymSubTab === 'likes'">
          <button
            class="ym-sync-btn"
            :disabled="isSyncingAllLikes || isYmLikesLoading || (likesSelectMode ? selectedLikeUrls.size === 0 : unimportedLikesCount === 0)"
            @click="triggerSyncLikes"
            title="Импортировать треки из лайков в медиатеку и Telegram-канал"
          >
            <div v-if="isSyncingAllLikes" class="spinner small dark-spinner"></div>
            <CloudDownload v-else :size="15" />
            <span v-if="isSyncingAllLikes">Синхронизация...</span>
            <span v-else-if="likesSelectMode">Синхронизировать выбранные ({{ selectedLikeUrls.size }})</span>
            <span v-else>Синхронизировать новые ({{ unimportedLikesCount }})</span>
          </button>
          <button
            class="ym-refresh-icon-btn"
            :disabled="isYmLikesLoading"
            @click="$emit('fetchYmLikes', true)"
            title="Обновить список лайков"
          >
            <RefreshCw :size="15" :class="{ 'spin-icon': isYmLikesLoading }" />
          </button>
        </template>

        <template v-else-if="ymSubTab === 'playlists'">
          <button
            class="ym-refresh-icon-btn"
            :disabled="isYmPlaylistsLoading"
            @click="$emit('fetchYmPlaylists')"
            title="Обновить список плейлистов"
          >
            <RefreshCw :size="15" :class="{ 'spin-icon': isYmPlaylistsLoading }" />
          </button>
        </template>
      </div>
    </div>

    <!-- Sync progress bar if active -->
    <div v-if="syncJobProgress" class="ym-sync-progress-banner">
      <div class="ym-sync-info-row">
        <span class="ym-sync-msg">
          <CloudDownload :size="14" class="ym-pulse-icon" />
          {{ syncJobProgress.title || 'Синхронизация Яндекс Музыки' }}:
          <b>{{ syncJobProgress.current_track_title || 'Загрузка...' }}</b>
        </span>
        <span class="ym-sync-count">{{ syncJobProgress.processed_tracks }} / {{ syncJobProgress.total_tracks }}</span>
      </div>
      <div class="ym-sync-bar-track">
        <div
          class="ym-sync-bar-fill"
          :style="{ transform: `scaleX(${Math.min(1, Math.max(0, (syncJobProgress.processed_tracks || 0) / (syncJobProgress.total_tracks || 1)))})` }"
        ></div>
      </div>
    </div>

    <!-- ==================== 1. SEARCH MODE ==================== -->
    <template v-if="ymSubTab === 'search'">
      <div class="section-header">
        <span class="section-title">
          <span class="ym-badge">YM</span> Яндекс Музыка (Поиск)
        </span>
        <span class="section-count">{{ yandexResults.length }}</span>
      </div>

      <div v-if="isYandexSearching" class="section-loading-indicator">
        <div class="spinner small ym-spinner"></div>
        <span>Поиск в Яндекс Музыке...</span>
      </div>

      <div v-else-if="yandexResults.length > 0" class="ym-results-list full-list">
        <ExternalTrackItem
          v-for="item in yandexResults"
          :key="item.url"
          :item="item"
          variant="yandex"
          :show-badges="true"
          :is-importing="importingTrackUrl === item.url"
          :is-downloading="tasksStore.isTrackDownloading(item.url)"
          :is-queued="tasksStore.isTrackQueued(item.url)"
          :is-in-library="isTrackInLibrary(item)"
          @play="$emit('quickPlayYandex', item)"
          @add="$emit('quickAddYandex', item)"
        />

        <div class="ym-load-more-wrap">
          <button
            v-if="yandexResults.length < 60"
            class="ym-load-more-btn"
            :disabled="isLoadingMoreYandex"
            @click="$emit('loadMoreYandex')"
          >
            <div v-if="isLoadingMoreYandex" class="spinner small ym-spinner"></div>
            <template v-else>Загрузить ещё (до 60)</template>
          </button>
          <span v-else class="ym-end-notice">Показаны 60 лучших результатов Яндекс Музыки</span>
        </div>
      </div>

      <NoResultsBox
        v-else-if="!isYandexSearching"
        :text="searchQuery.trim() ? 'В Яндекс Музыке ничего не найдено' : 'Введите поисковый запрос выше для поиска треков в Яндекс Музыке'"
      />
    </template>

    <!-- ==================== 2. LIKES MODE ==================== -->
    <template v-else-if="ymSubTab === 'likes'">
      <div v-if="ymAccount?.connected">
        <div class="ym-toolbar-row">
          <!-- Status Filter Pills -->
          <div class="ym-filter-pills-bar">
            <button
              class="ym-filter-pill"
              :class="{ active: likesFilter === 'all' }"
              @click="likesFilter = 'all'"
            >
              Все ({{ ymLikes.length }})
            </button>
            <button
              class="ym-filter-pill"
              :class="{ active: likesFilter === 'new' }"
              @click="likesFilter = 'new'"
            >
              Только новые ({{ unimportedLikesCount }})
            </button>
            <button
              class="ym-filter-pill"
              :class="{ active: likesFilter === 'imported' }"
              @click="likesFilter = 'imported'"
            >
              В медиатеке ({{ Math.max(0, ymLikes.length - unimportedLikesCount) }})
            </button>
          </div>

          <div v-if="displayedLikes.length > 0" class="ym-select-controls">
            <button
              type="button"
              class="ym-select-toggle-btn"
              :class="{ active: likesSelectMode }"
              @click="toggleLikesSelectMode"
            >
              <CheckSquare :size="14" />
              <span>{{ likesSelectMode ? 'Готово' : 'Выбрать' }}</span>
            </button>
            <template v-if="likesSelectMode">
              <button type="button" class="ym-mini-action-btn" @click="selectAllLikesNew">Новые</button>
              <button type="button" class="ym-mini-action-btn" @click="selectAllLikes">Все</button>
              <button type="button" class="ym-mini-action-btn" @click="selectedLikeUrls = new Set()">Снять</button>
            </template>
          </div>
        </div>

        <!-- Active Search Filter Banner -->
        <div v-if="searchQuery.trim() && ymLikes.length > 0" class="ym-likes-filter-notice">
          <span>Фильтр лайков: <b>«{{ searchQuery.trim() }}»</b> (найдено {{ displayedLikes.length }})</span>
          <button class="clear-filter-mini-btn" @click="$emit('clearSearchInput')" title="Сбросить фильтр поиска">
            <X :size="12" />
            <span>Сбросить</span>
          </button>
        </div>

        <!-- Loading indicator -->
        <div v-if="isYmLikesLoading && ymLikes.length === 0" class="section-loading-indicator">
          <div class="spinner small ym-spinner"></div>
          <span>Загрузка лайков из Яндекс Музыки...</span>
        </div>

        <!-- Likes Track List -->
        <div v-if="displayedLikes.length > 0" class="ym-results-list full-list">
          <div
            v-for="item in displayedLikes"
            :key="item.url"
            class="ym-selectable-row"
            :class="{ 'is-select-mode': likesSelectMode, 'is-checked': selectedLikeUrls.has(item.url) }"
          >
            <button
              v-if="likesSelectMode"
              type="button"
              class="ym-checkbox-btn"
              :class="{ checked: selectedLikeUrls.has(item.url) }"
              @click.stop="toggleLikeSelection(item.url)"
              aria-label="Выбрать трек"
            >
              <Check v-if="selectedLikeUrls.has(item.url)" :size="13" />
            </button>
            <div class="ym-track-flex">
              <ExternalTrackItem
                :item="item"
                variant="yandex"
                :show-badges="true"
                :is-importing="importingTrackUrl === item.url"
                :is-downloading="tasksStore.isTrackDownloading(item.url)"
                :is-queued="tasksStore.isTrackQueued(item.url)"
                :is-in-library="isTrackInLibrary(item)"
                @play="likesSelectMode ? toggleLikeSelection(item.url) : $emit('quickPlayYandex', item)"
                @add="$emit('quickAddYandex', item)"
              />
            </div>
          </div>

          <!-- Load more likes button -->
          <div v-if="ymLikesCursor" class="ym-load-more-wrap">
            <button
              class="ym-load-more-btn"
              :disabled="isLoadingMoreYmLikes || isSearchingDeeperLikes"
              @click="searchQuery.trim() ? $emit('loadAllLikesUntilMatch') : $emit('loadMoreYmLikes')"
            >
              <div v-if="isLoadingMoreYmLikes || isSearchingDeeperLikes" class="spinner small ym-spinner"></div>
              <template v-else>
                {{ searchQuery.trim() ? 'Искать глубже в остальных лайках' : `Загрузить ещё лайки (${ymLikes.length} из ${ymAccount?.likes_count || '...'})` }}
              </template>
            </button>
          </div>
        </div>

        <NoResultsBox
          v-else-if="!isYmLikesLoading && ymLikes.length > 0"
          :text="searchQuery.trim() ? `В лайках нет треков по запросу «${searchQuery}»` : 'Нет треков, соответствующих выбранному фильтру'"
        />

        <NoResultsBox
          v-else-if="!isYmLikesLoading && ymLikes.length === 0"
          text="Лайков в Яндекс Музыке пока нет"
          hint="Поставьте лайки в Яндекс Музыке и нажмите «Обновить»"
        />
      </div>

      <!-- Not Connected Prompt -->
      <div v-else class="ym-not-connected-banner">
        <div class="ym-banner-icon">
          <Music :size="32" />
        </div>
        <h4 class="ym-banner-title">Аккаунт Яндекс Музыки не подключен</h4>
        <p class="ym-banner-desc">
          Привяжите ваш аккаунт Яндекс Музыки в настройках, чтобы просматривать «Мне нравится», плейлисты и сохранять треки в личный Telegram-канал.
        </p>
        <button class="ym-btn primary" @click="$emit('goToSettings')">
          <Settings :size="15" />
          <span>Открыть настройки</span>
        </button>
      </div>
    </template>

    <!-- ==================== 3. PLAYLISTS MODE ==================== -->
    <template v-else-if="ymSubTab === 'playlists'">
      <div v-if="ymAccount?.connected">
        <!-- A. PLAYLIST DETAILS VIEW -->
        <div v-if="selectedYmPlaylist" class="ym-playlist-detail-container">
          <button class="ym-back-to-playlists-btn" @click="$emit('clearSelectedYmPlaylist')">
            <ArrowLeft :size="15" />
            <span>Назад ко всем плейлистам Яндекс Музыки</span>
          </button>

          <div class="ym-playlist-banner-card">
            <div class="ym-playlist-cover-wrap">
              <img
                v-if="selectedYmPlaylist.cover_url || selectedYmPlaylist.artwork_url"
                :src="getCoverUrl(selectedYmPlaylist.cover_url || selectedYmPlaylist.artwork_url, CoverSize.MEDIUM)"
                alt=""
                class="ym-playlist-cover"
                referrerpolicy="no-referrer"
              />
              <div v-else class="ym-playlist-cover-placeholder">
                <Disc3 :size="40" />
              </div>
            </div>

            <div class="ym-playlist-info-meta">
              <div class="ym-playlist-type-tag">
                <span>{{ selectedYmPlaylist.is_liked ? 'Понравившийся плейлист' : 'Плейлист Яндекс Музыки' }}</span>
              </div>
              <h2 class="ym-playlist-title">{{ selectedYmPlaylist.title }}</h2>
              <div class="ym-playlist-sub-row">
                <span v-if="selectedYmPlaylist.author || selectedYmPlaylist.owner_name" class="ym-playlist-author">
                  Автор: <b>{{ selectedYmPlaylist.author || selectedYmPlaylist.owner_name }}</b>
                </span>
                <span v-if="selectedYmPlaylist.author || selectedYmPlaylist.owner_name" class="ym-dot-divider">•</span>
                <span>{{ selectedYmPlaylist.track_count || ymPlaylistTracks.length }} треков</span>
                <span v-if="selectedYmPlaylist.duration" class="ym-dot-divider">•</span>
                <span v-if="selectedYmPlaylist.duration">{{ formatDuration(selectedYmPlaylist.duration) }}</span>
              </div>

              <div class="ym-playlist-actions-row">
                <button
                  class="ym-sync-btn ym-playlist-main-sync-btn"
                  :disabled="isSyncingPlaylist || isYmPlaylistTracksLoading || ymPlaylistTracks.length === 0 || (playlistSelectMode && selectedPlaylistUrls.size === 0)"
                  @click="triggerSyncPlaylist"
                  title="Импортировать треки плейлиста в TG Player"
                >
                  <div v-if="isSyncingPlaylist" class="spinner small dark-spinner"></div>
                  <CloudDownload v-else :size="16" />
                  <span v-if="isSyncingPlaylist">Синхронизация плейлиста...</span>
                  <span v-else-if="playlistSelectMode">Синхронизировать выбранные ({{ selectedPlaylistUrls.size }})</span>
                  <span v-else>Синхронизировать в TG Player ({{ selectedYmPlaylist.track_count || ymPlaylistTracks.length }})</span>
                </button>

                <button
                  v-if="ymPlaylistTracks.length > 0"
                  type="button"
                  class="ym-select-toggle-btn"
                  :class="{ active: playlistSelectMode }"
                  @click="togglePlaylistSelectMode"
                >
                  <CheckSquare :size="14" />
                  <span>{{ playlistSelectMode ? 'Готово' : 'Выбрать треки' }}</span>
                </button>

                <a
                  v-if="selectedYmPlaylist.permalink_url || selectedYmPlaylist.url"
                  :href="selectedYmPlaylist.permalink_url || selectedYmPlaylist.url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="ym-link-external-btn"
                  title="Открыть плейлист в Яндекс Музыке"
                >
                  <ExternalLink :size="15" />
                  <span>Яндекс Музыка</span>
                </a>
              </div>

              <div v-if="playlistSelectMode && ymPlaylistTracks.length > 0" class="ym-select-controls inline">
                <button type="button" class="ym-mini-action-btn" @click="selectAllPlaylistNew">Новые</button>
                <button type="button" class="ym-mini-action-btn" @click="selectAllPlaylistTracks">Все</button>
                <button type="button" class="ym-mini-action-btn" @click="selectedPlaylistUrls = new Set()">Снять</button>
              </div>
            </div>
          </div>

          <div v-if="isYmPlaylistTracksLoading" class="section-loading-indicator">
            <div class="spinner small ym-spinner"></div>
            <span>Загрузка треков плейлиста...</span>
          </div>

          <div v-else-if="ymPlaylistTracks.length > 0" class="ym-results-list full-list">
            <div
              v-for="item in ymPlaylistTracks"
              :key="item.url"
              class="ym-selectable-row"
              :class="{ 'is-select-mode': playlistSelectMode, 'is-checked': selectedPlaylistUrls.has(item.url) }"
            >
              <button
                v-if="playlistSelectMode"
                type="button"
                class="ym-checkbox-btn"
                :class="{ checked: selectedPlaylistUrls.has(item.url) }"
                @click.stop="togglePlaylistTrackSelection(item.url)"
                aria-label="Выбрать трек"
              >
                <Check v-if="selectedPlaylistUrls.has(item.url)" :size="13" />
              </button>
              <div class="ym-track-flex">
                <ExternalTrackItem
                  :item="item"
                  variant="yandex"
                  :show-badges="true"
                  :is-importing="importingTrackUrl === item.url"
                  :is-downloading="tasksStore.isTrackDownloading(item.url)"
                  :is-queued="tasksStore.isTrackQueued(item.url)"
                  :is-in-library="isTrackInLibrary(item)"
                  @play="playlistSelectMode ? togglePlaylistTrackSelection(item.url) : $emit('quickPlayYandex', item)"
                  @add="$emit('quickAddYandex', item)"
                />
              </div>
            </div>
          </div>

          <NoResultsBox
            v-else-if="!isYmPlaylistTracksLoading"
            text="В этом плейлисте нет треков"
          />
        </div>

        <!-- B. PLAYLISTS GRID VIEW -->
        <div v-else>
          <div v-if="isYmPlaylistsLoading && ymPlaylists.length === 0" class="section-loading-indicator">
            <div class="spinner small ym-spinner"></div>
            <span>Загрузка плейлистов из Яндекс Музыки...</span>
          </div>

          <div v-if="ymPlaylists.length > 0" class="ym-playlists-grid">
            <div
              v-for="pl in ymPlaylists"
              :key="pl.id || `${pl.owner}_${pl.kind}`"
              class="ym-playlist-card"
              @click="$emit('selectYmPlaylist', pl)"
            >
              <div class="ym-card-artwork-box">
                <img
                  v-if="pl.cover_url || pl.artwork_url"
                  :src="getCoverUrl(pl.cover_url || pl.artwork_url, CoverSize.MEDIUM)"
                  alt=""
                  class="ym-card-artwork"
                  referrerpolicy="no-referrer"
                  loading="lazy"
                />
                <div v-else class="ym-card-artwork-placeholder">
                  <Disc3 :size="32" />
                </div>
                <div class="ym-card-badge-layer">
                  <span v-if="pl.is_liked" class="ym-card-pill liked">
                    <Heart :size="10" /> Лайк
                  </span>
                  <span v-else class="ym-card-pill created">
                    <Folder :size="10" /> Плейлист
                  </span>
                </div>
              </div>

              <div class="ym-card-body">
                <h4 class="ym-card-title" :title="pl.title">{{ pl.title }}</h4>
                <span class="ym-card-author">{{ pl.author || pl.owner_name || ymAccount.display_name || ymAccount.username }}</span>
                <div class="ym-card-footer-row">
                  <span class="ym-card-stat">{{ pl.track_count || 0 }} треков</span>
                  <span v-if="pl.duration" class="ym-card-stat">• {{ formatDuration(pl.duration) }}</span>
                </div>
              </div>

              <div class="ym-card-hover-action" @click.stop="$emit('handleSyncPlaylist', pl)">
                <CloudDownload :size="15" />
                <span>Синхронизировать</span>
              </div>
            </div>
          </div>

          <NoResultsBox
            v-else-if="!isYmPlaylistsLoading && ymPlaylists.length === 0"
            text="Плейлисты Яндекс Музыки не найдены"
            hint="Создайте плейлисты в Яндекс Музыке и нажмите «Обновить»"
          />
        </div>
      </div>

      <!-- Not Connected Prompt -->
      <div v-else class="ym-not-connected-banner">
        <div class="ym-banner-icon">
          <Music :size="32" />
        </div>
        <h4 class="ym-banner-title">Аккаунт Яндекс Музыки не подключен</h4>
        <p class="ym-banner-desc">
          Привяжите ваш профиль Яндекс Музыки в настройках для синхронизации плейлистов.
        </p>
        <button class="ym-btn primary" @click="$emit('goToSettings')">
          <Settings :size="15" />
          <span>Открыть настройки</span>
        </button>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import {
  ArrowLeft,
  Globe,
  Heart,
  CloudDownload,
  RefreshCw,
  Music,
  Settings,
  Folder,
  ExternalLink,
  Disc3,
  Check,
  CheckSquare,
  X,
} from 'lucide-vue-next'
import ExternalTrackItem from '@/components/ExternalTrackItem.vue'
import NoResultsBox from '@/components/NoResultsBox.vue'
import { useTasksStore } from '@/stores/tasks'
import { formatDuration, getCoverUrl, CoverSize } from '@/utils'

const props = defineProps({
  yandexResults: { type: Array, required: true },
  searchQuery: { type: String, required: true },
  ymSubTab: { type: String, required: true },
  isYandexSearching: { type: Boolean, required: true },
  isLoadingMoreYandex: { type: Boolean, required: true },
  importingTrackUrl: { type: String, default: null },

  ymAccount: { type: Object, default: null },

  // Likes
  ymLikes: { type: Array, required: true },
  filteredYmLikes: { type: Array, required: true },
  ymLikesCursor: { type: String, default: null },
  isYmLikesLoading: { type: Boolean, required: true },
  isLoadingMoreYmLikes: { type: Boolean, required: true },
  isSearchingDeeperLikes: { type: Boolean, required: true },
  isSyncingAllLikes: { type: Boolean, required: true },
  syncJobProgress: { type: Object, default: null },
  unimportedLikesCount: { type: Number, required: true },

  // Playlists
  ymPlaylists: { type: Array, default: () => [] },
  isYmPlaylistsLoading: { type: Boolean, default: false },
  selectedYmPlaylist: { type: Object, default: null },
  ymPlaylistTracks: { type: Array, default: () => [] },
  isYmPlaylistTracksLoading: { type: Boolean, default: false },
  isSyncingPlaylist: { type: Boolean, default: false },
})

const emit = defineEmits([
  'resetToAllSearch',
  'setYmSubTab',
  'loadMoreYandex',
  'quickPlayYandex',
  'quickAddYandex',
  'handleSyncAllLikes',
  'fetchYmLikes',
  'clearSearchInput',
  'loadAllLikesUntilMatch',
  'loadMoreYmLikes',
  'goToSettings',
  'fetchYmPlaylists',
  'selectYmPlaylist',
  'clearSelectedYmPlaylist',
  'handleSyncPlaylist',
])

const tasksStore = useTasksStore()

const likesFilter = ref('all') // 'all' | 'new' | 'imported'
const likesSelectMode = ref(false)
const selectedLikeUrls = ref(new Set())

const playlistSelectMode = ref(false)
const selectedPlaylistUrls = ref(new Set())

const isTrackInLibrary = (item) => {
  if (!item) return false
  return item.in_library || tasksStore.isTrackCompleted(item.url)
}

const displayedLikes = computed(() => {
  let list = props.searchQuery.trim() ? props.filteredYmLikes : props.ymLikes
  if (likesFilter.value === 'new') {
    return list.filter(t => !t.in_library)
  }
  if (likesFilter.value === 'imported') {
    return list.filter(t => t.in_library)
  }
  return list
})

const toggleLikesSelectMode = () => {
  likesSelectMode.value = !likesSelectMode.value
  if (!likesSelectMode.value) {
    selectedLikeUrls.value = new Set()
  } else {
    selectAllLikesNew()
  }
}

const toggleLikeSelection = (url) => {
  const next = new Set(selectedLikeUrls.value)
  if (next.has(url)) next.delete(url)
  else next.add(url)
  selectedLikeUrls.value = next
}

const selectAllLikesNew = () => {
  selectedLikeUrls.value = new Set(
    displayedLikes.value.filter(t => !t.in_library).map(t => t.url)
  )
}

const selectAllLikes = () => {
  selectedLikeUrls.value = new Set(displayedLikes.value.map(t => t.url))
}

const triggerSyncLikes = () => {
  if (likesSelectMode.value) {
    emit('handleSyncAllLikes', Array.from(selectedLikeUrls.value))
  } else {
    emit('handleSyncAllLikes', null)
  }
}

const togglePlaylistSelectMode = () => {
  playlistSelectMode.value = !playlistSelectMode.value
  if (!playlistSelectMode.value) {
    selectedPlaylistUrls.value = new Set()
  } else {
    selectAllPlaylistNew()
  }
}

const togglePlaylistTrackSelection = (url) => {
  const next = new Set(selectedPlaylistUrls.value)
  if (next.has(url)) next.delete(url)
  else next.add(url)
  selectedPlaylistUrls.value = next
}

const selectAllPlaylistNew = () => {
  const newOnes = props.ymPlaylistTracks.filter(t => !t.in_library)
  selectedPlaylistUrls.value = new Set(
    (newOnes.length > 0 ? newOnes : props.ymPlaylistTracks).map(t => t.url)
  )
}

const selectAllPlaylistTracks = () => {
  selectedPlaylistUrls.value = new Set(props.ymPlaylistTracks.map(t => t.url))
}

const triggerSyncPlaylist = () => {
  if (!props.selectedYmPlaylist) return
  if (playlistSelectMode.value) {
    emit('handleSyncPlaylist', props.selectedYmPlaylist, Array.from(selectedPlaylistUrls.value))
  } else {
    emit('handleSyncPlaylist', props.selectedYmPlaylist, null)
  }
}

watch(() => props.selectedYmPlaylist, () => {
  playlistSelectMode.value = false
  selectedPlaylistUrls.value = new Set()
})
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
  padding: 24px;
  color: var(--c-text-2, #b3b3b3);
  font-size: 13px;
}

.ym-spinner {
  border-top-color: #ffcc00;
}

.dark-spinner {
  border-color: rgba(0, 0, 0, 0.2);
  border-top-color: #0d0d0d;
}

.ym-badge {
  background: #ffcc00;
  color: #0d0d0d;
  font-size: 10px;
  font-weight: 800;
  padding: 2px 6px;
  border-radius: 4px;
  letter-spacing: 0.5px;
}

.ym-results-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ym-results-list.full-list {
  margin-top: 12px;
}

.ym-load-more-wrap {
  display: flex;
  justify-content: center;
  margin-top: 16px;
  margin-bottom: 24px;
}

.ym-load-more-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 24px;
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-full, 9999px);
  color: #ffdb4d;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  box-shadow:
    4px 4px 10px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 5px var(--sh-light, rgba(255, 255, 255, 0.055));
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out),
    background-color var(--dur-fast, 150ms) var(--ease-out),
    color var(--dur-fast, 150ms) var(--ease-out),
    box-shadow var(--dur-fast, 150ms) var(--ease-out);
  font-family: inherit;
}

.ym-load-more-btn:hover:not(:disabled) {
  background: #ffcc00;
  color: #0d0d0d;
  transform: translateY(-1px);
  box-shadow:
    5px 5px 12px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    0 4px 14px rgba(255, 204, 0, 0.3);
}

.ym-load-more-btn:active:not(:disabled) {
  transform: scale(0.97);
}

.ym-load-more-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.ym-end-notice {
  font-size: 12px;
  color: var(--c-text-3, #808080);
}

/* Sub-tabs — Dark Neumorphism Recessed Well */
.ym-tab-switcher {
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
  overflow-x: auto;
  scrollbar-width: none;
}

.ym-tab-switcher::-webkit-scrollbar {
  display: none;
}

.ym-subtab-btn {
  flex: 1;
  min-width: 100px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 8px 12px;
  border-radius: var(--r-sm, 8px);
  border: 1px solid transparent;
  background: transparent;
  color: var(--c-text-2, #b3b3b3);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out),
    background-color var(--dur-fast, 150ms) var(--ease-out),
    color var(--dur-fast, 150ms) var(--ease-out),
    box-shadow var(--dur-fast, 150ms) var(--ease-out);
  white-space: nowrap;
  font-family: inherit;
}

.ym-subtab-btn:hover:not(.active) {
  color: var(--c-text-1, #ffffff);
}

.ym-subtab-btn:active {
  transform: scale(0.98);
}

.ym-subtab-btn.active {
  background: var(--c-bg-3, #222222);
  color: #ffdb4d;
  border: 1px solid rgba(255, 204, 0, 0.28);
  box-shadow:
    2px 2px 6px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -1px -1px 3px var(--sh-light, rgba(255, 255, 255, 0.055)),
    0 0 10px rgba(255, 204, 0, 0.2);
}

.ym-subtab-count {
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  padding: 1px 6px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-2, #1a1a1a);
  color: var(--c-text-2, #b3b3b3);
}

.ym-subtab-btn.active .ym-subtab-count {
  background: var(--c-bg-0, #0d0d0d);
  color: #ffdb4d;
}

/* Toolbar Row */
.ym-toolbar-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
}

.ym-filter-pills-bar {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  max-width: 100%;
  overflow-x: auto;
  scrollbar-width: none;
  background: var(--c-bg-0, #0d0d0d);
  border-radius: var(--r-full, 9999px);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  box-shadow:
    inset 2px 2px 5px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 3px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
}

.ym-filter-pills-bar::-webkit-scrollbar {
  display: none;
}

.ym-filter-pill {
  padding: 6px 12px;
  border-radius: var(--r-full, 9999px);
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  background: transparent;
  border: 1px solid transparent;
  color: var(--c-text-2, #b3b3b3);
  cursor: pointer;
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out),
    background-color var(--dur-fast, 150ms) var(--ease-out),
    color var(--dur-fast, 150ms) var(--ease-out),
    box-shadow var(--dur-fast, 150ms) var(--ease-out);
  white-space: nowrap;
  font-family: inherit;
}

.ym-filter-pill:hover:not(.active) {
  color: var(--c-text-1, #ffffff);
}

.ym-filter-pill:active {
  transform: scale(0.97);
}

.ym-filter-pill.active {
  background: var(--c-bg-3, #222222);
  border: 1px solid rgba(255, 204, 0, 0.28);
  color: #ffdb4d;
  box-shadow:
    2px 2px 5px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -1px -1px 2px var(--sh-light, rgba(255, 255, 255, 0.055));
}

.ym-select-controls {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.ym-select-controls.inline {
  margin-top: 6px;
}

.ym-select-toggle-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.04));
  color: var(--c-text-2, #b3b3b3);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
  box-shadow:
    3px 3px 6px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -1px -1px 3px var(--sh-light, rgba(255, 255, 255, 0.055));
}

.ym-select-toggle-btn.active {
  background: var(--c-bg-1, #121212);
  color: #ffdb4d;
  border-color: rgba(255, 204, 0, 0.3);
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark),
    inset -1px -1px 2px var(--sh-inset-light);
}

.ym-mini-action-btn {
  padding: 5px 10px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-3, #222222);
  border: var(--border-neu);
  color: var(--c-text-2);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
}

.ym-mini-action-btn:hover {
  color: var(--c-text-1);
  background: var(--c-bg-4);
}

/* Selectable track rows */
.ym-selectable-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.ym-track-flex {
  flex: 1;
  min-width: 0;
}

.ym-checkbox-btn {
  width: 24px;
  height: 24px;
  border-radius: 7px;
  background: var(--c-bg-1, #121212);
  border: 1.5px solid rgba(255, 255, 255, 0.2);
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark),
    inset -1px -1px 2px var(--sh-inset-light);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #0d0d0d;
  cursor: pointer;
  flex-shrink: 0;
  padding: 0;
}

.ym-checkbox-btn.checked {
  background: #ffcc00;
  border-color: #ffdb4d;
  box-shadow: 0 0 8px rgba(255, 204, 0, 0.35);
}

.ym-likes-filter-notice {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 14px;
  background: var(--c-bg-2, #1a1a1a);
  border: 1px solid rgba(255, 204, 0, 0.25);
  border-radius: var(--r-md, 12px);
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--c-text-1, #ffffff);
}

.clear-filter-mini-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: var(--c-bg-3, #222222);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-sm, 8px);
  color: #ffdb4d;
  font-size: 11px;
  padding: 4px 10px;
  cursor: pointer;
  font-family: inherit;
}

.clear-filter-mini-btn:hover {
  background: rgba(255, 204, 0, 0.2);
  color: #fff;
}

/* Header Card */
.ym-likes-header-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-lg, 16px);
  box-shadow:
    5px 5px 12px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 6px var(--sh-light, rgba(255, 255, 255, 0.055));
  margin-bottom: 16px;
  flex-wrap: wrap;
  gap: 12px;
}

.ym-likes-user-bar {
  display: flex;
  align-items: center;
  gap: 12px;
}

.ym-likes-avatar {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  border: 2px solid #ffcc00;
  object-fit: cover;
}

.ym-likes-avatar-placeholder {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: var(--c-bg-1, #121212);
  color: #ffcc00;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 204, 0, 0.25);
}

.ym-likes-user-meta {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.ym-likes-username {
  font-size: 15px;
  font-weight: 700;
  color: var(--c-text-1, #ffffff);
}

.ym-user-badges-row {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.ym-meta-stat-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: var(--c-bg-3, #222222);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-full, 9999px);
  padding: 3px 10px;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  color: var(--c-text-2, #b3b3b3);
  cursor: pointer;
  font-family: inherit;
}

.ym-meta-stat-pill:hover,
.ym-meta-stat-pill.active {
  background: var(--c-bg-1, #121212);
  border-color: rgba(255, 204, 0, 0.4);
  color: #ffdb4d;
}

.ym-likes-header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.ym-sync-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  background: linear-gradient(145deg, #ffdb4d 0%, #f5be00 100%);
  color: #0d0d0d;
  border: none;
  border-radius: var(--r-full, 9999px);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  box-shadow:
    3px 3px 8px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    0 2px 10px rgba(255, 204, 0, 0.25);
  transition: transform var(--dur-fast, 150ms) var(--ease-out);
  font-family: inherit;
}

.ym-sync-btn:hover:not(:disabled) {
  background: linear-gradient(145deg, #ffe26a 0%, #ffcc00 100%);
  transform: translateY(-1px);
}

.ym-sync-btn:active:not(:disabled) {
  transform: scale(0.97);
}

.ym-sync-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.ym-refresh-icon-btn {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: var(--c-bg-3, #222222);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  color: var(--c-text-2, #b3b3b3);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow:
    3px 3px 6px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 4px var(--sh-light, rgba(255, 255, 255, 0.055));
}

.ym-refresh-icon-btn:hover:not(:disabled) {
  background: var(--c-bg-4, #2a2a2a);
  color: var(--c-text-1, #ffffff);
}

.ym-refresh-icon-btn:active:not(:disabled) {
  transform: scale(0.95);
}

.spin-icon {
  animation: spin 1s linear infinite;
}

.ym-sync-progress-banner {
  padding: 12px 14px;
  background: var(--c-bg-2, #1a1a1a);
  border: 1px solid rgba(255, 204, 0, 0.25);
  border-radius: var(--r-md, 12px);
  box-shadow:
    4px 4px 10px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 5px var(--sh-light, rgba(255, 255, 255, 0.055));
  margin-bottom: 14px;
}

.ym-pulse-icon {
  animation: pulse 1.5s ease-in-out infinite;
  color: #ffdb4d;
}

.ym-sync-info-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  font-weight: 600;
  color: var(--c-text-1, #ffffff);
  margin-bottom: 8px;
}

.ym-sync-count {
  font-variant-numeric: tabular-nums;
}

.ym-sync-msg {
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 80%;
}

.ym-sync-bar-track {
  height: 5px;
  background: var(--c-bg-0, #0d0d0d);
  border-radius: var(--r-full, 9999px);
  overflow: hidden;
  box-shadow:
    inset 1px 1px 3px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 2px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
}

.ym-sync-bar-fill {
  width: 100%;
  height: 100%;
  background: #ffcc00;
  border-radius: var(--r-full, 9999px);
  transform-origin: left;
  transition: transform var(--dur-base, 220ms) var(--ease-out);
}

/* Playlists Grid */
.ym-playlists-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 16px;
  margin-top: 12px;
}

.ym-playlist-card {
  position: relative;
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-lg, 16px);
  box-shadow:
    5px 5px 12px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 6px var(--sh-light, rgba(255, 255, 255, 0.055));
  overflow: hidden;
  cursor: pointer;
  transition:
    transform var(--dur-base, 220ms) var(--ease-out),
    background-color var(--dur-base, 220ms) var(--ease-out),
    box-shadow var(--dur-base, 220ms) var(--ease-out);
  display: flex;
  flex-direction: column;
}

.ym-playlist-card:hover {
  background: var(--c-bg-3, #222222);
  transform: translateY(-3px);
  box-shadow:
    8px 8px 18px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -3px -3px 8px var(--sh-light, rgba(255, 255, 255, 0.055));
}

.ym-playlist-card:active {
  transform: scale(0.98);
}

.ym-card-artwork-box {
  position: relative;
  width: 100%;
  padding-top: 100%;
  background: var(--c-bg-1, #121212);
  overflow: hidden;
}

.ym-card-artwork {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform var(--dur-slow, 320ms) var(--ease-out);
}

.ym-playlist-card:hover .ym-card-artwork {
  transform: scale(1.05);
}

.ym-card-artwork-placeholder {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: rgba(255, 204, 0, 0.45);
  background: var(--c-bg-1, #121212);
}

.ym-card-badge-layer {
  position: absolute;
  top: 8px;
  right: 8px;
  display: flex;
  gap: 4px;
}

.ym-card-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 10px;
  font-weight: 700;
  padding: 3px 8px;
  border-radius: 999px;
  backdrop-filter: blur(8px);
}

.ym-card-pill.liked {
  background: rgba(255, 30, 70, 0.85);
  color: #fff;
}

.ym-card-pill.created {
  background: rgba(255, 204, 0, 0.9);
  color: #0d0d0d;
}

.ym-card-body {
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  flex: 1;
}

.ym-card-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--c-text-1, #ffffff);
  margin: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ym-card-author {
  font-size: 12px;
  color: var(--c-text-3, #808080);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ym-card-footer-row {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--c-text-3, #808080);
  margin-top: 4px;
}

.ym-card-hover-action {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 8px;
  background: var(--c-bg-1, #121212);
  border-top: 1px solid rgba(255, 255, 255, 0.04);
  color: #ffdb4d;
  font-size: 11px;
  font-weight: 600;
  transition:
    background-color var(--dur-fast, 150ms) var(--ease-out),
    color var(--dur-fast, 150ms) var(--ease-out);
}

.ym-playlist-card:hover .ym-card-hover-action {
  background: #ffcc00;
  color: #0d0d0d;
}

/* Playlist Detail View */
.ym-playlist-detail-container {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.ym-back-to-playlists-btn {
  align-self: flex-start;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 14px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  box-shadow:
    3px 3px 6px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 4px var(--sh-light, rgba(255, 255, 255, 0.055));
  color: var(--c-text-2, #b3b3b3);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  font-family: inherit;
}

.ym-back-to-playlists-btn:hover {
  background: var(--c-bg-3, #222222);
  color: var(--c-text-1, #ffffff);
  transform: translateX(-2px);
}

.ym-playlist-banner-card {
  display: flex;
  gap: 20px;
  padding: 18px;
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-lg, 16px);
  box-shadow:
    6px 6px 14px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -3px -3px 8px var(--sh-light, rgba(255, 255, 255, 0.055));
  align-items: center;
  flex-wrap: wrap;
}

.ym-playlist-cover-wrap {
  width: 120px;
  height: 120px;
  border-radius: var(--r-md, 12px);
  overflow: hidden;
  box-shadow:
    4px 4px 10px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 5px var(--sh-light, rgba(255, 255, 255, 0.055));
  flex-shrink: 0;
}

.ym-playlist-cover {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.ym-playlist-cover-placeholder {
  width: 100%;
  height: 100%;
  background: var(--c-bg-1, #121212);
  color: #ffcc00;
  display: flex;
  align-items: center;
  justify-content: center;
}

.ym-playlist-info-meta {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
  min-width: 240px;
}

.ym-playlist-type-tag {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: #ffdb4d;
}

.ym-playlist-title {
  font-size: 22px;
  font-weight: 800;
  color: var(--c-text-1, #ffffff);
  margin: 0;
  line-height: 1.2;
}

.ym-playlist-sub-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--c-text-2, #b3b3b3);
  flex-wrap: wrap;
}

.ym-dot-divider {
  color: var(--c-text-3, #808080);
}

.ym-playlist-actions-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 8px;
  flex-wrap: wrap;
}

.ym-playlist-main-sync-btn {
  padding: 9px 18px;
  font-size: 13px;
}

.ym-link-external-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-3, #222222);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  color: var(--c-text-2, #b3b3b3);
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
}

.ym-link-external-btn:hover {
  background: var(--c-bg-4, #2a2a2a);
  color: var(--c-text-1, #ffffff);
}

/* Not connected banner */
.ym-not-connected-banner {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 36px 16px;
  background: var(--c-bg-1, #121212);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  border-radius: var(--r-lg, 16px);
  box-shadow:
    inset 3px 3px 8px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -2px -2px 5px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
  margin-top: 16px;
}

.ym-banner-icon {
  width: 56px;
  height: 56px;
  border-radius: 50%;
  background: var(--c-bg-2, #1a1a1a);
  color: #ffcc00;
  box-shadow:
    4px 4px 10px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 5px var(--sh-light, rgba(255, 255, 255, 0.055));
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 12px;
}

.ym-banner-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--c-text-1, #ffffff);
  margin: 0 0 6px 0;
}

.ym-banner-desc {
  font-size: 13px;
  color: var(--c-text-2, #b3b3b3);
  max-width: 440px;
  line-height: 1.5;
  margin: 0 0 16px 0;
}

.ym-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 9px 18px;
  border-radius: var(--r-full, 9999px);
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  border: none;
  font-family: inherit;
}

.ym-btn.primary {
  background: linear-gradient(145deg, #ffdb4d 0%, #f5be00 100%);
  color: #0d0d0d;
  box-shadow:
    4px 4px 10px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    0 4px 12px rgba(255, 204, 0, 0.25);
}

.ym-btn.primary:hover {
  background: linear-gradient(145deg, #ffe26a 0%, #ffcc00 100%);
  transform: translateY(-1px);
}

.ym-btn.primary:active {
  transform: scale(0.97);
}
</style>
