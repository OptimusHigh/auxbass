<template>
  <article class="post-card" :class="{ 'is-pinned': post.is_pinned }">
    <!-- 1. Single-line Header -->
    <header class="post-head">
      <div class="post-author-row">
        <div class="post-avatar">
          <img v-if="community.avatar_url" :src="getCoverUrl(community.avatar_url, CoverSize.SMALL)" alt="" />
          <span v-else>{{ community.title?.charAt(0)?.toUpperCase() || '♪' }}</span>
        </div>
        <span class="post-author-title">{{ community.title }}</span>
        <span class="head-dot">•</span>
        <time class="post-time">{{ formatPostDate(post.published_at) }}</time>
        <span class="post-type-badge" :class="postType.cls">{{ postType.label }}</span>
        <span v-if="post.is_pinned" class="post-pin-pill" title="Закреплённый пост">
          <Pin :size="10" />
          <span>Закреп</span>
        </span>
      </div>

      <div v-if="community.is_owner" class="post-head-tools">
        <button
          class="head-tool-btn danger"
          @click="$emit('delete', post)"
          title="Удалить пост со стены AuxBass"
          aria-label="Удалить пост"
        >
          <Trash2 :size="14" />
        </button>
      </div>
    </header>

    <!-- 2. Post Text -->
    <p v-if="post.text" class="post-body-text">{{ post.text }}</p>

    <!-- Hashtags -->
    <div v-if="post.hashtags?.length" class="post-tags-row">
      <button
        v-for="tag in post.hashtags"
        :key="tag"
        class="tag-chip"
        :class="{ active: activeHashtag === tag }"
        @click="$emit('filterTag', tag)"
      >
        #{{ tag }}
      </button>
    </div>

    <!-- 3. Attachments Grid -->
    <div v-if="hasAttachments" class="post-attachments">
      <!-- Photos (strict max-height 320px, object-cover) -->
      <div
        v-if="post.photo_urls?.length"
        class="attachments-photos"
        :class="`cols-${Math.min(post.photo_urls.length, 3)}`"
      >
        <button
          v-for="(pUrl, pIdx) in post.photo_urls"
          :key="pIdx"
          type="button"
          class="photo-tile"
          @click="$emit('openPhoto', getCoverUrl(pUrl, CoverSize.XL))"
        >
          <img :src="getCoverUrl(pUrl, CoverSize.LARGE)" alt="" loading="lazy" />
        </button>
      </div>

      <!-- Compact External Link Chips -->
      <div v-if="externalLinks.length" class="attachments-links">
        <a
          v-for="lnk in externalLinks"
          :key="lnk.url"
          :href="lnk.url"
          target="_blank"
          rel="noopener noreferrer"
          class="ext-link-chip"
          :title="lnk.url"
        >
          <span class="platform-dot" :class="lnk.platform"></span>
          <span class="platform-name">{{ formatPlatform(lnk.platform) }}</span>
          <span class="link-caption">{{ lnk.text || lnk.url }}</span>
          <ExternalLink :size="12" class="ext-arrow" />
        </a>
      </div>

      <!-- Compact Audio Track Cards -->
      <div v-if="post.tracks?.length" class="attachments-tracks">
        <div
          v-for="track in post.tracks"
          :key="track.id"
          class="compact-track-row"
          :class="{ playing: isTrackPlaying(track.id) }"
          @click="$emit('playTrack', track, post.tracks)"
          @contextmenu.prevent="$emit('trackMenu', track, $event)"
        >
          <div class="ct-cover">
            <img v-if="track.cover_url" :src="getCoverUrl(track.cover_url, CoverSize.SMALL)" alt="" loading="lazy" />
            <Music v-else :size="16" class="ct-cover-icon" />
            <div class="ct-play-overlay">
              <Pause v-if="isTrackPlaying(track.id) && isPlaying" :size="14" fill="currentColor" />
              <Play v-else :size="14" fill="currentColor" />
            </div>
          </div>

          <div class="ct-meta">
            <div class="ct-title">{{ track.title || 'Без названия' }}</div>
            <div class="ct-artist">{{ track.artist || 'Неизвестен' }}</div>
          </div>

          <span v-if="track.duration" class="ct-duration">{{ formatDuration(track.duration) }}</span>

          <div class="ct-actions" @click.stop>
            <button
              class="ct-btn"
              @click="$emit('queueTrack', track)"
              title="Добавить в очередь"
              aria-label="Добавить в очередь"
            >
              <ListPlus :size="15" />
            </button>
            <button
              class="ct-btn"
              :class="{ added: isTrackInLibrary(track) }"
              @click="$emit('addToLibrary', track)"
              :title="isTrackInLibrary(track) ? 'В вашей медиатеке' : 'Добавить в медиатеку'"
              aria-label="Добавить в медиатеку"
            >
              <Check v-if="isTrackInLibrary(track)" :size="14" />
              <Plus v-else :size="14" />
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 4. Thin Bottom Action Row -->
    <footer class="post-actions-row">
      <div class="actions-left">
        <button
          class="action-pill"
          :class="{ liked: post.is_liked }"
          @click="$emit('like', post)"
          title="Нравится"
        >
          <Heart :size="14" :fill="post.is_liked ? 'currentColor' : 'none'" />
          <span>{{ post.likes_count || 0 }}</span>
        </button>

        <button
          v-if="post.tracks?.length"
          class="action-pill"
          @click="$emit('queuePost', post)"
          title="Добавить треки поста в очередь"
        >
          <ListPlus :size="14" />
          <span>В очередь</span>
        </button>

        <button
          class="action-pill"
          @click="$emit('share', post)"
          title="Поделиться"
        >
          <Share2 :size="14" />
          <span>Поделиться</span>
        </button>

        <a
          v-if="post.tg_post_url"
          :href="`${post.tg_post_url}?comment=1`"
          target="_blank"
          rel="noopener noreferrer"
          class="action-pill"
          title="Комментарии в Telegram"
        >
          <MessageCircle :size="14" />
          <span>Комменты</span>
        </a>
      </div>

      <a
        v-if="post.tg_post_url"
        :href="post.tg_post_url"
        target="_blank"
        rel="noopener noreferrer"
        class="action-tg-link"
        title="Открыть оригинал поста в Telegram"
      >
        <span>В Telegram</span>
        <ExternalLink :size="12" />
      </a>
    </footer>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import { CoverSize, formatDuration, getCoverUrl } from '@/utils'
