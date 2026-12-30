<template>
  <div class="profile-hero-card" :class="{ 'has-avatar-backdrop': !!avatarSrc }">
    <div class="hero-ambient-glow" :style="ambientGlowStyle"></div>

    <!-- Tiled Avatar Backdrop -->
    <div v-if="avatarSrc" class="hero-tiled-backdrop">
      <div class="hero-tiled-bg" :style="{ backgroundImage: `url(${avatarSrc})` }"></div>
      <div class="hero-tiled-overlay"></div>
    </div>
    <div v-else class="hero-fallback-backdrop">
      <span class="fallback-backdrop-initials">{{ initials }}</span>
    </div>

    <!-- ═══ 1. LEFT COLUMN: Monolithic Unified Tabs Unit ═══ -->
    <nav class="hero-monolith-tabs" aria-label="Разделы сообщества">
      <button
        class="monolith-tab-btn"
        :class="{ active: activeTab === 'overview' }"
        @click="$emit('selectTab', 'overview')"
        title="Обзор канала"
      >
        <span class="tab-edge-icon"><Sparkles :size="16" /></span>
        <span class="tab-edge-divider"></span>
        <span class="tab-edge-label">Обзор</span>
      </button>

      <button
        class="monolith-tab-btn"
        :class="{ active: activeTab === 'tracks' }"
        @click="$emit('selectTab', 'tracks')"
        title="Треки сообщества"
      >
        <span class="tab-edge-icon"><Music :size="16" /></span>
        <span class="tab-edge-divider"></span>
        <span class="tab-edge-label">Треки</span>
        <span v-if="community.tracks_count > 0" class="tab-edge-badge">{{ community.tracks_count }}</span>
      </button>

      <button
        class="monolith-tab-btn"
        :class="{ active: activeTab === 'albums' }"
        @click="$emit('selectTab', 'albums')"
        title="Релизы и альбомы"
      >
        <span class="tab-edge-icon"><Disc3 :size="16" /></span>
        <span class="tab-edge-divider"></span>
        <span class="tab-edge-label">Релизы</span>
        <span v-if="totalReleasesCount > 0" class="tab-edge-badge">{{ totalReleasesCount }}</span>
      </button>

      <button
        class="monolith-tab-btn"
        :class="{ active: activeTab === 'posts' }"
        @click="$emit('selectTab', 'posts')"
        title="Посты и лента канала"
      >
        <span class="tab-edge-icon"><Flame :size="16" /></span>
        <span class="tab-edge-divider"></span>
        <span class="tab-edge-label">Посты</span>
        <span v-if="community.posts_count > 0" class="tab-edge-badge">{{ community.posts_count }}</span>
      </button>

      <button
        v-if="community.is_owner"
        class="monolith-tab-btn"
        :class="{ active: activeTab === 'manage' }"
        @click="$emit('selectTab', 'manage')"
        title="Управление каналом и импорт"
      >
        <span class="tab-edge-icon"><Settings :size="16" /></span>
        <span class="tab-edge-divider"></span>
        <span class="tab-edge-label">Управление</span>
      </button>
    </nav>

    <!-- ═══ 2. CENTER COLUMN: Channel Identity, External Chips & Actions ═══ -->
    <div class="hero-body">
      <div class="hero-meta-top">
        <span class="hero-type-label">
          {{ community.kind === 'artist' ? 'КАНАЛ АРТИСТА' : 'ПАБЛИК' }}
        </span>
        <span v-if="community.is_owner" class="self-badge">Админ</span>
        <span v-if="!community.is_public" class="hidden-handle-badge" title="Скрыт из каталога">
          <Lock :size="11" /> скрыт
        </span>
      </div>

      <h1 class="hero-name" :title="community.title">{{ community.title }}</h1>

      <!-- Handle & compact external link chips -->
      <div class="hero-subline">
        <a
          v-if="community.username"
          :href="community.tg_url"
          target="_blank"
          rel="noopener noreferrer"
          class="hero-handle-link"
          title="Открыть канал в Telegram"
        >
          @{{ community.username }}
        </a>

        <template v-for="link in extractedLinks" :key="link.url">
          <span v-if="community.username" class="stat-separator">•</span>
          <a
            class="hero-ext-badge"
            :class="`ext-${link.platform}`"
            :href="link.url"
            target="_blank"
            rel="noopener noreferrer"
            :title="link.tooltip"
          >
            <span class="ext-dot" :class="`dot-${link.platform}`"></span>
            <span class="ext-badge-name">{{ link.label }}</span>
            <ExternalLink :size="10" class="ext-badge-direct-link" />
          </a>
        </template>
      </div>

      <!-- Clean bio text (raw URLs stripped out) -->
      <p v-if="cleanBio" class="hero-bio" :title="cleanBio">{{ cleanBio }}</p>

      <!-- Action Buttons Bar -->
      <div class="hero-actions-bar">
        <!-- Play & Shuffle Capsule -->
        <div v-if="community.tracks_count > 0" class="action-buttons hero-play-capsule">
          <button
            class="action-btn play-btn"
            @click="$emit('play')"
            title="Слушать все треки канала"
          >
            <Play :size="19" fill="currentColor" />
          </button>
          <button
            v-if="community.tracks_count > 1"
            class="action-btn shuffle-btn"
            @click="$emit('shuffle')"
            title="Перемешать треки канала"
          >
            <Shuffle :size="17" />
          </button>
        </div>

        <!-- Subscribe / Unsubscribe button -->
        <button
          class="comm-subscribe-btn"
          v-smooth-size
          :class="{ 'is-following': community.is_following }"
          :disabled="followLoading"
          @click="$emit('follow')"
          :title="community.is_following ? 'Нажмите, чтобы отписаться' : 'Подписаться на обновления канала'"
        >
          <span v-if="community.is_following" class="sub-slot-grid">
            <span class="sub-state sub-state-default">
              <UserCheck :size="15" />
              <span>Вы подписаны</span>
            </span>
            <span class="sub-state sub-state-hover">
              <UserMinus :size="15" />
              <span>Отписаться</span>
            </span>
          </span>
          <span v-else class="sub-state">
            <UserPlus :size="15" />
            <span>Подписаться</span>
          </span>
        </button>

        <!-- Pin to left sidebar -->
        <button
          class="hero-pill-btn"
          :class="{ 'is-pinned': isPinned }"
          @click="$emit('togglePin')"
          :title="isPinned ? 'Открепить из сайдбара' : 'Закрепить в сайдбаре'"
        >
          <Pin :size="17" />
        </button>

        <!-- Open in Telegram -->
        <a
          v-if="community.tg_url"
          :href="community.tg_url"
          target="_blank"
          rel="noopener noreferrer"
          class="hero-pill-btn"
          title="Открыть канал в Telegram"
        >
          <Send :size="17" />
        </a>

        <!-- Share -->
        <button
          class="hero-pill-btn"
          @click="$emit('share')"
          title="Поделиться страницей канала"
        >
          <Share2 :size="17" />
        </button>

        <!-- Manage (owner only) -->
        <button
          v-if="community.is_owner"
          class="hero-pill-btn"
          :class="{ 'is-active': activeTab === 'manage' }"
          @click="$emit('selectTab', activeTab === 'manage' ? 'overview' : 'manage')"
          title="Настройки канала и импорт"
        >
          <Settings :size="17" />
        </button>
      </div>
    </div>

    <!-- ═══ 3. RIGHT COLUMN: Channel Summary Metrics Panel ═══ -->
    <aside class="hero-tab-details-panel" aria-label="Сводка канала">
      <div class="tab-panel-inner">
        <div class="panel-header">
          <Sparkles :size="13" class="panel-header-icon" />
          <span class="panel-header-title">Сводка канала</span>
        </div>
        <div class="panel-stats-grid">
          <button class="panel-stat-cell active-metric" @click="$emit('selectTab', 'tracks')" title="Открыть треки">
            <span class="panel-stat-num">{{ community.tracks_count || 0 }}</span>
            <span class="panel-stat-lbl">{{ getTracksWord(community.tracks_count || 0) }}</span>
          </button>

          <button class="panel-stat-cell" @click="$emit('selectTab', 'albums')" title="Открыть релизы и альбомы">
            <span class="panel-stat-num">{{ totalReleasesCount }}</span>
            <span class="panel-stat-lbl">релизов</span>
          </button>

          <button class="panel-stat-cell" @click="$emit('selectTab', 'posts')" title="Открыть посты канала">
            <span class="panel-stat-num">{{ community.posts_count || 0 }}</span>
            <span class="panel-stat-lbl">постов</span>
          </button>

          <div class="panel-stat-cell" title="Подписчики в AuxBass">
            <span class="panel-stat-num">{{ community.followers_count || 0 }}</span>
            <span class="panel-stat-lbl">слушателей</span>
          </div>
        </div>
      </div>
    </aside>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { CoverSize, getCoverUrl } from '@/utils'
