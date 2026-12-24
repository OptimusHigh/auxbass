<template>
  <div class="search-landing-container">
    <!-- 1. Recent Searches (Collapsible Spoiler) -->
    <section v-if="recentSearches && recentSearches.length > 0" class="landing-section recent-section">
      <div class="recent-spoiler" :class="{ expanded: isRecentExpanded }">
        <button
          type="button"
          class="recent-spoiler-trigger"
          :aria-expanded="isRecentExpanded"
          @click="isRecentExpanded = !isRecentExpanded"
        >
          <span class="title-with-icon">
            <Clock :size="16" class="section-icon text-muted" />
            <span class="section-heading">Недавние запросы</span>
            <span class="recent-count-badge">{{ recentSearches.length }}</span>
          </span>
          <ChevronDown :size="16" class="recent-chevron" :class="{ rotated: isRecentExpanded }" />
        </button>

        <div class="recent-spoiler-body" :class="{ expanded: isRecentExpanded }" :aria-hidden="!isRecentExpanded">
          <div class="recent-spoiler-inner">
            <div class="recent-spoiler-content">
              <div class="recent-chips">
                <div
                  v-for="item in recentSearches"
                  :key="item"
                  class="recent-chip"
                  @click="$emit('recentClick', item)"
                >
                  <Clock :size="13" class="chip-clock-icon" />
                  <span class="chip-text">{{ item }}</span>
                  <button
                    type="button"
                    class="chip-remove-btn"
                    @click.stop="$emit('removeRecent', item)"
                    title="Удалить из истории"
                    aria-label="Удалить из истории"
                  >
                    <X :size="13" />
                  </button>
                </div>
              </div>
              <div class="recent-spoiler-footer">
                <button type="button" class="clear-all-btn" @click="$emit('clearRecent')">
                  Очистить
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- 2. Search Sources (Quick Switchers) -->
    <section class="landing-section sources-section">
      <div class="section-header">
        <div class="title-with-icon">
          <Globe :size="17" class="section-icon text-accent" />
          <h3 class="section-heading">Искать в источниках</h3>
        </div>
      </div>
      <div class="sources-grid">
        <!-- SoundCloud -->
        <div class="source-card sc-card" @click="$emit('selectSource', 'soundcloud')">
          <div class="source-icon-wrap sc-icon-wrap">
            <Radio :size="22" />
            <span v-if="scAccount?.connected" class="source-status-badge" title="SoundCloud подключен">
              <Check :size="9" :stroke-width="3.5" />
            </span>
          </div>
          <div class="source-info">
            <div class="source-title-row">
              <span class="source-name">SoundCloud</span>
              <span v-if="scAccount?.connected" class="source-connected-badge" title="Аккаунт подключен">Подключен</span>
            </div>
            <p class="source-desc">
              {{ scAccount?.connected ? 'Поиск, ваши лайки и авторские треки' : 'Поиск по миллионам треков' }}
            </p>
          </div>
          <ArrowRight :size="16" class="source-arrow" />
        </div>

        <!-- Yandex Music -->
        <div class="source-card ym-card" @click="$emit('selectSource', 'yandex')">
          <div class="source-icon-wrap ym-icon-wrap">
            <Music :size="22" />
            <span v-if="ymAccount?.connected" class="source-status-badge" title="Яндекс Музыка подключена">
              <Check :size="9" :stroke-width="3.5" />
            </span>
          </div>
          <div class="source-info">
            <div class="source-title-row">
              <span class="source-name">Яндекс Музыка</span>
              <span v-if="ymAccount?.connected" class="source-connected-badge" title="Аккаунт подключен">Подключен</span>
            </div>
            <p class="source-desc">
              {{ ymAccount?.connected ? 'Поиск, ваши лайки и плейлисты' : 'Поиск и импорт треков' }}
            </p>
          </div>
          <ArrowRight :size="16" class="source-arrow" />
        </div>

        <!-- Spotify -->
        <div class="source-card sp-card" @click="$emit('selectSource', 'spotify')">
          <div class="source-icon-wrap sp-icon-wrap">
            <Disc3 :size="22" />
            <span v-if="spAccount?.connected" class="source-status-badge" title="Spotify подключен">
              <Check :size="9" :stroke-width="3.5" />
            </span>
          </div>
          <div class="source-info">
            <div class="source-title-row">
              <span class="source-name">Spotify</span>
              <span v-if="spAccount?.connected" class="source-connected-badge" title="Аккаунт подключен">Подключен</span>
            </div>
            <p class="source-desc">
              {{ spAccount?.connected ? 'Поиск и перенос любимых треков' : 'Поиск и импорт треков' }}
            </p>
          </div>
          <ArrowRight :size="16" class="source-arrow" />
        </div>

        <!-- YouTube Music -->
        <div class="source-card yt-card" @click="$emit('selectSource', 'youtube')">
          <div class="source-icon-wrap yt-icon-wrap">
            <Play :size="20" fill="currentColor" />
          </div>
          <div class="source-info">
            <div class="source-title-row">
              <span class="source-name">YouTube Music</span>
            </div>
            <p class="source-desc">Поиск аудиотреков и клипов</p>
          </div>
          <ArrowRight :size="16" class="source-arrow" />
        </div>

        <!-- Library (Local Catalog) -->
        <div class="source-card lib-card" @click="$emit('selectSource', 'tracks')">
          <div class="source-icon-wrap lib-icon-wrap">
            <Folder :size="22" />
          </div>
          <div class="source-info">
            <div class="source-title-row">
              <span class="source-name">Моя медиатека</span>
            </div>
            <p class="source-desc">Искать только среди сохранённых треков</p>
          </div>
          <ArrowRight :size="16" class="source-arrow" />
        </div>
      </div>
    </section>

    <!-- 3. Quick Tag Pills (Compact Row) -->
    <section v-if="cleanDisplayTags.length > 0" class="landing-section tags-section">
      <div class="section-header">
        <div class="title-with-icon">
          <Hash :size="17" class="section-icon text-accent" />
          <h3 class="section-heading">Популярные стили</h3>
        </div>
        <div class="tag-scope-mini">
          <button 
            class="scope-mini-btn" 
            :class="{ active: tagScope === 'library' }"
            @click="$emit('switchScope', 'library')"
            title="Стили из добавленных в медиатеку треков"
          >
            <Folder :size="11" />
            <span>В медиатеке</span>
          </button>
          <button 
            class="scope-mini-btn" 
            :class="{ active: tagScope === 'global' }"
            @click="$emit('switchScope', 'global')"
            title="Все популярные стили каталога"
          >
            <Globe :size="11" />
            <span>Каталог</span>
          </button>
        </div>
      </div>

      <div class="tag-pills-row">
        <button 
          v-for="tag in cleanDisplayTags" 
          :key="tag.name"
          class="tag-pill-btn"
          @click="$emit('tagClick', tag.name)"
        >
          <span class="tag-hash">#</span>
          <span class="tag-label">{{ tag.name }}</span>
          <span v-if="tag.track_count > 0" class="tag-count-badge">{{ tag.track_count }}</span>
        </button>
      </div>
    </section>

    <!-- 4. Handy Search Hints -->
    <div class="search-hints-banner">
      <div class="hint-item">
        <div class="hint-icon-box">
          <Hash :size="14" />
        </div>
        <div class="hint-text">
          <strong>Поиск по тегам:</strong> начните запрос с символа <code class="hint-code">#</code> (например, <code class="hint-code">#phonk</code> или <code class="hint-code">#dubstep</code>), чтобы найти треки по стилю.
        </div>
      </div>
      <div class="hint-item">
        <div class="hint-icon-box">
          <ExternalLink :size="14" />
        </div>
        <div class="hint-text">
          <strong>Быстрый импорт:</strong> вставьте ссылку на трек, альбом или плейлист из <span class="text-white">SoundCloud</span>, <span class="text-white">Яндекс Музыки</span>, <span class="text-white">YouTube</span> или <span class="text-white">Spotify</span> прямо в поисковую строку.
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { 
  Clock, 
  X, 
  Globe, 
  Radio, 
  Disc3, 
  Play, 
  Folder, 
  Music,
  ArrowRight, 
  Hash, 
  ExternalLink,
  Check,
  ChevronDown
} from 'lucide-vue-next'

