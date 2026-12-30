<template>
  <div class="community-view">
    <!-- Loading -->
    <div v-if="loading" class="comm-loading">
      <div class="spinner"></div>
    </div>

    <!-- Error / Not found -->
    <div v-else-if="error || !community" class="comm-empty-card neu-card">
      <Radio :size="48" class="empty-icon" />
      <h2>Сообщество не найдено</h2>
      <p>{{ error || 'Возможно, оно было удалено или скрыто администратором.' }}</p>
      <button class="neu-btn-primary" @click="router.push('/friends?tab=communities')">
        К списку пабликов
      </button>
    </div>

    <template v-else>
      <!-- ═══ Hero Card ═══ -->
      <section class="comm-hero neu-card">
        <div class="comm-hero-glow"></div>

        <div class="comm-hero-top">
          <div class="comm-avatar-box">
            <img
              v-if="community.avatar_url"
              :src="getCoverUrl(community.avatar_url, CoverSize.LARGE)"
              :alt="community.title"
              class="comm-avatar-img"
            />
            <div v-else class="comm-avatar-fallback">
              {{ community.title?.charAt(0)?.toUpperCase() || '♪' }}
            </div>
          </div>

          <div class="comm-hero-info">
            <div class="comm-badges-row">
              <span class="comm-kind-badge" :class="community.kind">
                <Mic2 v-if="community.kind === 'artist'" :size="12" />
                <Radio v-else :size="12" />
                <span>{{ community.kind === 'artist' ? 'Артист' : 'Паблик' }}</span>
              </span>
              <span v-if="!community.is_public" class="comm-private-badge">
                <Lock :size="11" />
                <span>Скрыт</span>
              </span>
              <span v-if="community.username" class="comm-username">@{{ community.username }}</span>
            </div>

            <h1 class="comm-title">{{ community.title }}</h1>

            <p v-if="community.description" class="comm-description">
              {{ community.description }}
            </p>

            <div class="comm-stats-row">
              <div class="comm-stat-pill">
                <FileText :size="13" />
                <span>{{ community.posts_count }} постов</span>
              </div>
              <div class="comm-stat-pill">
                <Music :size="13" />
                <span>{{ community.tracks_count }} треков</span>
              </div>
              <div class="comm-stat-pill">
                <Users :size="13" />
                <span>{{ community.followers_count }} подписчиков</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Actions -->
        <div class="comm-hero-actions">
          <button
            class="neu-btn-primary comm-action-main"
            :class="{ 'is-following': community.is_following }"
            :disabled="followLoading"
            @click="toggleFollow"
          >
            <Check v-if="community.is_following" :size="16" />
            <UserPlus v-else :size="16" />
            <span>{{ community.is_following ? 'Вы подписаны' : 'Подписаться' }}</span>
          </button>

          <button
            v-if="community.tracks_count > 0"
            class="neu-btn-rubber"
            @click="playAllTracks(false)"
            title="Слушать все треки паблика"
          >
            <Play :size="16" fill="currentColor" />
            <span>Слушать всё</span>
          </button>

          <button
            v-if="community.tracks_count > 1"
            class="neu-btn-icon"
            @click="playAllTracks(true)"
            title="Перемешать все треки"
            aria-label="Перемешать все треки"
          >
            <Shuffle :size="16" />
          </button>

          <a
            v-if="community.tg_url"
            :href="community.tg_url"
            target="_blank"
            rel="noopener noreferrer"
            class="neu-btn-icon"
            title="Открыть канал в Telegram"
          >
            <ExternalLink :size="16" />
          </a>

          <button
            class="neu-btn-icon"
            :class="{ active: uiStore.isCommunityPinned(community.id) }"
            @click="togglePinSidebar"
            :title="uiStore.isCommunityPinned(community.id) ? 'Открепить из сайдбара' : 'Закрепить в сайдбаре'"
            aria-label="Закрепить в сайдбаре"
          >
            <Pin :size="16" />
          </button>

          <button
            v-if="community.is_owner"
            class="neu-btn-icon"
            :class="{ active: activeTab === 'manage' }"
            @click="activeTab = activeTab === 'manage' ? 'wall' : 'manage'"
            title="Управление пабликом и импорт истории"
          >
            <Settings :size="16" />
          </button>
        </div>
      </section>

      <!-- ═══ Live Import Backfill Progress Banner ═══ -->
      <section v-if="importStatus && importStatus.status === 'running'" class="comm-backfill-banner neu-card-inset">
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

      <!-- ═══ Navigation Tabs ═══ -->
      <div class="neu-tab-bar comm-tabs">
        <button class="neu-tab" :class="{ active: activeTab === 'wall' }" @click="activeTab = 'wall'">
          <Flame :size="15" />
          <span class="neu-tab-content" data-text="Стена">Стена</span>
        </button>
        <button class="neu-tab" :class="{ active: activeTab === 'tracks' }" @click="switchToTracks">
          <Music :size="15" />
          <span class="neu-tab-content" data-text="Музыка">Музыка</span>
          <span v-if="community.tracks_count" class="tab-badge">{{ community.tracks_count }}</span>
        </button>
        <button class="neu-tab" :class="{ active: activeTab === 'albums' }" @click="switchToAlbums">
          <Disc :size="15" />
          <span class="neu-tab-content" data-text="Релизы">Релизы</span>
        </button>
        <button
          v-if="community.is_owner"
          class="neu-tab"
          :class="{ active: activeTab === 'manage' }"
          @click="activeTab = 'manage'"
        >
          <UploadCloud :size="15" />
          <span class="neu-tab-content" data-text="Управление">Управление</span>
        </button>
      </div>

      <!-- ═══════════════════════════════════════════
           TAB 1: WALL (Стена постов)
           ═══════════════════════════════════════════ -->
      <section v-show="activeTab === 'wall'" class="comm-wall-section">
        <!-- Filter toolbar -->
        <div class="wall-filters-bar">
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

        <!-- Posts loading -->
        <div v-if="loadingPosts && posts.length === 0" class="comm-posts-skeletons">
          <div v-for="i in 3" :key="i" class="neu-card comm-post-skeleton">
            <div class="sk-line w-40"></div>
            <div class="sk-line w-85"></div>
            <div class="sk-line w-65"></div>
          </div>
        </div>

        <!-- Empty wall -->
        <div v-else-if="posts.length === 0" class="comm-empty-card neu-card">
          <FileText :size="42" class="empty-icon" />
          <h3>На стене пока пусто</h3>
          <p v-if="community.is_owner">
            Новые посты из канала появятся здесь автоматически. Чтобы загрузить прошлую историю, откройте вкладку «Управление» и загрузите <code>messages.html</code>.
          </p>
          <p v-else>
            В этом паблике пока нет записей{{ activeHashtag ? ` с тегом #${activeHashtag}` : '' }}.
          </p>
          <button
            v-if="community.is_owner"
            class="neu-btn-primary"
            @click="activeTab = 'manage'"
          >
            <UploadCloud :size="16" />
            <span>Импортировать историю</span>
          </button>
        </div>

        <!-- Wall posts list -->
        <div v-else class="comm-posts-list">
          <article
            v-for="post in posts"
            :key="post.id"
            class="comm-post-card neu-card"
            :class="{ 'is-pinned': post.is_pinned }"
          >
            <!-- Post Header -->
            <header class="post-header">
              <div class="post-author">
                <div class="post-mini-avatar">
                  <img
                    v-if="community.avatar_url"
                    :src="getCoverUrl(community.avatar_url, CoverSize.SMALL)"
                    alt=""
                  />
                  <span v-else>{{ community.title?.charAt(0)?.toUpperCase() || '♪' }}</span>
                </div>
                <div class="post-author-meta">
                  <div class="post-author-name">
                    <span>{{ community.title }}</span>
                    <span v-if="post.is_pinned" class="post-pin-badge">
                      <Pin :size="11" />
                      <span>Закреплено</span>
                    </span>
                  </div>
                  <time class="post-date">{{ formatPostDate(post.published_at) }}</time>
                </div>
              </div>

              <div class="post-header-actions">
                <a
                  v-if="post.tg_post_url"
                  :href="post.tg_post_url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="post-icon-btn"
                  title="Открыть пост в Telegram"
                >
                  <ExternalLink :size="14" />
                </a>
                <button
                  v-if="community.is_owner"
                  class="post-icon-btn danger"
                  @click="handleDeletePost(post)"
                  title="Удалить пост со стены AuxBass"
                >
                  <Trash2 :size="14" />
                </button>
              </div>
            </header>

            <!-- Post Text -->
            <div v-if="post.text" class="post-text">{{ post.text }}</div>

            <!-- Hashtags -->
            <div v-if="post.hashtags?.length" class="post-hashtags">
              <button
                v-for="tag in post.hashtags"
                :key="tag"
                class="post-tag-pill"
                :class="{ active: activeHashtag === tag }"
                @click="filterByHashtag(tag)"
              >
                #{{ tag }}
              </button>
            </div>

            <!-- Photos Grid -->
            <div
              v-if="post.photo_urls?.length"
              class="post-photos-grid"
              :class="`cols-${Math.min(post.photo_urls.length, 3)}`"
            >
              <button
                v-for="(pUrl, pIdx) in post.photo_urls"
                :key="pIdx"
                type="button"
                class="post-photo-item"
                @click="lightboxUrl = getCoverUrl(pUrl, CoverSize.XL)"
              >
                <img :src="getCoverUrl(pUrl, CoverSize.LARGE)" alt="" loading="lazy" />
              </button>
            </div>

            <!-- External Music Links -->
            <div v-if="musicLinks(post.links).length" class="post-links-list">
              <a
                v-for="lnk in musicLinks(post.links)"
                :key="lnk.url"
                :href="lnk.url"
                target="_blank"
                rel="noopener noreferrer"
                class="post-link-card"
              >
                <span class="link-platform-dot" :class="lnk.platform"></span>
                <span class="link-platform-label">{{ formatPlatform(lnk.platform) }}</span>
                <span class="link-text">{{ lnk.text || lnk.url }}</span>
                <ExternalLink :size="13" class="link-ext-icon" />
              </a>
            </div>

            <!-- Embedded Audio Tracks -->
            <div v-if="post.tracks?.length" class="post-tracks-box">
              <div v-if="post.tracks.length > 1" class="post-tracks-header">
                <span>Аудиозаписи ({{ post.tracks.length }})</span>
                <button class="post-play-all-btn" @click="playPostTracks(post)">
                  <Play :size="12" fill="currentColor" />
                  <span>Слушать пост</span>
                </button>
              </div>

              <div class="post-tracks-list">
                <div
                  v-for="track in post.tracks"
                  :key="track.id"
                  class="post-track-row"
                  :class="{ playing: isTrackPlaying(track.id) }"
                  @click="playCommunityTrack(track, post.tracks)"
                  @contextmenu.prevent="openMenu('track', track, 'community', $event)"
                >
                  <div class="pt-cover">
                    <img
                      v-if="track.cover_url"
                      :src="getCoverUrl(track.cover_url, CoverSize.SMALL)"
                      alt=""
                      loading="lazy"
                    />
                    <Music v-else :size="16" class="pt-cover-icon" />
                    <div class="pt-play-overlay">
                      <Pause v-if="isTrackPlaying(track.id) && playerStore.isPlaying" :size="14" fill="currentColor" />
                      <Play v-else :size="14" fill="currentColor" />
                    </div>
                  </div>

                  <div class="pt-info">
                    <div class="pt-title">{{ track.title || 'Без названия' }}</div>
                    <div class="pt-artist">{{ track.artist || 'Неизвестен' }}</div>
                  </div>

                  <div class="pt-meta">
                    <span v-if="track.duration" class="pt-duration">{{ formatDuration(track.duration) }}</span>
                    <button
                      class="pt-add-btn"
                      :class="{ added: isTrackInLibrary(track) }"
                      @click.stop="toggleAddToLibrary(track)"
                      :title="isTrackInLibrary(track) ? 'В вашей медиатеке' : 'Добавить в мою медиатеку'"
                    >
                      <Check v-if="isTrackInLibrary(track)" :size="14" />
                      <Plus v-else :size="14" />
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <!-- Pending media placeholders (during backfill) -->
            <div v-else-if="post.has_pending_audio || post.has_pending_photo" class="post-pending-hint">
              <Loader2 v-if="importStatus?.status === 'running'" :size="14" class="spin" />
              <Clock v-else :size="14" />
              <span>
                {{ post.has_pending_audio ? 'Аудио из этого поста ожидает синхронизации из канала' : 'Медиа из канала синхронизируется' }}
              </span>
            </div>

            <!-- Post Footer -->
            <footer class="post-footer">
              <button
                class="post-like-btn"
                :class="{ liked: post.is_liked }"
                @click="togglePostLike(post)"
              >
                <Heart :size="15" :fill="post.is_liked ? 'currentColor' : 'none'" />
                <span>{{ post.likes_count || 0 }}</span>
              </button>
            </footer>
          </article>

          <div v-if="hasMorePosts" class="load-more-row">
            <button class="neu-btn-rubber" :disabled="loadingMorePosts" @click="loadMorePosts">
              <Loader2 v-if="loadingMorePosts" :size="15" class="spin" />
              <span>{{ loadingMorePosts ? 'Загрузка…' : 'Показать ещё посты' }}</span>
            </button>
          </div>
        </div>
      </section>

      <!-- ═══════════════════════════════════════════
           TAB 2: MUSIC (Все треки паблика)
           ═══════════════════════════════════════════ -->
      <section v-show="activeTab === 'tracks'" class="comm-tracks-section">
        <div class="tracks-toolbar">
          <div class="neu-search-box">
            <Search :size="15" class="search-icon" />
            <input
              v-model="trackSearch"
              type="text"
              placeholder="Поиск трека в паблике..."
              @input="debouncedFetchTracks"
            />
            <button v-if="trackSearch" class="clear-btn" @click="trackSearch = ''; fetchTracks(1)">
              <X :size="14" />
            </button>
          </div>
        </div>

        <div v-if="loadingTracks && tracks.length === 0" class="comm-loading">
          <div class="spinner"></div>
        </div>

        <div v-else-if="tracks.length === 0" class="comm-empty-card neu-card">
          <Music :size="40" class="empty-icon" />
          <h3>Треки не найдены</h3>
          <p>Когда в канале появятся аудиозаписи (или завершится импорт истории), они соберутся здесь.</p>
        </div>

        <div v-else class="comm-tracks-list">
          <TrackItem
            v-for="track in tracks"
            :key="track.id"
            :track="track"
            :isPlaying="playerStore.currentTrack?.id === track.id && playerStore.isPlaying"
            :isLiked="!!track.is_liked"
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
      </section>

      <!-- ═══════════════════════════════════════════
           TAB 3: RELEASES & ALBUMS
           ═══════════════════════════════════════════ -->
      <section v-show="activeTab === 'albums'" class="comm-albums-section">
        <div v-if="loadingAlbums" class="comm-loading">
          <div class="spinner"></div>
        </div>

        <div v-else-if="releases.length === 0 && albums.length === 0" class="comm-empty-card neu-card">
          <Disc :size="40" class="empty-icon" />
          <h3>Релизов и альбомов пока нет</h3>
          <p>Посты с несколькими треками и распознанные альбомы появятся здесь автоматически.</p>
        </div>

        <template v-else>
          <div v-if="releases.length" class="comm-sub-block">
            <h3 class="sub-block-title">Подборки и релизы со стены</h3>
            <div class="releases-grid">
              <div
                v-for="rel in releases"
                :key="rel.post_id"
                class="release-card neu-card"
                @click="playRelease(rel)"
              >
                <div class="release-cover">
                  <img v-if="rel.cover_url" :src="getCoverUrl(rel.cover_url, CoverSize.MEDIUM)" alt="" />
                  <Disc v-else :size="36" class="release-cover-fallback" />
                  <button class="play-overlay" title="Слушать релиз">
                    <Play :size="18" fill="currentColor" />
                  </button>
                </div>
                <div class="release-title">{{ rel.title }}</div>
                <div class="release-meta">{{ formatTrackCount(rel.track_count) }}</div>
              </div>
            </div>
          </div>

          <div v-if="albums.length" class="comm-sub-block">
            <h3 class="sub-block-title">Распознанные альбомы</h3>
            <div class="releases-grid">
              <div
                v-for="alb in albums"
                :key="alb.id"
                class="release-card neu-card"
                @click="router.push(`/album/${alb.id}`)"
              >
                <div class="release-cover">
                  <img v-if="alb.cover_url" :src="getCoverUrl(alb.cover_url, CoverSize.MEDIUM)" alt="" />
                  <Disc v-else :size="36" class="release-cover-fallback" />
                </div>
                <div class="release-title">{{ alb.name }}</div>
                <div class="release-meta">{{ alb.artist }} • {{ alb.track_count }} треков</div>
              </div>
            </div>
          </div>
        </template>
      </section>

      <!-- ═══════════════════════════════════════════
           TAB 4: MANAGE & EXPORT IMPORT (Owner only)
           ═══════════════════════════════════════════ -->
      <section v-if="community.is_owner" v-show="activeTab === 'manage'" class="comm-manage-section">
        <!-- Import HTML / JSON export -->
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
              :disabled="!selectedFiles.length || importingExport"
              @click="uploadExportFiles"
            >
              <Loader2 v-if="importingExport" :size="15" class="spin" />
              <span>{{ importingExport ? 'Загрузка…' : 'Запустить импорт' }}</span>
            </button>
          </div>
        </div>

        <!-- Edit Community Info -->
        <div class="manage-card neu-card">
          <div class="manage-card-head">
            <Settings :size="20" class="accent-icon" />
            <div>
              <h3>Настройки страницы паблика</h3>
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
                  <option value="public">Тематический паблик</option>
                  <option value="artist">Страница артиста</option>
                </select>
              </label>

              <label class="form-checkbox">
                <input v-model="editForm.is_public" type="checkbox" />
                <span>Показывать в общем каталоге пабликов</span>
              </label>
            </div>

            <div class="manage-form-actions">
              <button class="neu-btn-primary" :disabled="savingEdit" @click="saveCommunitySettings">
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
      </section>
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
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Check,
  Clock,
  Disc,
  ExternalLink,
  FileText,
  FileUp,
  Flame,
  Headphones,
  Heart,
  Loader2,
  Lock,
  Mic2,
  Music,
  Pause,
  Pin,
  Play,
  Plus,
  Radio,
  RefreshCw,
  Search,
  Settings,
  Shuffle,
  Sparkles,
  Trash2,
  UploadCloud,
  UserPlus,
  Users,
  X,
} from 'lucide-vue-next'
import { communitiesApi, tracksApi } from '@/api'
import { usePlayerStore } from '@/stores/player'
import { useLibraryStore } from '@/stores/library'
import { useUIStore } from '@/stores/ui'
import { useContextMenu } from '@/composables/useContextMenu'
import { useTrackActions } from '@/composables/useTrackActions'
import { CoverSize, formatDuration, formatTrackCount, getCoverUrl } from '@/utils'
import TrackItem from '@/components/TrackItem.vue'

