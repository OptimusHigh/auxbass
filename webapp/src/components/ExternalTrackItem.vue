<template>
  <div
    class="sc-track-item"
    :class="{ 'sp-item': variant === 'spotify', 'yt-item': variant === 'youtube', 'ym-item': variant === 'yandex' }"
    @click="$emit('play', item)"
  >
    <div class="sc-track-cover" :class="{ 'sp-cover': variant === 'spotify', 'yt-cover': variant === 'youtube', 'ym-cover': variant === 'yandex' }">
      <img
        v-if="item.cover_url && !coverError"
        :src="getCoverUrl(item.cover_url, CoverSize.SMALL)"
        alt=""
        loading="lazy"
        referrerpolicy="no-referrer"
        @error="coverError = true"
      />
      <Music v-else :size="20" class="sc-cover-placeholder" />
      <div v-if="isImporting" class="sc-track-loading">
        <div class="spinner small"></div>
      </div>
      <div v-else class="sc-track-play">
        <Play :size="14" fill="currentColor" />
      </div>
    </div>
    
    <div class="sc-track-info">
      <div class="sc-track-title" :title="item.title">{{ item.title }}</div>
      <div v-if="showBadges" class="sc-track-artist-row">
        <span class="sc-track-artist" :title="item.artist">{{ item.artist }}</span>
        <!-- Badges -->
        <div v-if="isInLibrary || item.in_library || item.in_channel || item.is_chunk || item.already_in_tg || item.is_drm_preview" class="sc-track-badges">
          <span v-if="isInLibrary || item.in_library" class="sc-badge-pill in-lib" title="Уже в вашей медиатеке">
            <Check :size="10" /> В медиатеке
          </span>
          <span v-if="item.in_channel" class="sc-badge-pill in-chan" title="Забэкаплен в Telegram-канал">
            <CloudDownload :size="10" /> В канале
          </span>
          <span v-else-if="item.is_drm_preview" class="sc-badge-pill in-drm" title="Защищён DRM (SoundCloud Go+) — будет найден альтернативный источник">
            🔒 Go+
          </span>
          <span v-else-if="item.is_chunk" class="sc-badge-pill in-chunk" title="Быстрое 30-секундное превью">
            ✂️ 30s превью
          </span>
          <span v-else-if="item.already_in_tg" class="sc-badge-pill in-tg" title="Уже есть на сервере Telegram">
            В базе TG
          </span>
        </div>
      </div>
      <div v-else class="sc-track-artist" :title="item.artist">{{ item.artist }}</div>
    </div>
    
    <div class="sc-track-actions">
      <span v-if="item.duration" class="sc-track-duration">{{ formatDuration(item.duration) }}</span>
      <div v-if="hasDuplicateState && !isDownloading && !isQueued" class="dup-action-wrap" @click.stop>
        <button
          class="sc-add-btn dup-trigger"
          :class="{
            'in-lib-btn': isInLibrary || item.in_library,
            'sp-add': variant === 'spotify',
            'yt-add': variant === 'youtube',
            'ym-add': variant === 'yandex',
          }"
          @click="toggleDupMenu"
          :title="isInLibrary || item.in_library ? 'Уже в медиатеке — выбрать действие' : 'Уже в базе TG — выбрать действие'"
        >
          <Check v-if="isInLibrary || item.in_library" :size="15" />
          <MoreVertical v-else :size="15" />
        </button>

        <div v-if="showDupMenu" class="dup-popover">
          <button
            v-if="!isInLibrary && !item.in_library && item.already_in_tg"
            class="dup-pop-item"
            @click="selectDupAction('reuse')"
          >
            Взять из базы
          </button>
          <button
            class="dup-pop-item"
            @click="selectDupAction('redownload')"
          >
            {{ isInLibrary || item.in_library ? 'Перекачать с заменой' : 'Перекачать заново' }}
          </button>
          <button
            v-if="isInLibrary || item.in_library"
            class="dup-pop-item"
            @click="selectDupAction('duplicate')"
          >
            Добавить ещё раз
          </button>
          <button
            class="dup-pop-item muted"
            @click="selectDupAction('skip')"
          >
            Ничего не делать
          </button>
        </div>
      </div>

      <button
        v-else
        class="sc-add-btn"
        :class="{
          'sp-add': variant === 'spotify',
          'yt-add': variant === 'youtube',
          'ym-add': variant === 'yandex',
          loading: isDownloading,
          queued: isQueued
        }"
        :disabled="isDownloading || isQueued"
        @click.stop="$emit('add', item)"
        :title="isDownloading ? 'Загружается...' : isQueued ? 'В очереди на добавление' : 'Добавить в медиатеку'"
      >
        <div v-if="isDownloading" class="spinner micro"></div>
        <Clock v-else-if="isQueued" :size="15" />
        <Plus v-else :size="15" />
      </button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { Music, Play, Check, CloudDownload, Clock, Plus, MoreVertical } from 'lucide-vue-next'