const props = defineProps({
  tagScope: {
    type: String,
    default: 'library'
  },
  loadingTags: {
    type: Boolean,
    default: false
  },
  tags: {
    type: Array,
    default: () => []
  },
  displayTags: {
    type: Array,
    default: () => []
  },
  recentSearches: {
    type: Array,
    default: () => []
  },
  scAccount: {
    type: Object,
    default: null
  },
  ymAccount: {
    type: Object,
    default: null
  },
  spAccount: {
    type: Object,
    default: null
  }
})

const emit = defineEmits([
  'switchScope', 
  'tagClick', 
  'recentClick', 
  'removeRecent', 
  'clearRecent',
  'selectSource'
])

const isRecentExpanded = ref(false)

// Filter out duplicate and non-musical tags (e.g. country codes, duplicates)
const ignoredTags = new Set(['russian', 'british', 'usa', 'uk', 'american', 'german', 'japanese'])

const cleanDisplayTags = computed(() => {
  const source = (props.tags && props.tags.length > 0) ? props.tags : props.displayTags
  if (!source || source.length === 0) return []

  const seen = new Set()
  const result = []

  for (const t of source) {
    if (!t || !t.name) continue
    const norm = t.name.toLowerCase().replace(/[\s\-_]+/g, '')
    if (ignoredTags.has(norm) || seen.has(norm)) continue
    seen.add(norm)
    result.push(t)
    if (result.length >= 14) break
  }

  return result
})
</script>