const route = useRoute()
const router = useRouter()
const playerStore = usePlayerStore()
const libraryStore = useLibraryStore()
const uiStore = useUIStore()
const { openMenu } = useContextMenu()
const { handleLikeTrack, handleDirectDownload, handleHdNotice } = useTrackActions()

const loading = ref(true)
const error = ref(null)
const community = ref(null)
const activeTab = ref('wall')
const followLoading = ref(false)

// Wall state
const posts = ref([])
const loadingPosts = ref(false)
const loadingMorePosts = ref(false)
const postsPage = ref(1)
const hasMorePosts = ref(false)
const onlyMusicPosts = ref(false)
const activeHashtag = ref(null)
const lightboxUrl = ref(null)

// Tracks state
const tracks = ref([])
const loadingTracks = ref(false)
const tracksPage = ref(1)
const hasMoreTracks = ref(false)
const trackSearch = ref('')
let searchTimer = null

// Albums state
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

const backfillPercent = computed(() => {
  if (!importStatus.value || !importStatus.value.media_total) return 0
  return Math.min(100, Math.round((importStatus.value.media_done / importStatus.value.media_total) * 100))
})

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
    if (importStatus.value?.status === 'running') {
      startImportPolling()
    }
    await fetchPosts(1, false)
  } catch (e) {
    error.value = e.response?.data?.detail || 'Не удалось загрузить паблик'
  } finally {
    loading.value = false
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

const toggleOnlyMusic = () => {
  onlyMusicPosts.value = !onlyMusicPosts.value
  fetchPosts(1, false)
}

const filterByHashtag = (tag) => {
  activeHashtag.value = activeHashtag.value === tag ? null : tag
  fetchPosts(1, false)
}

const clearHashtagFilter = () => {
  activeHashtag.value = null
  fetchPosts(1, false)
}

const switchToTracks = () => {
  activeTab.value = 'tracks'
  if (tracks.value.length === 0) fetchTracks(1, false)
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

const switchToAlbums = async () => {
  activeTab.value = 'albums'
  if (albumsLoaded.value || !community.value) return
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
      if (tracks.value.length === 0) await fetchTracks(1, false)
      if (tracks.value.length > 0) {
        await playCommunityTrack(tracks.value[0], tracks.value)
      } else {
        uiStore.toast.info('Нет треков', 'В паблике пока нет доступных для воспроизведения треков')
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
      await playerStore.playTrack(list[0], list)
    }
  } catch (e) {
    uiStore.toast.error('Ошибка воспроизведения', e.message)
  }
}

const isTrackPlaying = (trackId) => playerStore.currentTrack?.id === trackId

const isTrackInLibrary = (track) => {
  if (track.in_library) return true
  return libraryStore.tracks?.some((t) => t.id === track.id)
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
  } catch (e) {
    uiStore.toast.error('Ошибка', 'Не удалось поставить лайк')
  }
}