import {
  Check,
  ExternalLink,
  Heart,
  ListPlus,
  MessageCircle,
  Music,
  Pause,
  Pin,
  Play,
  Plus,
  Share2,
  Trash2,
} from 'lucide-vue-next'

const props = defineProps({
  post: { type: Object, required: true },
  community: { type: Object, required: true },
  activeHashtag: { type: String, default: null },
  currentTrackId: { type: [Number, String], default: null },
  isPlaying: { type: Boolean, default: false },
  inLibraryIds: { type: Object, default: () => new Set() },
})

defineEmits([
  'like',
  'delete',
  'filterTag',
  'openPhoto',
  'playTrack',
  'trackMenu',
  'queueTrack',
  'queuePost',
  'addToLibrary',
  'share',
])

const externalLinks = computed(() => {
  if (!Array.isArray(props.post?.links)) return []
  return props.post.links.filter((l) => l && l.platform && l.platform !== 'telegram')
})

const hasAttachments = computed(() => {
  return Boolean(
    props.post?.photo_urls?.length ||
      externalLinks.value.length ||
      props.post?.tracks?.length
  )
})

const postType = computed(() => {
  const trackCount = props.post?.tracks?.length || 0
  if (trackCount >= 2) return { label: 'Релиз', cls: 'type-release' }
  if (trackCount === 1) return { label: 'Трек', cls: 'type-track' }
  if (externalLinks.value.length > 0) return { label: 'Анонс', cls: 'type-announce' }
  return { label: 'Мысли', cls: 'type-note' }
})

const isTrackPlaying = (trackId) => props.currentTrackId === trackId

const isTrackInLibrary = (track) => {
  if (track.in_library) return true
  return props.inLibraryIds.has(track.id)
}

const formatPlatform = (platform) => {
  const map = {
    soundcloud: 'SoundCloud',
    spotify: 'Spotify',
    youtube: 'YouTube',
    yandex: 'Яндекс',
    bandcamp: 'Bandcamp',
    other: 'Ссылка',
  }
  return map[platform] || 'Ссылка'
}

