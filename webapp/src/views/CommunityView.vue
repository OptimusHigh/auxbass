<template>
  <div class="user-profile-view">
    <!-- Loading -->
    <div v-if="loading" class="loading-container">
      <div class="spinner"></div>
    </div>

    <!-- Error / Not found -->
    <div v-else-if="error || !community" class="empty-state tab-pane-bounded">
      <div class="empty-icon"><Radio :size="48" /></div>
      <h2>Сообщество не найдено</h2>
      <p>{{ error || 'Возможно, оно было удалено или скрыто администратором.' }}</p>
      <button class="btn-pill-secondary" @click="router.push('/friends?tab=communities')">
        К списку пабликов
      </button>
    </div>

    <template v-else>
      <!-- ═══ 1. Hero Card (Hartracer Profile Architecture) ═══ -->
      <CommunityHeroCard
        class="profile-hero-wrapper"
        :community="community"
        :activeTab="activeTab"
        :followLoading="followLoading"
        :isPinned="uiStore.isCommunityPinned(community.id)"
        :releasesCount="releases.length"
        :albumsCount="albums.length"
        @selectTab="selectTab"
        @play="playAllTracks(false)"
        @shuffle="playAllTracks(true)"
        @follow="toggleFollow"
        @togglePin="togglePinSidebar"
        @share="handleShareCommunity"
      />

      <!-- ═══ Live Import Backfill Progress Banner ═══ -->
      <section v-if="importStatus && importStatus.status === 'running'" class="comm-backfill-banner profile-imports-wrapper">
        <div class="backfill-header">
          <div class="backfill-title">
            <Loader2 :size="16" class="spin" />
            <span>Подтягиваем медиа из канала…</span>
          </div>
          <span class="backfill-counter">
            {{ importStatus.media_done }} / {{ importStatus.media_total }}
            (треков: {{ importStatus.audio_linked }}, фото: {{ importStatus.photos_linked }})
          </span>
        </div>
        <div class="backfill-progress-track">
          <div class="backfill-progress-fill" :style="{ width: `${backfillPercent}%` }"></div>
        </div>
      </section>

      <!-- ═══════════════════════════════════════════
           TAB 1: OVERVIEW (Дефолтная витрина канала)
           ═══════════════════════════════════════════ -->
      <div v-show="activeTab === 'overview'" class="tab-pane tab-pane-overview">
        <div v-if="loadingOverview" class="overview-loading">
          <section class="profile-section">
            <div class="section-header"><div class="skeleton-section-title"></div></div>
            <div class="horizontal-scroll">
              <div v-for="i in 5" :key="i" class="feed-card-skeleton">
                <div class="skeleton-feed-cover"></div>
                <div class="skeleton-feed-title"></div>
                <div class="skeleton-feed-sub"></div>
              </div>
            </div>
          </section>
        </div>

        <template v-else>
          <!-- Pinned Post Spotlight (if exists) -->
          <section v-if="pinnedPost" class="profile-section pinned-spotlight-section">
            <div class="pinned-spotlight">
              <div class="pinned-spotlight-head">
                <span class="pinned-label">
                  <Pin :size="12" />
                  <span>Закреплённый пост</span>
                </span>
                <button class="section-link" @click="selectTab('posts')">К ленте</button>
              </div>
              <p v-if="pinnedPost.text" class="pinned-spotlight-text">{{ pinnedPost.text }}</p>
              <div v-if="pinnedPost.tracks?.length" class="pinned-spotlight-actions">
                <button class="spotlight-play-btn" @click="playPostTracks(pinnedPost)">
                  <Play :size="14" fill="currentColor" />
                  <span>Слушать ({{ formatTrackCount(pinnedPost.tracks.length) }})</span>
                </button>
              </div>
            </div>
          </section>

          <!-- Shelf 1: Releases & Compilations (Horizontal Scroll) -->
          <section v-if="releases.length > 0" class="profile-section">
            <div class="section-header">
              <h2 class="section-title clickable" @click="selectTab('albums')">Релизы и подборки</h2>
              <div class="section-actions">
                <button class="section-link" @click="selectTab('albums')">Все {{ releases.length }}</button>
                <button
                  class="scroll-arrow-btn"
                  :disabled="!releasesScroll.canScrollLeft.value"
                  @click="releasesScroll.scroll('left')"
                  aria-label="Назад"
                >
                  <ChevronLeft :size="16" />
                </button>
                <button
                  class="scroll-arrow-btn"
                  :disabled="!releasesScroll.canScrollRight.value"
                  @click="releasesScroll.scroll('right')"
                  aria-label="Вперёд"
                >
                  <ChevronRight :size="16" />
                </button>
              </div>
            </div>
            <div class="horizontal-scroll" :ref="releasesScroll.containerRef">
              <div
                v-for="rel in releases.slice(0, 20)"
                :key="rel.post_id"
                class="feed-card"
                @click="playRelease(rel)"
              >
                <div class="feed-card-cover">
                  <img
                    v-if="rel.cover_url"
                    :src="getCoverUrl(rel.cover_url, CoverSize.MEDIUM)"
                    alt=""
                    loading="lazy"
                  />
                  <Disc3 v-else :size="32" />
                  <button class="play-overlay" @click.stop="playRelease(rel)" title="Слушать релиз">
                    <Play :size="18" fill="currentColor" />
                  </button>
                </div>
                <div class="feed-card-info">
                  <div class="feed-card-title">{{ rel.title }}</div>
                  <div class="feed-card-subtitle">{{ formatTrackCount(rel.track_count) }}</div>
                </div>
              </div>
            </div>
          </section>

          <!-- Shelf 2: Recognized Albums (Horizontal Scroll) -->
          <section v-if="albums.length > 0" class="profile-section">
            <div class="section-header">
              <h2 class="section-title clickable" @click="selectTab('albums')">Альбомы</h2>
              <div class="section-actions">
                <button class="section-link" @click="selectTab('albums')">Все {{ albums.length }}</button>
                <button
                  class="scroll-arrow-btn"
                  :disabled="!albumsScroll.canScrollLeft.value"
                  @click="albumsScroll.scroll('left')"
                  aria-label="Назад"
                >
                  <ChevronLeft :size="16" />
                </button>
                <button
                  class="scroll-arrow-btn"
                  :disabled="!albumsScroll.canScrollRight.value"
                  @click="albumsScroll.scroll('right')"
                  aria-label="Вперёд"
                >
                  <ChevronRight :size="16" />
                </button>
              </div>
            </div>
            <div class="horizontal-scroll" :ref="albumsScroll.containerRef">
              <div
                v-for="album in albums.slice(0, 20)"
                :key="album.id"
                class="feed-card"
                @click="router.push(`/album/${album.id}`)"
              >
                <div class="feed-card-cover">
                  <img
                    v-if="album.cover_url"
                    :src="getCoverUrl(album.cover_url, CoverSize.MEDIUM)"
                    alt=""
                    loading="lazy"
                  />
                  <Disc3 v-else :size="32" />
                  <button class="play-overlay" @click.stop="shuffleAlbum(album)" title="Слушать альбом">
                    <Play :size="18" fill="currentColor" />
                  </button>
                </div>
                <div class="feed-card-info">
                  <div class="feed-card-title">{{ album.name }}</div>
                  <div class="feed-card-subtitle">{{ album.artist || 'Альбом' }}</div>
                </div>
              </div>
            </div>
          </section>

          <!-- Showcase 3: Top / Recent Tracks -->
          <section v-if="overviewTracks.length > 0" class="profile-section">
            <div class="section-header">
              <h2 class="section-title clickable" @click="selectTab('tracks')">Треки</h2>
              <button class="section-link" @click="selectTab('tracks')">
                Все {{ community.tracks_count || overviewTracks.length }}
              </button>
            </div>
            <div class="profile-tracks-list">
              <TrackItem
                v-for="(track, index) in overviewTracks.slice(0, 5)"
                :key="track.id"
                :track="track"
                :trackNumber="index + 1"
                :isPlaying="playerStore.currentTrack?.id === track.id && playerStore.isPlaying"
                :isLiked="!!track.is_liked || libraryStore.isTrackLiked(track.id)"
                :showAddToLibrary="true"
                :inLibrary="isTrackInLibrary(track)"
                @click="playCommunityTrack(track, overviewTracks)"
                @like="handleLikeTrack(track)"
                @addToLibrary="toggleAddToLibrary(track)"
                @download="handleDirectDownload(track)"
                @hdNotice="handleHdNotice(track)"
                @menu="(e) => openMenu('track', track, 'community', e)"
              />
            </div>
            <button
              v-if="(community.tracks_count || overviewTracks.length) > 5"
              class="profile-view-more-btn"
              @click="selectTab('tracks')"
            >
              <span>Показать все {{ community.tracks_count || overviewTracks.length }} треков</span>
              <ChevronRight :size="16" />
            </button>
          </section>

          <!-- Showcase 4: Recent Posts Preview -->
          <section v-if="overviewPosts.length > 0" class="profile-section">
            <div class="section-header">
              <h2 class="section-title clickable" @click="selectTab('posts')">Свежее в ленте</h2>
              <button class="section-link" @click="selectTab('posts')">
                Все посты ({{ community.posts_count }})
              </button>
            </div>
            <div class="comm-posts-list">
              <CommunityPostCard
                v-for="post in overviewPosts"
                :key="`ov-${post.id}`"
                :post="post"
                :community="community"
                :activeHashtag="activeHashtag"
                :currentTrackId="playerStore.currentTrack?.id"
                :isPlaying="playerStore.isPlaying"
                :inLibraryIds="inLibraryIds"
                @like="togglePostLike"
                @delete="handleDeletePost"
                @filterTag="onTagFromOverview"
                @openPhoto="lightboxUrl = $event"
                @playTrack="playCommunityTrack"
                @trackMenu="(track, e) => openMenu('track', track, 'community', e)"
                @queueTrack="queueSingleTrack"
                @queuePost="queuePostTracks"
                @addToLibrary="toggleAddToLibrary"
                @share="sharePost"
              />
            </div>
          </section>

          <!-- Empty overview -->
          <div
            v-if="overviewTracks.length === 0 && releases.length === 0 && albums.length === 0 && overviewPosts.length === 0"
            class="empty-state"
          >
            <div class="empty-icon"><Music :size="48" /></div>
            <h2>В канале пока пусто</h2>
            <p v-if="community.is_owner">
              Новые посты появятся здесь автоматически. Чтобы загрузить старую историю, откройте вкладку «Управление» и загрузите <code>messages.html</code>.
            </p>
            <p v-else>Администратор канала ещё не добавил музыку и посты.</p>
            <button v-if="community.is_owner" class="neu-btn-primary" @click="selectTab('manage')">
              <UploadCloud :size="16" />
              <span>Импортировать историю</span>
            </button>
          </div>
        </template>
      </div>

      <!-- ═══════════════════════════════════════════
           TAB 2: TRACKS (Все треки сообщества)
           ═══════════════════════════════════════════ -->
      <div v-show="activeTab === 'tracks'" class="tab-pane tab-pane-bounded">
        <div class="tracks-toolbar">
          <div class="neu-search-box">
            <Search :size="15" class="search-icon" />
            <input
              v-model="trackSearch"
              type="text"
              placeholder="Поиск трека в канале..."
              @input="debouncedFetchTracks"
            />
            <button v-if="trackSearch" class="clear-btn" @click="trackSearch = ''; fetchTracks(1)">
              <X :size="14" />
            </button>
          </div>
        </div>

        <div v-if="loadingTracks && tracks.length === 0" class="loading-container">
          <div class="spinner"></div>
        </div>

        <div v-else-if="tracks.length === 0" class="empty-state">
          <div class="empty-icon"><Music :size="44" /></div>
          <h3>Треки не найдены</h3>
          <p>Когда в канале появятся аудиозаписи (или завершится импорт истории), они соберутся здесь.</p>
        </div>

        <div v-else class="profile-tracks-list">
          <TrackItem
            v-for="(track, index) in tracks"
            :key="track.id"
            :track="track"
            :trackNumber="index + 1"
            :isPlaying="playerStore.currentTrack?.id === track.id && playerStore.isPlaying"
            :isLiked="!!track.is_liked || libraryStore.isTrackLiked(track.id)"
            :showAddToLibrary="true"
            :inLibrary="isTrackInLibrary(track)"
            @click="playCommunityTrack(track, tracks)"
            @like="handleLikeTrack(track)"
            @addToLibrary="toggleAddToLibrary(track)"
            @download="handleDirectDownload(track)"
            @hdNotice="handleHdNotice(track)"
            @menu="(e) => openMenu('track', track, 'community', e)"
          />
          <div v-if="hasMoreTracks" class="load-more-row">
            <button class="neu-btn-rubber" :disabled="loadingTracks" @click="fetchTracks(tracksPage + 1, true)">
              <span>Загрузить ещё</span>
            </button>
          </div>
        </div>
      </div>

      <!-- ═══════════════════════════════════════════
           TAB 3: RELEASES & ALBUMS
           ═══════════════════════════════════════════ -->
      <div v-show="activeTab === 'albums'" class="tab-pane tab-pane-bounded">
        <div v-if="loadingAlbums" class="loading-container">
          <div class="spinner"></div>
        </div>

        <div v-else-if="releases.length === 0 && albums.length === 0" class="empty-state">
          <div class="empty-icon"><Disc3 :size="44" /></div>
          <h3>Релизов и альбомов пока нет</h3>
          <p>Посты с несколькими треками и распознанные альбомы появятся здесь автоматически.</p>
        </div>

        <template v-else>
          <div v-if="releases.length" class="comm-sub-block">
            <h3 class="sub-block-title">Подборки и релизы</h3>
            <div class="releases-grid">
              <div
                v-for="rel in releases"
                :key="rel.post_id"
                class="feed-card release-grid-card"
                @click="playRelease(rel)"
              >
                <div class="feed-card-cover">
                  <img v-if="rel.cover_url" :src="getCoverUrl(rel.cover_url, CoverSize.MEDIUM)" alt="" loading="lazy" />
                  <Disc3 v-else :size="36" />
                  <button class="play-overlay" @click.stop="playRelease(rel)" title="Слушать релиз">
                    <Play :size="18" fill="currentColor" />
                  </button>
                </div>
                <div class="feed-card-info">
                  <div class="feed-card-title">{{ rel.title }}</div>
                  <div class="feed-card-subtitle">{{ formatTrackCount(rel.track_count) }}</div>
                </div>
              </div>
            </div>
          </div>

          <div v-if="albums.length" class="comm-sub-block">
            <h3 class="sub-block-title">Распознанные альбомы</h3>
            <div class="releases-grid">
              <div
                v-for="alb in albums"
                :key="alb.id"
                class="feed-card release-grid-card"
                @click="router.push(`/album/${alb.id}`)"
              >
                <div class="feed-card-cover">
                  <img v-if="alb.cover_url" :src="getCoverUrl(alb.cover_url, CoverSize.MEDIUM)" alt="" loading="lazy" />
                  <Disc3 v-else :size="36" />
                  <button class="play-overlay" @click.stop="shuffleAlbum(alb)" title="Слушать альбом">
                    <Play :size="18" fill="currentColor" />
                  </button>
                </div>
                <div class="feed-card-info">
                  <div class="feed-card-title">{{ alb.name }}</div>
                  <div class="feed-card-subtitle">{{ alb.artist }} • {{ formatTrackCount(alb.track_count) }}</div>
                </div>
              </div>
            </div>
          </div>
        </template>
      </div>

      <!-- ═══════════════════════════════════════════
           TAB 4: POSTS / FEED (Лента канала)
           ═══════════════════════════════════════════ -->
      <div v-show="activeTab === 'posts'" class="tab-pane tab-pane-bounded">
        <div class="wall-filters-bar">
          <button
            class="wall-filter-chip"
            :class="{ active: !onlyMusicPosts && !activeHashtag }"
            @click="resetPostFilters"
          >
            <Flame :size="14" />
            <span>Все посты</span>
          </button>

          <button
            class="wall-filter-chip"
            :class="{ active: onlyMusicPosts }"
            @click="toggleOnlyMusic"
          >
            <Headphones :size="14" />
            <span>Только с музыкой</span>
          </button>

          <button
            v-if="activeHashtag"
            class="wall-filter-chip active"
            @click="clearHashtagFilter"
          >
            <span>#{{ activeHashtag }}</span>
            <X :size="13" />
          </button>
        </div>

        <div v-if="loadingPosts && visiblePosts.length === 0" class="comm-posts-skeletons">
          <div v-for="i in 3" :key="i" class="comm-post-skeleton">
            <div class="sk-line w-40"></div>
            <div class="sk-line w-85"></div>
            <div class="sk-line w-65"></div>
          </div>
        </div>

        <div v-else-if="visiblePosts.length === 0" class="empty-state">
          <div class="empty-icon"><FileText :size="42" /></div>
          <h3>Посты не найдены</h3>
          <p v-if="onlyMusicPosts">В канале пока нет постов с прикреплёнными аудиофайлами.</p>
          <p v-else>В этом паблике пока нет записей{{ activeHashtag ? ` с тегом #${activeHashtag}` : '' }}.</p>
        </div>

        <div v-else class="comm-posts-list">
          <CommunityPostCard
            v-for="post in visiblePosts"
            :key="post.id"
            :post="post"
            :community="community"
            :activeHashtag="activeHashtag"
            :currentTrackId="playerStore.currentTrack?.id"
            :isPlaying="playerStore.isPlaying"
            :inLibraryIds="inLibraryIds"
            @like="togglePostLike"
            @delete="handleDeletePost"
            @filterTag="filterByHashtag"
            @openPhoto="lightboxUrl = $event"
            @playTrack="playCommunityTrack"
            @trackMenu="(track, e) => openMenu('track', track, 'community', e)"
            @queueTrack="queueSingleTrack"
            @queuePost="queuePostTracks"
            @addToLibrary="toggleAddToLibrary"
            @share="sharePost"
          />

          <div v-if="hasMorePosts" class="load-more-row">
            <button class="neu-btn-rubber" v-smooth-size :disabled="loadingMorePosts" @click="loadMorePosts">
              <Loader2 v-if="loadingMorePosts" :size="15" class="spin" />
              <span>{{ loadingMorePosts ? 'Загрузка…' : 'Показать ещё посты' }}</span>
            </button>
          </div>
        </div>
      </div>

      <!-- ═══════════════════════════════════════════
           TAB 5: MANAGE & IMPORT (Owner only)
           ═══════════════════════════════════════════ -->
      <div v-if="community.is_owner" v-show="activeTab === 'manage'" class="tab-pane tab-pane-bounded">
        <div class="comm-manage-section">
          <div class="manage-card neu-card">
            <div class="manage-card-head">
              <UploadCloud :size="20" class="accent-icon" />
              <div>
                <h3>Импорт истории из Telegram Desktop</h3>
                <p>
                  В Telegram Desktop откройте канал → <b>⋮ → Экспорт истории чата</b> → выберите формат
                  <b>HTML</b> (файл <code>messages.html</code>) или <b>JSON</b> (<code>result.json</code>).
                </p>
              </div>
            </div>

            <div class="import-note-box neu-card-inset">
              <Sparkles :size="15" />
              <span>
                Стена с текстами и ссылками появится <b>мгновенно</b>, а бот тихо подтянет <code>file_id</code>
                только для постов с музыкой и картинками — без спама в канал.
              </span>
            </div>

            <div class="import-upload-row">
              <label class="file-picker-btn neu-btn-rubber">
                <FileUp :size="16" />
                <span>{{ selectedFiles.length ? `Выбрано файлов: ${selectedFiles.length}` : 'Выбрать messages.html / result.json' }}</span>
                <input
                  type="file"
                  accept=".html,.htm,.json"
                  multiple
                  class="hidden-file-input"
                  @change="onExportFilesSelected"
                />
              </label>

              <button
                class="neu-btn-primary"
                v-smooth-size
                :disabled="!selectedFiles.length || importingExport"
                @click="uploadExportFiles"
              >
                <Loader2 v-if="importingExport" :size="15" class="spin" />
                <span>{{ importingExport ? 'Загрузка…' : 'Запустить импорт' }}</span>
              </button>
            </div>
          </div>

          <div class="manage-card neu-card">
            <div class="manage-card-head">
              <Settings :size="20" class="accent-icon" />
              <div>
                <h3>Настройки страницы канала</h3>
                <p>Настройте отображение, тип страницы и видимость в каталоге.</p>
              </div>
            </div>

            <div class="manage-form">
              <label class="form-field">
                <span>Название</span>
                <input v-model="editForm.title" type="text" class="neu-input" />
              </label>

              <label class="form-field">
                <span>Короткая ссылка (slug)</span>
                <div class="slug-input-wrap">
                  <span class="slug-prefix">/c/</span>
                  <input v-model="editForm.slug" type="text" class="neu-input" />
                </div>
              </label>

              <label class="form-field">
                <span>Описание</span>
                <textarea v-model="editForm.description" rows="3" class="neu-input"></textarea>
              </label>

              <div class="form-row-2">
                <label class="form-field">
                  <span>Тип сообщества</span>
                  <select v-model="editForm.kind" class="neu-input">
                    <option value="artist">Канал артиста</option>
                    <option value="public">Тематический паблик</option>
                  </select>
                </label>

                <label class="form-checkbox">
                  <input v-model="editForm.is_public" type="checkbox" />
                  <span>Показывать в общем каталоге пабликов</span>
                </label>
              </div>

              <div class="manage-form-actions">
                <button class="neu-btn-primary" v-smooth-size :disabled="savingEdit" @click="saveCommunitySettings">
                  <Check :size="15" />
                  <span>{{ savingEdit ? 'Сохранение…' : 'Сохранить изменения' }}</span>
                </button>
                <button class="neu-btn-rubber" :disabled="refreshingTg" @click="refreshFromTelegram">
                  <RefreshCw :size="15" :class="{ spin: refreshingTg }" />
                  <span>Обновить аватар и данные из Telegram</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <!-- Photo Lightbox -->
    <Teleport to="body">
      <div v-if="lightboxUrl" class="comm-lightbox" @click="lightboxUrl = null">
        <button class="lightbox-close" @click.stop="lightboxUrl = null" aria-label="Закрыть">
          <X :size="22" />
        </button>
        <img :src="lightboxUrl" alt="" @click.stop />
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Disc3,
  FileText,
  FileUp,
  Flame,
  Headphones,
  Loader2,
  Music,
  Pin,
  Play,
  Radio,
  RefreshCw,
  Search,
  Settings,
  Sparkles,
  UploadCloud,
  X,
} from 'lucide-vue-next'
import { communitiesApi, tracksApi } from '@/api'
import { usePlayerStore } from '@/stores/player'
import { useLibraryStore } from '@/stores/library'
import { useUIStore } from '@/stores/ui'
import { useContextMenu } from '@/composables/useContextMenu'
import { useTrackActions } from '@/composables/useTrackActions'
import { useHorizontalScroll } from '@/composables/useHorizontalScroll'
import { useShare } from '@/composables/useShare'
import { CoverSize, formatTrackCount, getCoverUrl } from '@/utils'
import TrackItem from '@/components/TrackItem.vue'
import CommunityHeroCard from '@/views/community/CommunityHeroCard.vue'
import CommunityPostCard from '@/views/community/CommunityPostCard.vue'