import { formatDuration, getCoverUrl, CoverSize } from '@/utils'

const props = defineProps({
  item: {
    type: Object,
    required: true
  },
  variant: {
    type: String,
    default: 'soundcloud', // 'soundcloud' | 'spotify' | 'youtube' | 'yandex'
  },
  showBadges: {
    type: Boolean,
    default: false
  },
  isImporting: {
    type: Boolean,
    default: false
  },
  isDownloading: {
    type: Boolean,
    default: false
  },
  isQueued: {
    type: Boolean,
    default: false
  },
  isInLibrary: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['play', 'add'])

const coverError = ref(false)
const showDupMenu = ref(false)

const hasDuplicateState = computed(() => {
  return Boolean(props.isInLibrary || props.item?.in_library || props.item?.already_in_tg)
})

const toggleDupMenu = () => {
  showDupMenu.value = !showDupMenu.value
}

const selectDupAction = (action) => {
  showDupMenu.value = false
  if (action === 'skip') return
  emit('add', { ...props.item, _duplicateAction: action })
}

const closeMenu = () => {
  showDupMenu.value = false
}

onMounted(() => {
  document.addEventListener('click', closeMenu)
})

onUnmounted(() => {
  document.removeEventListener('click', closeMenu)
})
</script>

<style scoped>
.sc-track-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 12px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid rgba(255, 255, 255, 0.05);
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.2, 0, 0, 1);
  user-select: none;
  min-width: 0;
}

.sc-track-item:hover {
  background: rgba(255, 85, 0, 0.08);
  border-color: rgba(255, 85, 0, 0.25);
}

.sc-track-item.sp-item:hover {
  background: rgba(29, 185, 84, 0.08);
  border-color: rgba(29, 185, 84, 0.25);
}

.sc-track-item.yt-item:hover {
  background: rgba(255, 0, 51, 0.08);
  border-color: rgba(255, 0, 51, 0.25);
}

.sc-track-item.ym-item:hover {
  background: rgba(255, 204, 0, 0.08);
  border-color: rgba(255, 204, 0, 0.28);
}

.sc-track-cover {
  position: relative;
  width: 44px;
  height: 44px;
  min-width: 44px;
  min-height: 44px;
  border-radius: 8px;
  overflow: hidden;
  background: var(--c-bg-3);
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-3);
}

.sc-track-cover.ym-cover {
  border: 1px solid rgba(255, 204, 0, 0.16);
}

.sc-track-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.sc-cover-placeholder {
  color: rgba(255, 255, 255, 0.35);
}

.sc-track-play {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 0.2s;
  color: #ff5500;
}

.sc-track-item.sp-item .sc-track-play {
  color: #1db954;
}

.sc-track-item.ym-item .sc-track-play {
  color: #ffdb4d;
}

.sc-track-item:hover .sc-track-play {
  opacity: 1;
}

.sc-track-loading {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.7);
  display: flex;
  align-items: center;
  justify-content: center;
}

.sc-track-loading .spinner {
  border-top-color: #ff5500;
}

.sp-item .sc-track-loading .spinner {
  border-top-color: #1db954;
}

.ym-item .sc-track-loading .spinner {
  border-top-color: #ffcc00;
}

.sc-track-info {
  flex: 1;
  min-width: 0;
}

.sc-track-title {
  font-size: 14px;
  font-weight: 600;
  color: #fff;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.3;
}

.sc-track-artist-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 2px;
  min-width: 0;
}

.sc-track-artist {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.55);
  margin-top: 2px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.3;
}

.sc-track-badges {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}

.sc-badge-pill {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 10px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 4px;
  letter-spacing: 0.2px;
  line-height: 1.4;
  white-space: nowrap;
}

.sc-badge-pill.in-lib {
  background: var(--c-accent-tint);
  color: var(--c-accent-light);
  border: 1px solid rgba(34, 197, 94, 0.3);
}

.sc-badge-pill.in-chan {
  background: rgba(34, 197, 94, 0.14);
  color: var(--c-accent);
  border: 1px solid rgba(34, 197, 94, 0.3);
}

.sc-badge-pill.in-chunk {
  background: rgba(234, 179, 8, 0.15);
  color: #facc15;
  border: 1px solid rgba(234, 179, 8, 0.3);
}