const handleDeletePost = async (post) => {
  try {
    await communitiesApi.deletePost(post.id)
    posts.value = posts.value.filter((p) => p.id !== post.id)
    if (community.value) community.value.posts_count = Math.max(0, community.value.posts_count - 1)
    uiStore.toast.success('Пост удалён со стены')
  } catch (e) {
    uiStore.toast.error('Ошибка', e.response?.data?.detail || 'Не удалось удалить пост')
  }
}

const musicLinks = (links) => {
  if (!Array.isArray(links)) return []
  return links.filter((l) => l && l.platform && l.platform !== 'telegram')
}

const formatPlatform = (platform) => {
  const map = {
    soundcloud: 'SoundCloud',
    spotify: 'Spotify',
    youtube: 'YouTube',
    yandex: 'Яндекс Музыка',
    bandcamp: 'Bandcamp',
    other: 'Ссылка',
  }
  return map[platform] || 'Ссылка'
}

const formatPostDate = (iso) => {
  if (!iso) return ''
  try {
    const d = new Date(iso.endsWith('Z') ? iso : `${iso}Z`)
    return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
  } catch {
    return ''
  }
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
      'Стена загружена',
      `Постов: ${res.data.posts_created + res.data.posts_updated}. Медиа в очереди: ${res.data.media_queued}`
    )
    activeTab.value = 'wall'
    await fetchPosts(1, false)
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
    uiStore.toast.success('Данные обновлены из Telegram')
  } catch (e) {
    uiStore.toast.error('Ошибка', e.response?.data?.detail || 'Не удалось обновить данные')
  } finally {
    refreshingTg.value = false
  }
}