const route = useRoute()
const router = useRouter()
const playerStore = usePlayerStore()
const libraryStore = useLibraryStore()
const uiStore = useUIStore()
const { openMenu } = useContextMenu()
const { handleLikeTrack, handleDirectDownload, handleHdNotice } = useTrackActions()
const { copyLink } = useShare()

const loading = ref(true)
const error = ref(null)
const community = ref(null)
const activeTab = ref('overview')
const followLoading = ref(false)

// Overview state
const loadingOverview = ref(false)
const overviewTracks = ref([])
const overviewPosts = ref([])
const releasesScroll = useHorizontalScroll()
const albumsScroll = useHorizontalScroll()

// Posts tab state
const posts = ref([])
const loadingPosts = ref(false)
const loadingMorePosts = ref(false)
const postsPage = ref(1)
const hasMorePosts = ref(false)
const onlyMusicPosts = ref(false)
const activeHashtag = ref(null)
const lightboxUrl = ref(null)

// Tracks tab state
const tracks = ref([])
const loadingTracks = ref(false)
const tracksPage = ref(1)
const hasMoreTracks = ref(false)
const trackSearch = ref('')
let searchTimer = null

// Releases & Albums state
const releases = ref([])
const albums = ref([])
const loadingAlbums = ref(false)
const albumsLoaded = ref(false)