<style scoped>
.search-landing-container {
  container-type: inline-size;
  container-name: searchLanding;
  display: flex;
  flex-direction: column;
  gap: 24px;
  padding: 4px 0 32px;
  animation: fadeIn var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}

.landing-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* Section Header */
.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.title-with-icon {
  display: flex;
  align-items: center;
  gap: 8px;
}

.section-icon {
  flex-shrink: 0;
}

.text-accent {
  color: var(--c-accent, #1db954);
}

.text-muted {
  color: var(--c-text-3, #808080);
}

.section-heading {
  font-size: 15px;
  font-weight: 700;
  color: var(--c-text-1, #ffffff);
  margin: 0;
  letter-spacing: -0.01em;
}

/* 1. Recent Searches Collapsible Spoiler */
.recent-spoiler {
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-lg, 16px);
  box-shadow:
    5px 5px 12px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 6px var(--sh-light, rgba(255, 255, 255, 0.055));
  overflow: hidden;
}

.recent-spoiler-trigger {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  background: transparent;
  border: none;
  color: var(--c-text-1, #ffffff);
  cursor: pointer;
  font-family: inherit;
  text-align: left;
  transition:
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  user-select: none;
  -webkit-tap-highlight-color: transparent;
}

.recent-spoiler-trigger:hover {
  background: var(--c-bg-3, #222222);
}

.recent-spoiler-trigger:active {
  background: var(--c-bg-1, #121212);
}

.recent-count-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  padding: 1px 7px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-0, #0d0d0d);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 2px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
  color: var(--c-text-2, #b3b3b3);
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.recent-chevron {
  color: var(--c-text-3, #808080);
  flex-shrink: 0;
  transition:
    transform var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.recent-chevron.rotated {
  transform: rotate(180deg);
  color: var(--c-accent, #1db954);
}

.recent-spoiler-body {
  display: grid;
  grid-template-rows: 0fr;
  opacity: 0;
  visibility: hidden;
  transition:
    grid-template-rows var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    opacity var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    visibility var(--dur-base, 220ms);
}

.recent-spoiler-body.expanded {
  grid-template-rows: 1fr;
  opacity: 1;
  visibility: visible;
}

.recent-spoiler-inner {
  overflow: hidden;
  min-height: 0;
}

.recent-spoiler-content {
  padding: 2px 16px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.04);
}

.recent-spoiler-footer {
  display: flex;
  justify-content: flex-end;
}

.clear-all-btn {
  background: var(--c-bg-3, #222222);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  color: var(--c-text-2, #b3b3b3);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  padding: 5px 12px;
  border-radius: var(--r-full, 9999px);
  box-shadow:
    2px 2px 5px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -1px -1px 3px var(--sh-light, rgba(255, 255, 255, 0.055));
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  font-family: inherit;
}

.clear-all-btn:hover {
  color: var(--c-text-1, #ffffff);
  background: var(--c-bg-4, #2a2a2a);
}

.clear-all-btn:active {
  transform: scale(0.96);
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 2px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
}

.recent-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 10px;
}

.recent-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: var(--c-bg-3, #222222);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  border-radius: var(--r-full, 9999px);
  padding: 6px 10px 6px 12px;
  cursor: pointer;
  box-shadow:
    3px 3px 6px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 4px var(--sh-light, rgba(255, 255, 255, 0.055));
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    box-shadow var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  user-select: none;
}

.recent-chip:hover {
  background: var(--c-bg-4, #2a2a2a);
  transform: translateY(-1px);
}

.recent-chip:active {
  transform: scale(0.97);
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 2px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
}

.chip-clock-icon {
  color: var(--c-text-3, #808080);
  flex-shrink: 0;
}

.chip-text {
  font-size: 13px;
  font-weight: 600;
  color: var(--c-text-1, #ffffff);
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chip-remove-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: none;
  background: var(--c-bg-2, #1a1a1a);
  color: var(--c-text-3, #808080);
  cursor: pointer;
  transition:
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  padding: 0;
  margin-left: 2px;
}

.chip-remove-btn:hover {
  background: var(--c-bg-0, #0d0d0d);
  color: var(--c-text-1, #ffffff);
}

/* 2. Source Cards */
.sources-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 10px;
}

@media (min-width: 560px) {
  .sources-grid {
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
  }
}

@media (min-width: 1440px) {
  .sources-grid {
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 12px;
  }
}

@container searchLanding (min-width: 440px) {
  .sources-grid {
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
  }
}

@container searchLanding (min-width: 860px) {
  .sources-grid {
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 12px;
  }
}

.source-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border-radius: var(--r-md, 12px);
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  box-shadow:
    5px 5px 12px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 6px var(--sh-light, rgba(255, 255, 255, 0.055));
  cursor: pointer;
  transition:
    transform var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background-color var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    box-shadow var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  position: relative;
  overflow: hidden;
  min-width: 0;
  user-select: none;
}

.source-card::before {
  content: '';
  position: absolute;
  inset: 0;
  opacity: 0;
  transition: opacity var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  pointer-events: none;
}

.sc-card::before {
  background: radial-gradient(circle at top left, rgba(255, 85, 0, 0.14), transparent 70%);
}

.ym-card::before {
  background: radial-gradient(circle at top left, rgba(255, 204, 0, 0.14), transparent 70%);
}

.sp-card::before {
  background: radial-gradient(circle at top left, rgba(29, 185, 84, 0.14), transparent 70%);
}

.yt-card::before {
  background: radial-gradient(circle at top left, rgba(255, 0, 0, 0.14), transparent 70%);
}

.lib-card::before {
  background: radial-gradient(circle at top left, rgba(99, 102, 241, 0.14), transparent 70%);
}

.source-card:hover {
  background: var(--c-bg-3, #222222);
  transform: translateY(-2px);
  box-shadow:
    7px 7px 16px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -3px -3px 8px var(--sh-light, rgba(255, 255, 255, 0.055));
}

.source-card:active {
  transform: scale(0.98);
  box-shadow:
    inset 3px 3px 7px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -2px -2px 4px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
}

.source-card:hover::before {
  opacity: 1;
}

.source-icon-wrap {
  position: relative;
  width: 40px;
  height: 40px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 2px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
  transition: transform var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.source-status-badge {
  position: absolute;
  bottom: -2px;
  right: -2px;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: var(--c-accent, #1db954);
  color: #0b0e14;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 2px solid var(--c-bg-1, #121212);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.45);
  z-index: 2;
}

.source-card:hover .source-icon-wrap {
  transform: scale(1.05);
}

.sc-icon-wrap {
  background: var(--c-bg-1, #121212);
  color: #ff5500;
  border: 1px solid rgba(255, 85, 0, 0.25);
}

.ym-icon-wrap {
  background: var(--c-bg-1, #121212);
  color: #ffcc00;
  border: 1px solid rgba(255, 204, 0, 0.28);
}

.sp-icon-wrap {
  background: var(--c-bg-1, #121212);
  color: var(--c-accent, #1db954);
  border: 1px solid rgba(29, 185, 84, 0.25);
}

.yt-icon-wrap {
  background: var(--c-bg-1, #121212);
  color: #ff3333;
  border: 1px solid rgba(255, 0, 0, 0.25);
}

.lib-icon-wrap {
  background: var(--c-bg-1, #121212);
  color: #818cf8;
  border: 1px solid rgba(99, 102, 241, 0.25);
}

.source-info {
  flex: 1;
  min-width: 0;
  overflow: hidden;
}

.source-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.source-name {
  font-size: 13.5px;
  font-weight: 700;
  color: var(--c-text-1, #ffffff);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

.source-connected-badge {
  display: inline-flex;
  align-items: center;
  font-size: 10px;
  font-weight: 700;
  color: var(--c-accent, #1db954);
  background: var(--c-bg-0, #0d0d0d);
  padding: 1px 6px;
  border-radius: 6px;
  border: var(--border-neu-glow, 1px solid rgba(29, 185, 84, 0.25));
  flex-shrink: 0;
  white-space: nowrap;
  line-height: 1.4;
}

.source-desc {
  font-size: 11px;
  line-height: 1.35;
  color: var(--c-text-2, #b3b3b3);
  margin: 2px 0 0;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  text-overflow: ellipsis;
}

.source-arrow {
  color: var(--c-text-3, #808080);
  transition:
    transform var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  flex-shrink: 0;
}

.source-card:hover .source-arrow {
  color: var(--c-text-1, #ffffff);
  transform: translateX(3px);
}

@container searchLanding (max-width: 680px) {
  .source-connected-badge {
    display: none !important;
  }
}

@media (max-width: 768px) {
  .source-connected-badge {
    display: none !important;
  }
}

@container searchLanding (min-width: 681px) {
  .source-status-badge {
    display: none;
  }
}

@container searchLanding (max-width: 520px) {
  .source-card {
    padding: 10px 12px;
    gap: 10px;
  }
  .source-icon-wrap {
    width: 36px;
    height: 36px;
  }
  .source-status-badge {
    width: 13px;
    height: 13px;
    bottom: -2px;
    right: -2px;
  }
  .source-arrow {
    display: none;
  }
}

/* 3. Tag Pills */
.tag-scope-mini {
  display: inline-flex;
  align-items: center;
  background: var(--c-bg-0, #0d0d0d);
  padding: 2px;
  border-radius: 16px;
  gap: 2px;
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 2px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
}

.scope-mini-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: transparent;
  border: none;
  color: var(--c-text-3, #808080);
  font-size: 11px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 14px;
  cursor: pointer;
  transition:
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    box-shadow var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  font-family: inherit;
  user-select: none;
}

.scope-mini-btn:hover:not(.active) {
  color: var(--c-text-1, #ffffff);
}

.scope-mini-btn.active {
  background: var(--c-bg-3, #222222);
  color: var(--c-accent, #1db954);
  box-shadow:
    2px 2px 5px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -1px -1px 2px var(--sh-light, rgba(255, 255, 255, 0.055));
  font-weight: 700;
}

.tag-pills-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.tag-pill-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 7px 12px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  box-shadow:
    3px 3px 7px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -2px -2px 4px var(--sh-light, rgba(255, 255, 255, 0.055));
  color: var(--c-text-2, #b3b3b3);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    box-shadow var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  font-family: inherit;
}

.tag-pill-btn:hover {
  background: var(--c-bg-3, #222222);
  color: var(--c-text-1, #ffffff);
  transform: translateY(-1px);
}

.tag-pill-btn:active {
  transform: scale(0.97);
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -1px -1px 2px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
}

.tag-hash {
  color: var(--c-accent, #1db954);
  font-weight: 700;
}

.tag-count-badge {
  font-size: 10px;
  font-variant-numeric: tabular-nums;
  background: var(--c-bg-0, #0d0d0d);
  padding: 1px 6px;
  border-radius: var(--r-full, 9999px);
  color: var(--c-text-3, #808080);
  margin-left: 2px;
}

/* 4. Search Hints Banner */
.search-hints-banner {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 16px;
  border-radius: var(--r-lg, 16px);
  background: var(--c-bg-1, #121212);
  border: var(--border-neu-inset, 1px solid rgba(0, 0, 0, 0.45));
  box-shadow:
    inset 3px 3px 8px var(--sh-inset-dark, rgba(0, 0, 0, 0.78)),
    inset -2px -2px 5px var(--sh-inset-light, rgba(255, 255, 255, 0.045));
}

.hint-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.hint-icon-box {
  width: 24px;
  height: 24px;
  border-radius: var(--r-sm, 8px);
  background: var(--c-bg-2, #1a1a1a);
  border: var(--border-neu, 1px solid rgba(255, 255, 255, 0.035));
  box-shadow:
    2px 2px 5px var(--sh-dark, rgba(0, 0, 0, 0.72)),
    -1px -1px 3px var(--sh-light, rgba(255, 255, 255, 0.055));
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-accent, #1db954);
  flex-shrink: 0;
  margin-top: 1px;
}

.hint-text {
  font-size: 12px;
  color: var(--c-text-2, #b3b3b3);
  line-height: 1.5;
}

.hint-code {
  background: var(--c-bg-0, #0d0d0d);
  padding: 1px 6px;
  border-radius: 4px;
  color: var(--c-accent, #1db954);
  font-family: var(--font-mono, monospace);
  font-size: 11px;
}

.text-white {
  color: var(--c-text-1, #ffffff);
  font-weight: 600;
}

@media (prefers-reduced-motion: reduce) {
  .search-landing-container,
  .recent-spoiler-trigger,
  .recent-chevron,
  .recent-spoiler-body,
  .clear-all-btn,
  .recent-chip,
  .chip-remove-btn,
  .source-card,
  .source-card::before,
  .source-icon-wrap,
  .source-arrow,
  .scope-mini-btn,
  .tag-pill-btn {
    transition: none;
    animation: none;
  }
}
</style>