watch(() => route.params.slug, (newSlug, oldSlug) => {
  if (!newSlug || newSlug === oldSlug) return
  // Skip redundant reload if slug was just renamed in saveCommunitySettings
  if (community.value?.slug === newSlug) return
  stopImportPolling()
  activeTab.value = 'wall'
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
})

onMounted(() => {
  fetchCommunity()
})

onUnmounted(() => {
  stopImportPolling()
  clearTimeout(searchTimer)
})
</script>

<style scoped>
.community-view {
  max-width: 960px;
  margin: 0 auto;
  padding: 16px 16px calc(var(--player-height, 64px) + 32px);
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.comm-loading {
  display: flex;
  justify-content: center;
  padding: 64px 0;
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

/* ─── Hero Card ─── */
.comm-hero {
  position: relative;
  overflow: hidden;
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.comm-hero-glow {
  position: absolute;
  top: -60px;
  left: -40px;
  width: 240px;
  height: 240px;
  background: radial-gradient(circle, rgba(29, 185, 84, 0.16) 0%, transparent 70%);
  pointer-events: none;
}

.comm-hero-top {
  display: flex;
  gap: 18px;
  align-items: flex-start;
  position: relative;
  z-index: 1;
}

.comm-avatar-box {
  width: 92px;
  height: 92px;
  border-radius: var(--r-lg);
  overflow: hidden;
  flex-shrink: 0;
  background: var(--c-bg-3);
  box-shadow: 4px 4px 10px var(--sh-dark), -2px -2px 6px var(--sh-light);
  display: flex;
  align-items: center;
  justify-content: center;
}

.comm-avatar-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.comm-avatar-fallback {
  font-size: 36px;
  font-weight: 800;
  color: var(--c-accent);
}

.comm-hero-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.comm-badges-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.comm-kind-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 10px;
  border-radius: var(--r-full);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
  background: rgba(29, 185, 84, 0.14);
  color: var(--c-accent-light);
  border: 1px solid rgba(29, 185, 84, 0.25);
}

.comm-kind-badge.artist {
  background: rgba(0, 188, 212, 0.14);
  color: var(--c-secondary);
  border-color: rgba(0, 188, 212, 0.28);
}

.comm-private-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 8px;
  border-radius: var(--r-full);
  font-size: 11px;
  background: var(--c-bg-3);
  color: var(--c-text-2);
}

.comm-username {
  font-size: 12px;
  color: var(--c-text-3);
}

.comm-title {
  margin: 0;
  font-size: 22px;
  font-weight: 800;
  color: var(--c-text-1);
  line-height: 1.2;
}

.comm-description {
  margin: 0;
  font-size: 13px;
  color: var(--c-text-2);
  line-height: 1.45;
  white-space: pre-line;
}

.comm-stats-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 2px;
}