// Manage / Import state
const selectedFiles = ref([])
const importingExport = ref(false)
const importStatus = ref(null)
let importPollTimer = null

const editForm = ref({
  title: '',
  slug: '',
  description: '',
  kind: 'public',
  is_public: true,
})
const savingEdit = ref(false)
const refreshingTg = ref(false)

const inLibraryIds = computed(() => new Set((libraryStore.tracks || []).map((t) => t.id)))

const pinnedPost = computed(() => {
  const fromList = posts.value.find((p) => p.is_pinned) || overviewPosts.value.find((p) => p.is_pinned)
  return fromList || null
})

// Strictly prevent empty text-only cards when "Только с музыкой" is active
const visiblePosts = computed(() => {
  if (!onlyMusicPosts.value) return posts.value
  return posts.value.filter((p) => Array.isArray(p.tracks) && p.tracks.length > 0)
})

const backfillPercent = computed(() => {
  if (!importStatus.value || !importStatus.value.media_total) return 0
  return Math.min(100, Math.round((importStatus.value.media_done / importStatus.value.media_total) * 100))
})

watch(
  () => [releases.value, albums.value],
  () => {
    nextTick(() => {
      releasesScroll.updateScrollState()
      albumsScroll.updateScrollState()
    })
  },
  { deep: true }
)