.sc-badge-pill.in-drm {
  background: rgba(239, 68, 68, 0.12);
  color: #f87171;
  border: 1px solid rgba(239, 68, 68, 0.3);
}

.sc-badge-pill.in-tg {
  background: rgba(255, 255, 255, 0.08);
  color: var(--c-text-3, rgba(255, 255, 255, 0.6));
  border: 1px solid rgba(255, 255, 255, 0.1);
}

.sc-track-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}

.sc-track-duration {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.4);
  font-variant-numeric: tabular-nums;
}

.sc-add-btn {
  background: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.1);
  color: #fff;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.2s ease;
  flex-shrink: 0;
  padding: 0;
}

.sc-add-btn:hover:not(:disabled) {
  background: rgba(255, 85, 0, 0.22);
  border-color: rgba(255, 85, 0, 0.45);
  color: #ff9466;
  transform: scale(1.05);
}

.sc-add-btn:disabled {
  opacity: 0.7;
  cursor: not-allowed;
}

.sc-add-btn.loading {
  background: rgba(255, 85, 0, 0.16);
  border-color: rgba(255, 85, 0, 0.38);
  cursor: wait;
}

.sc-add-btn.queued {
  background: var(--c-accent-tint);
  border-color: rgba(34, 197, 94, 0.35);
  color: var(--c-accent-light);
  cursor: default;
}

.sc-add-btn.sp-add:hover:not(:disabled) {
  background: var(--c-accent-tint);
  border-color: rgba(34, 197, 94, 0.45);
  color: var(--c-accent-light);
}

.sc-add-btn.sp-add.loading {
  background: rgba(34, 197, 94, 0.18);
  border-color: rgba(34, 197, 94, 0.45);
  cursor: wait;
}

.sc-add-btn.sp-add.queued {
  background: var(--c-accent-tint);
  border-color: rgba(34, 197, 94, 0.35);
  color: var(--c-accent-light);
  cursor: default;
}

.sc-add-btn.yt-add:hover:not(:disabled) {
  background: rgba(255, 0, 51, 0.2);
  border-color: rgba(255, 0, 51, 0.45);
  color: #ff7a8a;
}

.sc-add-btn.yt-add.loading {
  background: rgba(255, 0, 51, 0.16);
  border-color: rgba(255, 0, 51, 0.38);
  cursor: wait;
}

.sc-add-btn.yt-add.queued {
  background: var(--c-accent-tint);
  border-color: rgba(34, 197, 94, 0.35);
  color: var(--c-accent-light);
  cursor: default;
}

.sc-add-btn.ym-add:hover:not(:disabled) {
  background: rgba(255, 204, 0, 0.2);
  border-color: rgba(255, 204, 0, 0.45);
  color: #ffe066;
}

.sc-add-btn.ym-add.loading {
  background: rgba(255, 204, 0, 0.16);
  border-color: rgba(255, 204, 0, 0.38);
  color: #ffe066;
  cursor: wait;
}

.sc-add-btn.ym-add.queued {
  background: var(--c-accent-tint);
  border-color: rgba(34, 197, 94, 0.35);
  color: var(--c-accent-light);
  cursor: default;
}

.sc-add-btn .spinner {
  border-color: rgba(255, 255, 255, 0.2);
  border-top-color: #fff;
}

.sc-added-indicator {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-accent-light);
  flex-shrink: 0;
}

.spinner.micro {
  width: 14px;
  height: 14px;
  border-width: 1.5px;
}

.dup-action-wrap {
  position: relative;
}

.sc-add-btn.in-lib-btn {
  color: var(--c-accent-light);
  border-color: rgba(34, 197, 94, 0.35);
  background: var(--c-accent-tint);
}

.dup-popover {
  position: absolute;
  right: 0;
  bottom: calc(100% + 6px);
  min-width: 175px;
  padding: 6px;
  background: var(--c-bg-2, #1a1a1a);
  border: 1px solid rgba(255, 255, 255, 0.06);
  border-radius: var(--r-md, 12px);
  box-shadow: 6px 6px 14px rgba(0, 0, 0, 0.65), -2px -2px 6px rgba(255, 255, 255, 0.03);
  display: flex;
  flex-direction: column;
  gap: 2px;
  z-index: var(--z-contextmenu, 1100);
}

.dup-pop-item {
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  font-size: 0.78rem;
  font-weight: 500;
  color: var(--c-text-1, #ffffff);
  background: transparent;
  border: none;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.15s ease;
}

.dup-pop-item:hover {
  background: var(--c-bg-3, #222222);
}

.dup-pop-item.muted {
  color: var(--c-text-2, #b0b0b0);
}
</style>