import { getTracksWord } from '@/views/profile/profileUtils'
import {
  Disc3,
  ExternalLink,
  Flame,
  Lock,
  Music,
  Pin,
  Play,
  Send,
  Settings,
  Share2,
  Shuffle,
  Sparkles,
  UserCheck,
  UserMinus,
  UserPlus,
} from 'lucide-vue-next'

const props = defineProps({
  community: { type: Object, required: true },
  activeTab: { type: String, default: 'overview' },
  followLoading: { type: Boolean, default: false },
  isPinned: { type: Boolean, default: false },
  releasesCount: { type: Number, default: 0 },
  albumsCount: { type: Number, default: 0 },
})

defineEmits(['selectTab', 'play', 'shuffle', 'follow', 'togglePin', 'share'])

const avatarSrc = computed(() =>
  props.community?.avatar_url ? getCoverUrl(props.community.avatar_url, CoverSize.LARGE) : null
)

const initials = computed(() => {
  const t = props.community?.title || 'C'
  return t.charAt(0).toUpperCase()
})

const ambientGlowStyle = computed(() => ({
  background:
    props.community?.kind === 'artist'
      ? 'radial-gradient(ellipse at 30% 20%, rgba(34, 197, 94, 0.22), transparent 65%)'
      : 'radial-gradient(ellipse at 30% 20%, rgba(0, 230, 118, 0.16), transparent 65%)',
}))