const syncEditForm = (comm) => {
  if (!comm) return
  editForm.value = {
    title: comm.title || '',
    slug: comm.slug || '',
    description: comm.description || '',
    kind: comm.kind || 'public',
    is_public: comm.is_public !== false,
  }
}

const loadOverviewData = async (slug) => {
  loadingOverview.value = true
  try {
    const [trRes, albRes, postRes] = await Promise.all([
      communitiesApi.getTracks(slug, { page: 1, per_page: 10 }),
      communitiesApi.getAlbums(slug),
      communitiesApi.getPosts(slug, { page: 1, per_page: 6 }),
    ])
    overviewTracks.value = trRes.data?.items || []
    releases.value = albRes.data?.releases || []
    albums.value = albRes.data?.albums || []
    albumsLoaded.value = true
    const fetchedPosts = postRes.data?.items || []
    overviewPosts.value = fetchedPosts.slice(0, 2)
    if (posts.value.length === 0) {
      posts.value = fetchedPosts
      hasMorePosts.value = !!postRes.data?.has_more
    }
  } catch (e) {
    console.error('Failed to load community overview:', e)
  } finally {
    loadingOverview.value = false
  }
}

const fetchCommunity = async () => {
  const slug = route.params.slug
  if (!slug) return
  loading.value = true
  error.value = null
  try {
    const res = await communitiesApi.getDetail(slug)
    community.value = res.data
    importStatus.value = res.data.import_status || null
    syncEditForm(res.data)
    window.dispatchEvent(new CustomEvent('community:changed'))
    if (importStatus.value?.status === 'running') {
      startImportPolling()
    }
    await loadOverviewData(res.data.slug)
  } catch (e) {
    error.value = e.response?.data?.detail || 'Не удалось загрузить паблик'
  } finally {
    loading.value = false
  }
}