.comm-stat-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border-radius: var(--r-full);
  background: var(--c-bg-3);
  color: var(--c-text-2);
  font-size: 12px;
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark), inset -1px -1px 3px var(--sh-inset-light);
}

.comm-hero-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  position: relative;
  z-index: 1;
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
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}

.neu-btn-primary:active {
  transform: scale(0.96);
}

.neu-btn-primary.is-following {
  background: var(--c-bg-3);
  color: var(--c-accent-light);
  border: 1px solid rgba(29, 185, 84, 0.35);
  box-shadow: inset 2px 2px 5px var(--sh-inset-dark), 0 0 10px rgba(29, 185, 84, 0.2);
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
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}

.neu-btn-rubber:active {
  transform: scale(0.96);
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark), inset -2px -2px 4px var(--sh-inset-light);
}

.neu-btn-icon {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  border: var(--border-neu);
  background: var(--c-bg-2);
  color: var(--c-text-2);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  text-decoration: none;
  box-shadow: 4px 4px 8px var(--sh-dark), -2px -2px 6px var(--sh-light);
  transition: all 0.15s ease;
}

.neu-btn-icon:hover {
  color: var(--c-text-1);
}

.neu-btn-icon.active,
.neu-btn-icon:active {
  color: var(--c-accent);
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark), 0 0 10px var(--c-accent-glow);
}