const totalReleasesCount = computed(() => {
  const r = props.releasesCount || props.community?.releases_count || 0
  const a = props.albumsCount || props.community?.albums_count || 0
  return r + a
})

const classifyUrl = (rawUrl) => {
  try {
    const u = new URL(rawUrl)
    const host = u.hostname.toLowerCase()
    const path = u.pathname || ''
    if (host.includes('soundcloud.com')) {
      return { platform: 'sc', label: 'SoundCloud', tooltip: `SoundCloud: ${rawUrl}` }
    }
    if (host.includes('kick.com')) {
      return { platform: 'kick', label: 'Kick', tooltip: `Kick: ${rawUrl}` }
    }
    if (host.includes('tiktok.com')) {
      return { platform: 'tiktok', label: 'TikTok', tooltip: `TikTok: ${rawUrl}` }
    }
    if (host.includes('youtube.com') || host.includes('youtu.be')) {
      return { platform: 'yt', label: 'YouTube', tooltip: `YouTube: ${rawUrl}` }
    }
    if (host.includes('spotify.com')) {
      return { platform: 'sp', label: 'Spotify', tooltip: `Spotify: ${rawUrl}` }
    }
    if (host.includes('music.yandex')) {
      return { platform: 'ym', label: 'Яндекс', tooltip: `Яндекс Музыка: ${rawUrl}` }
    }
    if (host === 't.me' || host.includes('telegram.me')) {
      if (path.startsWith('/boost')) {
        return { platform: 'tg', label: 'Буст канала', tooltip: `Поддержать канал: ${rawUrl}` }
      }
      return { platform: 'tg', label: path.replace(/^\//, '@') || 'Telegram', tooltip: `Telegram: ${rawUrl}` }
    }
    return { platform: 'other', label: host.replace(/^www\./, ''), tooltip: rawUrl }
  } catch {
    return { platform: 'other', label: 'Ссылка', tooltip: rawUrl }
  }
}

const extractedLinks = computed(() => {
  const seen = new Set()
  const result = []

  const addUrl = (url, customLabel) => {
    const clean = (url || '').trim()
    if (!clean || !clean.startsWith('http') || seen.has(clean)) return
    seen.add(clean)
    const info = classifyUrl(clean)
    result.push({
      url: clean,
      platform: info.platform,
      label: customLabel || info.label,
      tooltip: info.tooltip,
    })
  }

  for (const item of props.community?.external_links || []) {
    if (item?.url) addUrl(item.url, item.label)
  }

  const desc = props.community?.description || ''
  const matches = desc.match(/https?:\/\/[^\s<>"')]+/gi) || []
  for (const m of matches) {
    addUrl(m)
  }

  return result.slice(0, 6)
})

const cleanBio = computed(() => {
  const raw = props.community?.description || ''
  if (!raw) return ''
  // Strip raw URLs and blank lines left behind
  const lines = raw
    .split(/\r?\n/)
    .map((line) => line.replace(/https?:\/\/[^\s]+/gi, '').replace(/^[\s•·\-/|]+|[\s•·\-/|]+$/g, '').trim())
    .filter(Boolean)
  return lines.join(' • ')
})
</script>

<style scoped>
.profile-hero-card {
  position: relative;
  overflow: hidden;
  border-radius: var(--r-xl, 24px);
  background: var(--c-bg-2, #181818);
  border: 1px solid rgba(255, 255, 255, 0.08);
  padding: 0 20px 0 0;
  margin-bottom: 24px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.35);
  display: flex;
  align-items: stretch;
  justify-content: space-between;
  gap: 20px;
}

.hero-ambient-glow {
  position: absolute;
  top: -60px;
  left: -40px;
  right: -40px;
  height: 240px;
  pointer-events: none;
  opacity: 0.95;
  filter: blur(28px);
}

.hero-tiled-backdrop {
  position: absolute;
  inset: 0;
  pointer-events: none;
  z-index: 0;
  overflow: hidden;
}

.hero-tiled-bg {
  position: absolute;
  inset: 0;
  background-repeat: repeat;
  background-size: 160px 160px;
  background-position: center center;
  filter: brightness(0.66) saturate(1.15);
  opacity: 0.95;
}

.hero-tiled-overlay {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(ellipse 70% 70% at center, rgba(15, 15, 20, 0.16) 0%, rgba(15, 15, 20, 0.45) 55%, rgba(15, 15, 20, 0.86) 100%),
    linear-gradient(180deg, rgba(18, 18, 24, 0.14) 0%, rgba(18, 18, 24, 0.56) 100%);
}

.hero-fallback-backdrop {
  position: absolute;
  inset: 0;
  pointer-events: none;
  z-index: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0.28;
  background: linear-gradient(135deg, rgba(34, 197, 94, 0.18), rgba(0, 230, 118, 0.1));
}

.fallback-backdrop-initials {
  font-size: 96px;
  font-weight: 800;
  color: rgba(255, 255, 255, 0.12);
  user-select: none;
}

/* 1. LEFT COLUMN: Monolith Tabs */
.hero-monolith-tabs {
  position: relative;
  z-index: 2;
  width: 205px;
  min-width: 205px;
  max-width: 205px;
  flex: 0 0 205px;
  align-self: stretch;
  display: flex;
  flex-direction: column;
  background: rgba(10, 10, 14, 0.82);
  backdrop-filter: blur(20px);
  -webkit-backdrop-filter: blur(20px);
  border-radius: var(--r-xl, 24px) 0 0 var(--r-xl, 24px);
  border-right: 1px solid rgba(255, 255, 255, 0.09);
  overflow: hidden;
  box-shadow: 6px 0 20px rgba(0, 0, 0, 0.4), inset -1px 0 0 rgba(255, 255, 255, 0.03);
}

.monolith-tab-btn {
  display: flex;
  align-items: center;
  flex: 1;
  width: 100%;
  min-height: 40px;
  padding: 0 12px 0 10px;
  background: transparent;
  border: none;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
  border-left: 4px solid transparent;
  color: var(--c-text-2, #aaa);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  text-align: left;
  user-select: none;
  transition: all 0.18s cubic-bezier(0.2, 0.8, 0.2, 1);
  outline: none;
}

.monolith-tab-btn:last-child {
  border-bottom: none;
}

.monolith-tab-btn:hover:not(.active) {
  background: rgba(255, 255, 255, 0.04);
  color: var(--c-text-1, #fff);
  border-left-color: rgba(255, 255, 255, 0.3);
}

.monolith-tab-btn.active {
  background: linear-gradient(90deg, rgba(29, 185, 84, 0.16) 0%, rgba(24, 24, 30, 0.85) 50%, rgba(14, 14, 18, 0.85) 100%);
  border-left: 4px solid var(--c-accent, #1db954);
  color: #ffffff;
}

.tab-edge-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  flex-shrink: 0;
  color: var(--c-text-3, #888);
}

.monolith-tab-btn.active .tab-edge-icon {
  color: var(--c-accent, #1db954);
}

.tab-edge-divider {
  width: 1px;
  height: 16px;
  background: rgba(255, 255, 255, 0.08);
  margin: 0 8px;
  flex-shrink: 0;
}

.monolith-tab-btn.active .tab-edge-divider {
  background: var(--c-accent, #1db954);
  box-shadow: 0 0 8px var(--c-accent-glow, rgba(29, 185, 84, 0.5));
}

.tab-edge-label {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tab-edge-badge {
  font-size: 11px;
  font-weight: 700;
  padding: 1.5px 6px;
  border-radius: var(--r-full, 9999px);
  background: rgba(255, 255, 255, 0.07);
  color: var(--c-text-3, #999);
  margin-left: 5px;
  flex-shrink: 0;
  border: 1px solid rgba(255, 255, 255, 0.06);
}

.monolith-tab-btn.active .tab-edge-badge {
  background: rgba(29, 185, 84, 0.18);
  color: var(--c-accent, #1db954);
  border-color: rgba(29, 185, 84, 0.35);
}

/* 2. CENTER COLUMN */
.hero-body {
  position: relative;
  z-index: 2;
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 20px 0;
  gap: 8px;
}

.hero-meta-top {
  display: flex;
  align-items: center;
  gap: 8px;
}

.hero-type-label {
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.12em;
  color: var(--c-text-3, rgba(255, 255, 255, 0.58));
  text-transform: uppercase;
}

.self-badge {
  display: inline-block;
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-accent, #1db954);
  color: #000;
}

.hidden-handle-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.08);
  color: var(--c-text-3, rgba(255, 255, 255, 0.6));
}

.hero-name {
  font-size: 32px;
  font-weight: 800;
  color: var(--c-text-1, #fff);
  margin: 0;
  line-height: 1.15;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  letter-spacing: -0.025em;
  text-shadow: 0 2px 14px rgba(0, 0, 0, 0.95), 0 0 24px rgba(0, 0, 0, 0.85);
}

.hero-subline {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: 13px;
  color: var(--c-text-2, rgba(255, 255, 255, 0.85));
}

.hero-handle-link {
  font-size: 13px;
  color: var(--c-accent, #1db954);
  font-weight: 600;
  text-decoration: none;
}

.hero-handle-link:hover {
  text-decoration: underline;
}

.stat-separator {
  color: rgba(255, 255, 255, 0.28);
  font-size: 11px;
}

.hero-ext-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  background: rgba(12, 12, 16, 0.62);
  backdrop-filter: blur(8px);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 9999px;
  padding: 2px 9px;
  color: var(--c-text-1, #fff);
  font-size: 11.5px;
  font-weight: 600;
  text-decoration: none;
  transition: all 0.18s ease;
}

.hero-ext-badge:hover {
  background: rgba(255, 255, 255, 0.14);
  border-color: rgba(255, 255, 255, 0.25);
}

.ext-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--c-text-3);
}

.dot-sc { background: #ff5500; }
.dot-kick { background: #53fc18; }
.dot-tiktok { background: #ff0050; }
.dot-yt { background: #ff0000; }
.dot-sp { background: #1db954; }
.dot-ym { background: #ffcc00; }
.dot-tg { background: #2aabee; }

.ext-badge-direct-link {
  opacity: 0.65;
}

.hero-bio {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.4;
  color: rgba(255, 255, 255, 0.78);
  text-shadow: 0 1px 8px rgba(0, 0, 0, 0.9);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  max-width: 560px;
}

.hero-actions-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 4px;
}

.hero-play-capsule {
  flex-shrink: 0;
}

.hero-pill-btn {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: var(--c-text-1, #fff);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  text-decoration: none;
  transition: all 0.2s cubic-bezier(0.2, 0.8, 0.2, 1);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
  flex-shrink: 0;
}

.hero-pill-btn:hover:not(:disabled) {
  background: rgba(255, 255, 255, 0.16);
  border-color: rgba(255, 255, 255, 0.24);
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.35);
}

.hero-pill-btn:active:not(:disabled) {
  transform: scale(0.95);
}

.hero-pill-btn.is-pinned,
.hero-pill-btn.is-active {
  background: rgba(29, 185, 84, 0.16);
  color: var(--c-accent, #1db954);
  border-color: rgba(29, 185, 84, 0.4);
}

.comm-subscribe-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  height: 40px;
  padding: 0 16px;
  border-radius: var(--r-full, 9999px);
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: var(--c-accent, #1db954);
  color: var(--c-accent-text, #000);
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  flex-shrink: 0;
  box-shadow: 3px 3px 8px var(--sh-dark, rgba(0, 0, 0, 0.6)), 0 0 12px var(--c-accent-glow, rgba(29, 185, 84, 0.35));
  transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease, transform 0.12s ease;
}

.comm-subscribe-btn:hover:not(:disabled) {
  background: var(--c-accent-light, #1ed760);
  box-shadow: 3px 3px 10px var(--sh-dark, rgba(0, 0, 0, 0.7)), 0 0 16px var(--c-accent-glow, rgba(29, 185, 84, 0.5));
}

.comm-subscribe-btn:active:not(:disabled) {
  transform: scale(0.96);
}

.comm-subscribe-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.comm-subscribe-btn.is-following {
  background: rgba(16, 16, 20, 0.85);
  color: var(--c-accent-light, #1ed760);
  border-color: rgba(29, 185, 84, 0.45);
  box-shadow: inset 2px 2px 5px var(--sh-inset-dark, rgba(0, 0, 0, 0.75)), 0 0 10px rgba(29, 185, 84, 0.2);
}

.sub-slot-grid {
  display: inline-grid;
  align-items: center;
  justify-items: center;
}

.sub-slot-grid > .sub-state {
  grid-area: 1 / 1;
}

.sub-state {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  white-space: nowrap;
}

.sub-state-hover {
  visibility: hidden;
  opacity: 0;
}

.comm-subscribe-btn.is-following:hover:not(:disabled) {
  background: rgba(244, 67, 54, 0.14);
  color: #ff8a80;
  border-color: rgba(244, 67, 54, 0.45);
  box-shadow: inset 2px 2px 5px var(--sh-inset-dark, rgba(0, 0, 0, 0.75)), 0 0 10px rgba(244, 67, 54, 0.22);
}

.comm-subscribe-btn.is-following:hover:not(:disabled) .sub-state-default {
  visibility: hidden;
  opacity: 0;
}

.comm-subscribe-btn.is-following:hover:not(:disabled) .sub-state-hover {
  visibility: visible;
  opacity: 1;
}

/* 3. RIGHT COLUMN: Summary Panel */
.hero-tab-details-panel {
  position: relative;
  z-index: 2;
  width: 240px;
  min-width: 240px;
  max-width: 240px;
  flex: 0 0 240px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-self: center;
  margin: 16px 0;
  background: rgba(18, 18, 22, 0.65);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: var(--r-lg, 16px);
  padding: 14px 16px;
  box-shadow: inset 1px 1px 3px rgba(0, 0, 0, 0.5), inset -1px -1px 2px rgba(255, 255, 255, 0.03);
}

.panel-header {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--c-text-3, #777);
  margin-bottom: 8px;
}

.panel-header-icon {
  color: var(--c-accent, #1db954);
}

.panel-stats-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 6px;
}

.panel-stat-cell {
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.05);
  border-radius: var(--r-sm, 8px);
  padding: 5px 8px;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  text-align: left;
  cursor: pointer;
  color: inherit;
  transition: all 0.15s ease;
  font-family: inherit;
}

.panel-stat-cell:hover {
  background: rgba(255, 255, 255, 0.08);
  border-color: rgba(255, 255, 255, 0.14);
}

.panel-stat-cell.active-metric {
  background: rgba(29, 185, 84, 0.08);
  border-color: rgba(29, 185, 84, 0.24);
}

.panel-stat-cell.active-metric .panel-stat-num {
  color: var(--c-accent-light, #1ed760);
}

div.panel-stat-cell {
  cursor: default;
}

div.panel-stat-cell:hover {
  background: rgba(255, 255, 255, 0.03);
  border-color: rgba(255, 255, 255, 0.05);
  transform: none;
}

.panel-stat-num {
  font-size: 15px;
  font-weight: 800;
  color: var(--c-text-1, #fff);
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
}

.panel-stat-lbl {
  font-size: 10.5px;
  color: var(--c-text-3, #888);
  margin-top: 1px;
}

/* Responsive (mirrors ProfileHeroCard) */
@media (max-width: 1200px) and (min-width: 769px) {
  .profile-hero-card {
    display: grid;
    grid-template-columns: 205px 1fr;
    grid-template-areas:
      "tabs body"
      "details details";
    gap: 0;
    padding: 0;
  }
  .hero-monolith-tabs {
    grid-area: tabs;
    border-radius: var(--r-xl, 24px) 0 0 0;
  }
  .hero-body {
    grid-area: body;
    padding: 18px 24px;
  }
  .hero-name {
    font-size: 26px;
  }
  .hero-tab-details-panel {
    grid-area: details;
    width: 100% !important;
    min-width: 0 !important;
    max-width: 100% !important;
    margin: 0;
    border: none;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 0 0 var(--r-xl, 24px) var(--r-xl, 24px);
    background: linear-gradient(180deg, rgba(14, 14, 18, 0.82) 0%, rgba(10, 10, 14, 0.94) 100%);
    padding: 12px 20px;
  }
  .hero-tab-details-panel .panel-stats-grid {
    grid-template-columns: repeat(4, 1fr) !important;
  }
  .hero-tab-details-panel .panel-stat-cell {
    align-items: center;
    text-align: center;
  }
}

@media (max-width: 768px) {
  .profile-hero-card {
    display: grid;
    grid-template-columns: 48px 1fr !important;
    grid-template-areas:
      "tabs body"
      "details details";
    gap: 0;
    padding: 0;
  }
  .hero-monolith-tabs {
    grid-area: tabs;
    width: 48px !important;
    min-width: 48px !important;
    max-width: 48px !important;
    flex: 0 0 48px !important;
    border-radius: var(--r-xl, 24px) 0 0 0;
  }
  .monolith-tab-btn {
    flex: 0 0 42px !important;
    height: 42px !important;
    min-height: 42px !important;
    padding: 0 !important;
    justify-content: center !important;
  }
  .tab-edge-divider,
  .tab-edge-label,
  .tab-edge-badge {
    display: none !important;
  }
  .hero-body {
    grid-area: body;
    padding: 16px 16px 16px 14px;
  }
  .hero-name {
    font-size: 24px;
  }
  .hero-tab-details-panel {
    grid-area: details;
    width: 100% !important;
    min-width: 0 !important;
    max-width: 100% !important;
    margin: 0;
    border: none;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 0 0 var(--r-xl, 24px) var(--r-xl, 24px);
    background: linear-gradient(180deg, rgba(14, 14, 18, 0.82) 0%, rgba(10, 10, 14, 0.94) 100%);
    padding: 12px 16px;
  }
  .hero-tab-details-panel .panel-stats-grid {
    grid-template-columns: repeat(4, 1fr) !important;
  }
  .hero-tab-details-panel .panel-stat-cell {
    align-items: center;
    text-align: center;
    padding: 4px 6px;
  }
}

@container userprofile (max-width: 980px) {
  .profile-hero-card {
    display: grid;
    grid-template-columns: 205px 1fr !important;
    grid-template-areas:
      "tabs body"
      "details details";
    gap: 0;
    padding: 0;
  }
  .hero-monolith-tabs {
    grid-area: tabs;
    border-radius: var(--r-xl, 24px) 0 0 0;
  }
  .hero-body {
    grid-area: body;
    padding: 18px 24px;
  }
  .hero-name {
    font-size: 26px;
  }
  .hero-tab-details-panel {
    grid-area: details;
    width: 100% !important;
    min-width: 0 !important;
    max-width: 100% !important;
    margin: 0;
    border: none;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 0 0 var(--r-xl, 24px) var(--r-xl, 24px);
    background: linear-gradient(180deg, rgba(14, 14, 18, 0.82) 0%, rgba(10, 10, 14, 0.94) 100%);
    padding: 12px 20px;
  }
  .hero-tab-details-panel .panel-stats-grid {
    grid-template-columns: repeat(4, 1fr) !important;
  }
  .hero-tab-details-panel .panel-stat-cell {
    align-items: center;
    text-align: center;
  }
}

@container userprofile (max-width: 700px) {
  .profile-hero-card {
    grid-template-columns: 48px 1fr !important;
  }
  .hero-monolith-tabs {
    width: 48px !important;
    min-width: 48px !important;
    max-width: 48px !important;
    flex: 0 0 48px !important;
  }
  .monolith-tab-btn {
    flex: 0 0 42px !important;
    height: 42px !important;
    min-height: 42px !important;
    padding: 0 !important;
    justify-content: center !important;
  }
  .tab-edge-divider,
  .tab-edge-label,
  .tab-edge-badge {
    display: none !important;
  }
  .hero-body {
    padding: 16px 14px;
  }
  .hero-name {
    font-size: 24px;
  }
}
</style>