const selectTab = (tab) => {
  activeTab.value = tab
  if (tab === 'tracks' && tracks.value.length === 0) {
    fetchTracks(1, false)
  } else if (tab === 'albums' && !albumsLoaded.value) {
    loadAlbumsTab()
  } else if (tab === 'posts' && posts.value.length === 0) {
    fetchPosts(1, false)
  }
}

const fetchPosts = async (page = 1, append = false) => {
  if (!community.value) return
  if (append) loadingMorePosts.value = true
  else loadingPosts.value = true
  try {
    const params = {
      page,
      per_page: 20,
      only_music: onlyMusicPosts.value,
    }
    if (activeHashtag.value) params.hashtag = activeHashtag.value
    const res = await communitiesApi.getPosts(community.value.slug, params)
    const items = res.data.items || []
    posts.value = append ? [...posts.value, ...items] : items
    postsPage.value = page
    hasMorePosts.value = !!res.data.has_more
  } catch (e) {
    console.error('Failed to load posts:', e)
  } finally {
    loadingPosts.value = false
    loadingMorePosts.value = false
  }
}

const loadMorePosts = () => fetchPosts(postsPage.value + 1, true)

const resetPostFilters = () => {
  onlyMusicPosts.value = false
  activeHashtag.value = null
  fetchPosts(1, false)
}

const toggleOnlyMusic = () => {
  onlyMusicPosts.value = !onlyMusicPosts.value
  fetchPosts(1, false)
}

const filterByHashtag = (tag) => {
  activeHashtag.value = activeHashtag.value === tag ? null : tag
  fetchPosts(1, false)
}

const onTagFromOverview = (tag) => {
  activeHashtag.value = tag
  activeTab.value = 'posts'
  fetchPosts(1, false)
}

const clearHashtagFilter = () => {
  activeHashtag.value = null
  fetchPosts(1, false)
}

const fetchTracks = async (page = 1, append = false) => {
  if (!community.value) return
  loadingTracks.value = true
  try {
    const params = { page, per_page: 50 }
    if (trackSearch.value.trim()) params.search = trackSearch.value.trim()
    const res = await communitiesApi.getTracks(community.value.slug, params)
    const items = res.data.items || []
    tracks.value = append ? [...tracks.value, ...items] : items
    tracksPage.value = page
    hasMoreTracks.value = !!res.data.has_more
  } catch (e) {
    console.error('Failed to load community tracks:', e)
  } finally {
    loadingTracks.value = false
  }
}

const debouncedFetchTracks = () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => fetchTracks(1, false), 300)
}

const loadAlbumsTab = async () => {
  if (!community.value) return
  loadingAlbums.value = true
  try {
    const res = await communitiesApi.getAlbums(community.value.slug)
    releases.value = res.data.releases || []
    albums.value = res.data.albums || []
    albumsLoaded.value = true
  } catch (e) {
    console.error('Failed to load community albums:', e)
  } finally {
    loadingAlbums.value = false
  }
}