/* ─── Backfill Banner ─── */
.comm-backfill-banner {
  padding: 12px 16px;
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
  background: linear-gradient(90deg, var(--c-accent), var(--c-secondary));
  transition: width 0.3s ease;
}

/* ─── Tabs & Wall Filters ─── */
.comm-tabs {
  margin-bottom: 2px;
}

.tab-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: var(--r-full);
  background: rgba(255, 255, 255, 0.08);
  color: var(--c-text-2);
  font-size: 11px;
  font-weight: 700;
}

.neu-tab.active .tab-badge {
  background: rgba(0, 0, 0, 0.25);
  color: var(--c-accent-text);
}

.wall-filters-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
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

/* ─── Wall Posts ─── */
.comm-posts-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.comm-post-card {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.comm-post-card.is-pinned {
  border-color: rgba(29, 185, 84, 0.3);
}

.post-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.post-author {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.post-mini-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  overflow: hidden;
  background: var(--c-bg-3);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-accent);
  font-weight: 700;
  flex-shrink: 0;
}

.post-mini-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.post-author-meta {
  min-width: 0;
}

.post-author-name {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 700;
  color: var(--c-text-1);
}

.post-pin-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 7px;
  border-radius: var(--r-full);
  font-size: 10px;
  font-weight: 700;
  background: rgba(29, 185, 84, 0.16);
  color: var(--c-accent-light);
}