const formatPostDate = (iso) => {
  if (!iso) return ''
  try {
    const d = new Date(iso.endsWith('Z') ? iso : `${iso}Z`)
    return d.toLocaleDateString('ru-RU', {
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return ''
  }
}
</script>

<style scoped>
.post-card {
  background: var(--c-bg-2, #1a1a1a);
  border-radius: var(--r-lg, 16px);
  border: 1px solid rgba(255, 255, 255, 0.06);
  padding: 14px 16px 10px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.25);
  transition: border-color 0.15s ease;
}

.post-card.is-pinned {
  border-color: rgba(29, 185, 84, 0.32);
}

/* 1. Single-line header */
.post-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.post-author-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-wrap: nowrap;
  overflow: hidden;
}

.post-avatar {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  overflow: hidden;
  background: var(--c-bg-3, #222);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-accent);
  font-size: 12px;
  font-weight: 800;
  flex-shrink: 0;
}

.post-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.post-author-title {
  font-size: 13.5px;
  font-weight: 700;
  color: var(--c-text-1, #fff);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.head-dot {
  color: var(--c-text-3);
  font-size: 11px;
  flex-shrink: 0;
}

.post-time {
  font-size: 12px;
  color: var(--c-text-3, #808080);
  white-space: nowrap;
  flex-shrink: 0;
}

.post-type-badge {
  font-size: 10.5px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: var(--r-full);
  background: rgba(255, 255, 255, 0.06);
  color: var(--c-text-2);
  white-space: nowrap;
  flex-shrink: 0;
}

.post-type-badge.type-release {
  background: rgba(29, 185, 84, 0.16);
  color: var(--c-accent-light);
}

.post-type-badge.type-track {
  background: var(--c-accent-tint);
  color: var(--c-accent-light);
}

.post-type-badge.type-announce {
  background: rgba(255, 160, 0, 0.15);
  color: #ffb74d;
}

.post-pin-pill {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 10.5px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: var(--r-full);
  background: rgba(29, 185, 84, 0.14);
  color: var(--c-accent);
  flex-shrink: 0;
}

.post-head-tools {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.head-tool-btn {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  border: none;
  background: transparent;
  color: var(--c-text-3);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: color 0.15s ease, background 0.15s ease;
}

.head-tool-btn:hover {
  background: rgba(255, 255, 255, 0.07);
  color: var(--c-text-1);
}

.head-tool-btn.danger:hover {
  color: var(--c-error);
}

/* 2. Text & Tags */
.post-body-text {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.5;
  color: var(--c-text-1);
  white-space: pre-wrap;
  word-break: break-word;
}

.post-tags-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tag-chip {
  padding: 3px 9px;
  border-radius: var(--r-full);
  border: 1px solid rgba(34, 197, 94, 0.22);
  background: var(--c-accent-tint);
  color: var(--c-accent-light);
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
}

.tag-chip.active {
  background: rgba(34, 197, 94, 0.24);
}

/* 3. Attachments */
.post-attachments {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.attachments-photos {
  display: grid;
  gap: 8px;
}

.attachments-photos.cols-1 { grid-template-columns: 1fr; }
.attachments-photos.cols-2 { grid-template-columns: repeat(2, 1fr); }
.attachments-photos.cols-3 { grid-template-columns: repeat(3, 1fr); }

.photo-tile {
  border: none;
  padding: 0;
  border-radius: var(--r-md, 12px);
  overflow: hidden;
  background: var(--c-bg-1);
  cursor: pointer;
  max-height: 320px;
}

.photo-tile img {
  width: 100%;
  height: 100%;
  max-height: 320px;
  object-fit: cover;
  display: block;
}

.attachments-links {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.ext-link-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  padding: 5px 10px;
  border-radius: var(--r-full);
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.08);
  color: var(--c-text-1);
  font-size: 12px;
  text-decoration: none;
  transition: background 0.15s ease;
}

.ext-link-chip:hover {
  background: rgba(255, 255, 255, 0.1);
}

.platform-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--c-text-3);
  flex-shrink: 0;
}

.platform-dot.soundcloud { background: #ff5500; }
.platform-dot.spotify { background: #1db954; }
.platform-dot.youtube { background: #ff0000; }
.platform-dot.yandex { background: #ffcc00; }

.platform-name {
  font-weight: 700;
  color: var(--c-text-2);
  flex-shrink: 0;
}

.link-caption {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 240px;
}

.ext-arrow {
  color: var(--c-text-3);
  flex-shrink: 0;
}

/* Compact Track Row */
.attachments-tracks {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.compact-track-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 8px;
  border-radius: var(--r-md, 12px);
  background: rgba(255, 255, 255, 0.03);
  cursor: pointer;
  transition: background 0.15s ease;
}

.compact-track-row:hover {
  background: rgba(255, 255, 255, 0.07);
}

.compact-track-row.playing {
  background: rgba(29, 185, 84, 0.12);
}

.ct-cover {
  position: relative;
  width: 40px;
  height: 40px;
  border-radius: var(--r-sm, 8px);
  overflow: hidden;
  background: var(--c-bg-3);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.ct-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.ct-cover-icon {
  color: var(--c-text-3);
}

.ct-play-overlay {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.5);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 0.15s ease;
}

.compact-track-row:hover .ct-play-overlay,
.compact-track-row.playing .ct-play-overlay {
  opacity: 1;
}

.ct-meta {
  flex: 1;
  min-width: 0;
}

.ct-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.compact-track-row.playing .ct-title {
  color: var(--c-accent-light);
}

.ct-artist {
  font-size: 12px;
  color: var(--c-text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ct-duration {
  font-size: 11.5px;
  color: var(--c-text-3);
  font-variant-numeric: tabular-nums;
}

.ct-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}

.ct-btn {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  border: none;
  background: transparent;
  color: var(--c-text-2);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease;
}

.ct-btn:hover {
  background: rgba(255, 255, 255, 0.1);
  color: var(--c-text-1);
}

.ct-btn.added {
  color: var(--c-accent-light);
}

/* 4. Thin Bottom Action Row */
.post-actions-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

.actions-left {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.action-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border-radius: var(--r-full);
  border: none;
  background: transparent;
  color: var(--c-text-2);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
  transition: background 0.15s ease, color 0.15s ease;
}

.action-pill:hover {
  background: rgba(255, 255, 255, 0.06);
  color: var(--c-text-1);
}

.action-pill.liked {
  color: #ff5c7c;
}

.action-tg-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--c-text-3);
  text-decoration: none;
  padding: 4px 6px;
  border-radius: var(--r-sm);
}

.action-tg-link:hover {
  color: var(--c-text-1);
}

@media (max-width: 600px) {
  .post-time {
    display: none;
  }
}
</style>