const toggleFollow = async () => {
  if (!community.value || followLoading.value) return
  followLoading.value = true
  try {
    if (community.value.is_following) {
      const res = await communitiesApi.unfollow(community.value.slug)
      community.value.is_following = false
      community.value.followers_count = res.data.followers_count
    } else {
      const res = await communitiesApi.follow(community.value.slug)
      community.value.is_following = true
      community.value.followers_count = res.data.followers_count
    }
    window.dispatchEvent(new CustomEvent('community:changed'))
  } catch (e) {
    uiStore.toast.error('Ошибка', e.response?.data?.detail || 'Не удалось обновить подписку')
  } finally {
    followLoading.value = false
  }
}

const togglePinSidebar = () => {
  if (!community.value) return
  const pinned = uiStore.togglePinCommunity(community.value.id)
  if (pinned) {
    uiStore.toast.success('Закреплено в сайдбаре', community.value.title)
  } else {
    uiStore.toast.info('Откреплено из сайдбара', community.value.title)
  }
}

const handleShareCommunity = () => {
  if (!community.value) return
  copyLink({
    type: 'community',
    id: community.value.slug,
    title: community.value.title,
  })
}

const playCommunityTrack = (track, list) => {
  if (!track || !community.value) return
  playerStore.playTrack(track, list, {
    type: 'community',
    id: community.value.slug,
    name: community.value.title,
  })
}

const playAllTracks = async (shuffle = false) => {
  if (!community.value) return
  try {
    if (shuffle) {
      await playerStore.playShuffleAll('community', community.value.slug, community.value.title)
    } else {
      const sourceList = tracks.value.length ? tracks.value : overviewTracks.value
      if (sourceList.length > 0) {
        await playCommunityTrack(sourceList[0], sourceList)
      } else {
        await fetchTracks(1, false)
        if (tracks.value.length > 0) {
          await playCommunityTrack(tracks.value[0], tracks.value)
        } else {
          uiStore.toast.info('Нет треков', 'В канале пока нет доступных для воспроизведения треков')
        }
      }
    }
  } catch (e) {
    uiStore.toast.error('Ошибка воспроизведения', e.message)
  }
}

const playPostTracks = (post) => {
  if (!post.tracks?.length) return
  playCommunityTrack(post.tracks[0], post.tracks)
}

const playRelease = async (rel) => {
  if (!rel.track_ids?.length) return
  try {
    const resolved = await Promise.all(
      rel.track_ids.slice(0, 50).map((id) => tracksApi.getOne(id).then((r) => r.data).catch(() => null))
    )
    const list = resolved.filter(Boolean)
    if (list.length > 0) {
      await playCommunityTrack(list[0], list)
    }
  } catch (e) {
    uiStore.toast.error('Ошибка воспроизведения', e.message)
  }
}

const shuffleAlbum = async (album) => {
  try {
    await playerStore.playShuffleAll('album', album.id, album.name)
  } catch (e) {
    uiStore.toast.error('Ошибка воспроизведения', e.message)
  }
}

const queueSingleTrack = (track) => {
  if (!track) return
  playerStore.addToQueue(track)
  uiStore.toast.success('Добавлено в очередь', track.title || 'Трек')
}

const queuePostTracks = (post) => {
  if (!post?.tracks?.length) return
  for (const tr of post.tracks) {
    playerStore.addToQueue(tr)
  }
  uiStore.toast.success('Добавлено в очередь', formatTrackCount(post.tracks.length))
}

const isTrackInLibrary = (track) => {
  if (track.in_library) return true
  return inLibraryIds.value.has(track.id)
}

const toggleAddToLibrary = async (track) => {
  if (isTrackInLibrary(track)) {
    uiStore.toast.info('Уже в медиатеке', track.title || 'Трек уже добавлен')
    return
  }
  const ok = await libraryStore.addToLibrary(track.id)
  if (ok) {
    track.in_library = true
    uiStore.toast.success('Добавлено в медиатеку', `${track.artist || ''} — ${track.title || ''}`)
  }
}

const togglePostLike = async (post) => {
  try {
    const res = await communitiesApi.togglePostLike(post.id)
    post.is_liked = res.data.liked
    post.likes_count = res.data.likes_count
  } catch {
    uiStore.toast.error('Ошибка', 'Не удалось поставить лайк')
  }
}

const handleDeletePost = async (post) => {
  try {
    await communitiesApi.deletePost(post.id)
    posts.value = posts.value.filter((p) => p.id !== post.id)
    overviewPosts.value = overviewPosts.value.filter((p) => p.id !== post.id)
    if (community.value) community.value.posts_count = Math.max(0, community.value.posts_count - 1)
    window.dispatchEvent(new CustomEvent('community:changed'))
    uiStore.toast.success('Пост удалён со стены')
  } catch (e) {
    uiStore.toast.error('Ошибка', e.response?.data?.detail || 'Не удалось удалить пост')
  }
}

const sharePost = (post) => {
  if (post?.tg_post_url && navigator.clipboard) {
    navigator.clipboard.writeText(post.tg_post_url).then(() => {
      uiStore.toast.success('Ссылка на пост скопирована')
    }).catch(() => handleShareCommunity())
    return
  }
  handleShareCommunity()
}

// Manage & Import handlers
const onExportFilesSelected = (e) => {
  selectedFiles.value = Array.from(e.target.files || [])
}

const startImportPolling = () => {
  stopImportPolling()
  importPollTimer = setInterval(async () => {
    if (!community.value) return
    try {
      const res = await communitiesApi.getImportStatus(community.value.slug)
      importStatus.value = res.data
      if (res.data.status !== 'running') {
        stopImportPolling()
        await fetchCommunity()
        if (activeTab.value === 'tracks') fetchTracks(1, false)
        window.dispatchEvent(new CustomEvent('community:changed'))
        uiStore.toast.success(
          'Синхронизация завершена',
          `Треков: ${res.data.audio_linked}, фото: ${res.data.photos_linked}`
        )
      }
    } catch {
      stopImportPolling()
    }
  }, 2500)
}

const stopImportPolling = () => {
  if (importPollTimer) {
    clearInterval(importPollTimer)
    importPollTimer = null
  }
}