.post-date {
  font-size: 11px;
  color: var(--c-text-3);
}

.post-header-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.post-icon-btn {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: var(--border-neu);
  background: var(--c-bg-3);
  color: var(--c-text-2);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  text-decoration: none;
  box-shadow: 3px 3px 6px var(--sh-dark), -2px -2px 4px var(--sh-light);
  transition: transform 0.12s ease, box-shadow 0.15s ease, color 0.15s ease;
}

.post-icon-btn:active {
  transform: scale(0.95);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark), inset -1px -1px 3px var(--sh-inset-light);
}

.post-icon-btn:hover {
  color: var(--c-text-1);
}

.post-icon-btn.danger:hover {
  color: var(--c-error);
}

.post-text {
  font-size: 14px;
  line-height: 1.5;
  color: var(--c-text-1);
  white-space: pre-wrap;
  word-break: break-word;
}

.post-hashtags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.post-tag-pill {
  padding: 4px 10px;
  border-radius: var(--r-full);
  border: var(--border-neu);
  background: var(--c-bg-3);
  color: var(--c-secondary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 2px 2px 5px var(--sh-dark), -1px -1px 3px var(--sh-light);
  transition: transform 0.12s ease, box-shadow 0.15s ease;
}

.post-tag-pill:active {
  transform: scale(0.95);
}

.post-tag-pill.active {
  background: rgba(0, 188, 212, 0.2);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark), 0 0 8px var(--c-secondary-glow);
}

.post-photos-grid {
  display: grid;
  gap: 8px;
}

.post-photos-grid.cols-1 {
  grid-template-columns: 1fr;
}

.post-photos-grid.cols-2 {
  grid-template-columns: repeat(2, 1fr);
}

.post-photos-grid.cols-3 {
  grid-template-columns: repeat(3, 1fr);
}

.post-photo-item {
  border: none;
  padding: 0;
  border-radius: var(--r-md);
  overflow: hidden;
  background: var(--c-bg-1);
  cursor: pointer;
  max-height: 360px;
}

.post-photo-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

/* External music links */
.post-links-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.post-link-card {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  border-radius: var(--r-md);
  background: var(--c-bg-1);
  border: var(--border-neu-inset);
  box-shadow: inset 2px 2px 5px var(--sh-inset-dark);
  text-decoration: none;
  color: var(--c-text-1);
  font-size: 12px;
}

.link-platform-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--c-text-3);
  flex-shrink: 0;
}

.link-platform-dot.soundcloud { background: #ff5500; }
.link-platform-dot.spotify { background: #1db954; }
.link-platform-dot.youtube { background: #ff0000; }
.link-platform-dot.yandex { background: #ffcc00; }

.link-platform-label {
  font-weight: 700;
  color: var(--c-text-2);
  flex-shrink: 0;
}

.link-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--c-text-1);
}

.link-ext-icon {
  color: var(--c-text-3);
  flex-shrink: 0;
}

/* Embedded tracks in post */
.post-tracks-box {
  background: var(--c-bg-1);
  border-radius: var(--r-md);
  padding: 10px;
  border: var(--border-neu-inset);
  box-shadow: inset 2px 2px 6px var(--sh-inset-dark);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.post-tracks-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
  color: var(--c-text-2);
  padding: 0 4px;
}

.post-play-all-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border-radius: var(--r-full);
  border: none;
  background: rgba(29, 185, 84, 0.18);
  color: var(--c-accent-light);
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}

.post-tracks-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.post-track-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 8px;
  border-radius: var(--r-sm);
  background: var(--c-bg-2);
  cursor: pointer;
  transition: transform 0.12s ease, background 0.15s ease;
}