const uploadExportFiles = async () => {
  if (!selectedFiles.value.length || !community.value) return
  importingExport.value = true
  try {
    const res = await communitiesApi.importExport(community.value.slug, selectedFiles.value)
    importStatus.value = res.data.job
    selectedFiles.value = []
    uiStore.toast.success(
      'История загружена',
      `Постов: ${res.data.posts_created + res.data.posts_updated}. Медиа в очереди: ${res.data.media_queued}`
    )
    activeTab.value = 'overview'
    await fetchCommunity()
    window.dispatchEvent(new CustomEvent('community:changed'))
    if (res.data.job?.status === 'running') {
      startImportPolling()
    }
  } catch (e) {
    uiStore.toast.error('Ошибка импорта', e.response?.data?.detail || 'Не удалось обработать файлы')
  } finally {
    importingExport.value = false
  }
}

const saveCommunitySettings = async () => {
  if (!community.value) return
  savingEdit.value = true
  try {
    const res = await communitiesApi.update(community.value.slug, editForm.value)
    const oldSlug = community.value.slug
    community.value = res.data
    syncEditForm(res.data)
    window.dispatchEvent(new CustomEvent('community:changed'))
    uiStore.toast.success('Настройки сохранены')
    if (res.data.slug !== oldSlug) {
      router.replace(`/c/${res.data.slug}`)
    }
  } catch (e) {
    uiStore.toast.error('Ошибка', e.response?.data?.detail || 'Не удалось сохранить')
  } finally {
    savingEdit.value = false
  }
}

const refreshFromTelegram = async () => {
  if (!community.value) return
  refreshingTg.value = true
  try {
    const res = await communitiesApi.refreshInfo(community.value.slug)
    community.value = res.data
    syncEditForm(res.data)
    window.dispatchEvent(new CustomEvent('community:changed'))
    uiStore.toast.success('Данные обновлены из Telegram')
  } catch (e) {
    uiStore.toast.error('Ошибка', e.response?.data?.detail || 'Не удалось обновить данные')
  } finally {
    refreshingTg.value = false
  }
}

watch(
  () => route.params.slug,
  (newSlug, oldSlug) => {
    if (!newSlug || newSlug === oldSlug) return
    if (community.value?.slug === newSlug) return
    stopImportPolling()
    activeTab.value = 'overview'
    overviewTracks.value = []
    overviewPosts.value = []
    posts.value = []
    postsPage.value = 1
    hasMorePosts.value = false
    onlyMusicPosts.value = false
    activeHashtag.value = null
    tracks.value = []
    tracksPage.value = 1
    hasMoreTracks.value = false
    trackSearch.value = ''
    releases.value = []
    albums.value = []
    albumsLoaded.value = false
    importStatus.value = null
    selectedFiles.value = []
    fetchCommunity()
  }
)

onMounted(() => {
  fetchCommunity()
})

onUnmounted(() => {
  stopImportPolling()
  clearTimeout(searchTimer)
})
</script>

<style scoped>
/* ─── Container architecture matching UserProfileView ─── */
.user-profile-view {
  padding: 24px 0 48px var(--content-padding, 24px);
  width: 100%;
  max-width: 100%;
  min-height: calc(100vh - 120px);
  box-sizing: border-box;
  container-type: inline-size;
  container-name: userprofile;
}

@media (min-width: 1024px) {
  .user-profile-view {
    padding: 24px 0 48px var(--content-padding, 32px);
  }
}

.profile-hero-wrapper,
.profile-imports-wrapper,
.tab-pane-bounded {
  max-width: var(--content-max-width, 1400px);
  margin-right: var(--content-padding, 24px);
  box-sizing: border-box;
}

@media (min-width: 1024px) {
  .profile-hero-wrapper,
  .profile-imports-wrapper,
  .tab-pane-bounded {
    margin-right: var(--content-padding, 32px);
  }
}

.loading-container {
  display: flex;
  justify-content: center;
  padding: 64px 0;
}

/* ─── Overview Section Layout (mirrors ProfileTabsOverview) ─── */
.profile-section {
  margin-bottom: 28px;
}

.profile-section .section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
  padding-right: var(--content-padding, 24px);
  max-width: var(--content-max-width, 1400px);
}

.profile-tracks-list,
.profile-view-more-btn,
.pinned-spotlight {
  max-width: var(--content-max-width, 1400px);
  margin-right: var(--content-padding, 24px);
}

.comm-posts-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: var(--content-max-width, 1400px);
}

.tab-pane-overview .comm-posts-list {
  margin-right: var(--content-padding, 24px);
}

@media (min-width: 1024px) {
  .profile-section .section-header {
    padding-right: var(--content-padding, 32px);
  }
  .profile-tracks-list,
  .profile-view-more-btn,
  .pinned-spotlight,
  .tab-pane-overview .comm-posts-list {
    margin-right: var(--content-padding, 32px);
  }
}

.section-title {
  font-size: 20px;
  font-weight: 700;
  color: var(--c-text-1, #fff);
  margin: 0;
}

.section-title.clickable {
  cursor: pointer;
  transition: color 0.15s;
}

.section-title.clickable:hover {
  color: var(--c-accent, #1db954);
}

.section-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.section-link {
  background: none;
  border: none;
  color: var(--c-text-2, #b3b3b3);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 6px;
}

.section-link:hover {
  color: var(--c-text-1, #fff);
}

.profile-tracks-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.profile-view-more-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: calc(100% - var(--content-padding, 24px));
  margin-top: 10px;
  padding: 10px 16px;
  border-radius: var(--r-md, 12px);
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu);
  color: var(--c-text-2);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}

@media (min-width: 1024px) {
  .profile-view-more-btn {
    width: calc(100% - var(--content-padding, 32px));
  }
}

.profile-view-more-btn:hover {
  color: var(--c-text-1);
  background: var(--c-bg-3);
}

/* Pinned Spotlight */
.pinned-spotlight {
  padding: 14px 16px;
  border-radius: var(--r-lg, 16px);
  background: linear-gradient(135deg, rgba(29, 185, 84, 0.08), rgba(26, 26, 26, 0.95));
  border: 1px solid rgba(29, 185, 84, 0.28);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.pinned-spotlight-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.pinned-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  font-weight: 700;
  color: var(--c-accent-light);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.pinned-spotlight-text {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.45;
  color: var(--c-text-1);
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.spotlight-play-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
  border-radius: var(--r-full);
  border: none;
  background: var(--c-accent);
  color: var(--c-accent-text);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

/* ─── Backfill Banner ─── */
.comm-backfill-banner {
  margin-bottom: 18px;
  padding: 12px 16px;
  border-radius: var(--r-lg, 16px);
  background: var(--c-bg-1);
  border: var(--border-neu-inset);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.backfill-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  font-size: 13px;
}

.backfill-title {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--c-accent-light);
  font-weight: 600;
}

.backfill-counter {
  font-size: 12px;
  color: var(--c-text-2);
}

.backfill-progress-track {
  height: 6px;
  border-radius: var(--r-full);
  background: var(--c-bg-3);
  overflow: hidden;
}

.backfill-progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--c-accent), var(--c-accent-light));
  transition: width 0.3s ease;
}