.post-track-row:hover {
  background: var(--c-bg-3);
}

.post-track-row.playing {
  background: rgba(29, 185, 84, 0.12);
  box-shadow: inset 2px 2px 5px var(--sh-inset-dark), 0 0 10px rgba(29, 185, 84, 0.18);
}

.pt-cover {
  position: relative;
  width: 40px;
  height: 40px;
  border-radius: var(--r-sm);
  overflow: hidden;
  background: var(--c-bg-3);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.pt-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.pt-cover-icon {
  color: var(--c-text-3);
}

.pt-play-overlay {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 0.15s ease;
}

.post-track-row:hover .pt-play-overlay,
.post-track-row.playing .pt-play-overlay {
  opacity: 1;
}

.pt-info {
  flex: 1;
  min-width: 0;
}

.pt-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.post-track-row.playing .pt-title {
  color: var(--c-accent-light);
}

.pt-artist {
  font-size: 12px;
  color: var(--c-text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pt-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}

.pt-duration {
  font-size: 11px;
  color: var(--c-text-3);
}

.pt-add-btn {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: var(--border-neu);
  background: var(--c-bg-3);
  color: var(--c-text-2);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 2px 2px 5px var(--sh-dark), -1px -1px 3px var(--sh-light);
  transition: transform 0.12s ease, box-shadow 0.15s ease;
}

.pt-add-btn:active {
  transform: scale(0.95);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark);
}

.pt-add-btn.added {
  color: var(--c-accent-light);
  background: rgba(29, 185, 84, 0.16);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark), 0 0 8px rgba(29, 185, 84, 0.25);
}

.post-pending-hint {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 8px 12px;
  border-radius: var(--r-md);
  background: var(--c-bg-1);
  color: var(--c-text-2);
  font-size: 12px;
}

.post-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 4px;
}

.post-like-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: var(--r-full);
  border: var(--border-neu);
  background: var(--c-bg-3);
  color: var(--c-text-2);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 3px 3px 6px var(--sh-dark), -2px -2px 4px var(--sh-light);
}

.post-like-btn.liked {
  color: #ff5c7c;
  box-shadow: inset 2px 2px 5px var(--sh-inset-dark), 0 0 10px rgba(255, 92, 124, 0.22);
}

.load-more-row {
  display: flex;
  justify-content: center;
  padding: 12px 0;
}

/* ─── Tracks & Releases ─── */
.tracks-toolbar {
  margin-bottom: 12px;
}

.neu-search-box {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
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

.comm-tracks-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.comm-sub-block {
  margin-bottom: 20px;
}

.sub-block-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--c-text-1);
  margin: 0 0 12px;
}

.releases-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(155px, 1fr));
  gap: 12px;
}

.release-card {
  padding: 10px;
  cursor: pointer;
  transition: transform 0.15s ease;
}

.release-card:hover {
  transform: translateY(-2px);
}

.release-cover {
  position: relative;
  aspect-ratio: 1;
  border-radius: var(--r-md);
  overflow: hidden;
  background: var(--c-bg-3);
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 8px;
}

.release-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.release-cover-fallback {
  color: var(--c-text-3);
}

.release-cover .play-overlay {
  position: absolute;
  right: 8px;
  bottom: 8px;
  width: 38px;
  height: 38px;
  border-radius: 50%;
  border: none;
  background: var(--c-accent);
  color: var(--c-accent-text);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  opacity: 0;
  transform: translateY(4px);
  box-shadow: 0 4px 12px var(--c-accent-glow);
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.release-card:hover .play-overlay {
  opacity: 1;
  transform: translateY(0);
}

.release-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--c-text-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.release-meta {
  font-size: 12px;
  color: var(--c-text-2);
  margin-top: 2px;
}

/* ─── Manage / Import Tab ─── */
.comm-manage-section {
  display: flex;
  flex-direction: column;
  gap: 16px;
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

/* ─── Empty & Skeletons ─── */
.comm-empty-card {
  padding: 36px 20px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}

.comm-empty-card h2,
.comm-empty-card h3 {
  margin: 0;
  color: var(--c-text-1);
}

.comm-empty-card p {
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
  box-shadow: 4px 4px 10px var(--sh-dark);
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

@media (max-width: 600px) {
  .comm-hero-top {
    flex-direction: column;
    align-items: flex-start;
  }
  .comm-avatar-box {
    width: 74px;
    height: 74px;
  }
}
</style>