/* ─── Posts Filter Bar & Releases Grid ─── */
.wall-filters-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 14px;
}

.wall-filter-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 14px;
  border-radius: var(--r-full);
  border: var(--border-neu);
  background: var(--c-bg-2);
  color: var(--c-text-2);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 3px 3px 6px var(--sh-dark), -2px -2px 5px var(--sh-light);
  transition: all 0.15s ease;
}

.wall-filter-chip.active {
  color: var(--c-accent-light);
  box-shadow: inset 2px 2px 5px var(--sh-inset-dark), 0 0 10px rgba(29, 185, 84, 0.22);
  border-color: rgba(29, 185, 84, 0.35);
}

.tracks-toolbar {
  margin-bottom: 14px;
}

.neu-search-box {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 14px;
  border-radius: var(--r-full);
  background: var(--c-bg-1);
  border: var(--border-neu-inset);
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark), inset -2px -2px 4px var(--sh-inset-light);
}

.neu-search-box input {
  flex: 1;
  background: transparent;
  border: none;
  outline: none;
  color: var(--c-text-1);
  font-size: 13px;
}

.search-icon { color: var(--c-text-3); }
.clear-btn {
  background: none;
  border: none;
  color: var(--c-text-3);
  cursor: pointer;
  display: flex;
}

.comm-sub-block {
  margin-bottom: 24px;
}

.sub-block-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--c-text-1);
  margin: 0 0 12px;
}

.releases-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(165px, 1fr));
  gap: 14px;
}

.release-grid-card {
  width: 100%;
  min-width: 0;
}

.load-more-row {
  display: flex;
  justify-content: center;
  padding: 14px 0;
}

/* ─── Manage Section ─── */
.comm-manage-section {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.neu-card {
  background: var(--c-bg-2);
  border-radius: var(--r-lg);
  border: var(--border-neu);
  box-shadow: 6px 6px 14px var(--sh-dark), -4px -4px 10px var(--sh-light);
}

.neu-card-inset {
  background: var(--c-bg-1);
  border-radius: var(--r-md);
  border: var(--border-neu-inset);
  box-shadow: inset 3px 3px 7px var(--sh-inset-dark), inset -2px -2px 5px var(--sh-inset-light);
}

.manage-card {
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.manage-card-head {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}

.manage-card-head h3 {
  margin: 0 0 4px;
  font-size: 16px;
  color: var(--c-text-1);
}

.manage-card-head p {
  margin: 0;
  font-size: 13px;
  color: var(--c-text-2);
  line-height: 1.45;
}

.accent-icon {
  color: var(--c-accent);
  flex-shrink: 0;
  margin-top: 2px;
}

.import-note-box {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  font-size: 12px;
  color: var(--c-text-2);
  line-height: 1.45;
}

.import-upload-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.file-picker-btn {
  position: relative;
  overflow: hidden;
}

.hidden-file-input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}

.manage-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--c-text-2);
}

.neu-input {
  width: 100%;
  box-sizing: border-box;
  padding: 10px 12px;
  border-radius: var(--r-md);
  border: var(--border-neu-inset);
  background: var(--c-bg-1);
  color: var(--c-text-1);
  font-size: 13px;
  outline: none;
  box-shadow: inset 2px 2px 5px var(--sh-inset-dark);
}

.slug-input-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
}

.slug-prefix {
  font-size: 13px;
  color: var(--c-text-3);
  font-weight: 700;
}

.form-row-2 {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  align-items: center;
}

.form-row-2 .form-field {
  flex: 1;
  min-width: 180px;
}

.form-checkbox {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--c-text-1);
  cursor: pointer;
}

.manage-form-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 4px;
}

.neu-btn-primary {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 10px 18px;
  border-radius: var(--r-full);
  border: none;
  background: linear-gradient(135deg, var(--c-accent), var(--c-accent-dark));
  color: var(--c-accent-text);
  font-weight: 700;
  font-size: 13px;
  cursor: pointer;
  box-shadow: 0 4px 14px var(--c-accent-glow);
}

.neu-btn-primary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.neu-btn-rubber {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 10px 16px;
  border-radius: var(--r-full);
  border: var(--border-neu);
  background: var(--c-bg-2);
  color: var(--c-text-1);
  font-weight: 600;
  font-size: 13px;
  cursor: pointer;
  box-shadow: 4px 4px 8px var(--sh-dark), -2px -2px 6px var(--sh-light);
}

/* ─── Empty & Skeletons ─── */
.empty-state {
  padding: 48px 20px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}

.empty-state h2,
.empty-state h3 {
  margin: 0;
  color: var(--c-text-1);
}

.empty-state p {
  margin: 0;
  font-size: 13px;
  color: var(--c-text-2);
  max-width: 440px;
}

.empty-icon {
  color: var(--c-text-3);
}

.comm-posts-skeletons {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.comm-post-skeleton {
  padding: 18px;
  border-radius: var(--r-lg);
  background: var(--c-bg-2);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.sk-line {
  height: 12px;
  border-radius: 6px;
  background: var(--c-bg-3);
}

.sk-line.w-40 { width: 40%; }
.sk-line.w-85 { width: 85%; }
.sk-line.w-65 { width: 65%; }

/* ─── Lightbox ─── */
.comm-lightbox {
  position: fixed;
  inset: 0;
  z-index: var(--z-modal, 1200);
  background: rgba(0, 0, 0, 0.88);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.comm-lightbox img {
  max-width: 100%;
  max-height: 90vh;
  border-radius: var(--r-md);
  object-fit: contain;
}

.lightbox-close {
  position: absolute;
  top: 16px;
  right: 16px;
  z-index: 5;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  border: var(--border-neu);
  background: var(--c-bg-2);
  color: var(--c-text-1);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
