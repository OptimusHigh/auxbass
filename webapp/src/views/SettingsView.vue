<template>
  <div class="settings-view">
    <div class="settings-header">
      <h1>Настройки</h1>
    </div>

    <!-- Quick Category Tabs (Hick's Law) -->
    <div class="settings-tabs" role="tablist" aria-label="Категории настроек">
      <button
        v-for="group in groups"
        :key="group.id"
        type="button"
        role="tab"
        class="settings-tab-pill"
        :class="{ active: activeTab === group.id }"
        :aria-selected="activeTab === group.id"
        @click="selectQuickTab(group.id)"
      >
        <component :is="group.icon" :size="14" />
        <span>{{ group.label }}</span>
      </button>
    </div>

    <!-- Group 1: Подключения и канал -->
    <div class="settings-group" :class="{ expanded: expandedGroups.connections }">
      <button
        type="button"
        class="group-toggle"
        :aria-expanded="expandedGroups.connections"
        @click="toggleGroup('connections')"
      >
        <div class="group-toggle-left">
          <Link2 :size="16" class="group-icon" />
          <div class="group-titles">
            <span class="group-title">Подключения и канал</span>
            <span class="group-sub">Telegram-канал, SoundCloud, Яндекс Музыка, импорт Spotify</span>
          </div>
        </div>
        <div class="group-toggle-right">
          <span class="group-count">4</span>
          <ChevronDown :size="16" class="group-chevron" :class="{ rotated: expandedGroups.connections }" />
        </div>
      </button>
      <div v-show="expandedGroups.connections" class="group-body">
        <SettingsChannel />
        <SettingsSoundCloud />
        <SettingsYandex />
        <SettingsSpotify />
      </div>
    </div>

    <!-- Group 2: Воспроизведение и вид -->
    <div class="settings-group" :class="{ expanded: expandedGroups.playback }">
      <button
        type="button"
        class="group-toggle"
        :aria-expanded="expandedGroups.playback"
        @click="toggleGroup('playback')"
      >
        <div class="group-toggle-left">
          <Sliders :size="16" class="group-icon" />
          <div class="group-titles">
            <span class="group-title">Воспроизведение и вид</span>
            <span class="group-sub">Приватность, эквалайзер, плеер и оформление</span>
          </div>
        </div>
        <div class="group-toggle-right">
          <span class="group-count">3</span>
          <ChevronDown :size="16" class="group-chevron" :class="{ rotated: expandedGroups.playback }" />
        </div>
      </button>
      <div v-show="expandedGroups.playback" class="group-body">
        <SettingsPrivacy />
        <SettingsPlayback />
        <SettingsAppearance />
      </div>
    </div>

    <!-- Group 3: Инструменты библиотеки -->
    <div class="settings-group" :class="{ expanded: expandedGroups.tools }">
      <button
        type="button"
        class="group-toggle"
        :aria-expanded="expandedGroups.tools"
        @click="toggleGroup('tools')"
      >
        <div class="group-toggle-left">
          <Wrench :size="16" class="group-icon" />
          <div class="group-titles">
            <span class="group-title">Инструменты библиотеки</span>
            <span class="group-sub">Поиск дубликатов и аудит качества аудио</span>
          </div>
        </div>
        <div class="group-toggle-right">
          <span class="group-count">2</span>
          <ChevronDown :size="16" class="group-chevron" :class="{ rotated: expandedGroups.tools }" />
        </div>
      </button>
      <div v-show="expandedGroups.tools" class="group-body">
        <SettingsDuplicates />
        <SettingsAudioAudit />
      </div>
    </div>

    <!-- Group 4: О приложении -->
    <div class="settings-group" :class="{ expanded: expandedGroups.about }">
      <button
        type="button"
        class="group-toggle"
        :aria-expanded="expandedGroups.about"
        @click="toggleGroup('about')"
      >
        <div class="group-toggle-left">
          <Info :size="16" class="group-icon" />
          <div class="group-titles">
            <span class="group-title">О приложении</span>
            <span class="group-sub">Статистика, уведомления, кэш и версия</span>
          </div>
        </div>
        <div class="group-toggle-right">
          <span class="group-count">1</span>
          <ChevronDown :size="16" class="group-chevron" :class="{ rotated: expandedGroups.about }" />
        </div>
      </button>
      <div v-show="expandedGroups.about" class="group-body">
        <SettingsAbout />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useUIStore } from '@/stores/ui'
import { Link2, Sliders, Wrench, Info, ChevronDown } from 'lucide-vue-next'

import SettingsChannel from './settings/SettingsChannel.vue'
import SettingsSoundCloud from './settings/SettingsSoundCloud.vue'
import SettingsYandex from './settings/SettingsYandex.vue'
import SettingsSpotify from './settings/SettingsSpotify.vue'
import SettingsPrivacy from './settings/SettingsPrivacy.vue'
import SettingsPlayback from './settings/SettingsPlayback.vue'
import SettingsDuplicates from './settings/SettingsDuplicates.vue'
import SettingsAudioAudit from './settings/SettingsAudioAudit.vue'
import SettingsAppearance from './settings/SettingsAppearance.vue'
import SettingsAbout from './settings/SettingsAbout.vue'

const route = useRoute()
const uiStore = useUIStore()

const groups = [
  { id: 'connections', label: 'Подключения', icon: Link2 },
  { id: 'playback', label: 'Плеер и вид', icon: Sliders },
  { id: 'tools', label: 'Инструменты', icon: Wrench },
  { id: 'about', label: 'О приложении', icon: Info },
]

const SECTION_TO_GROUP = {
  channel: 'connections',
  soundcloud: 'connections',
  yandex: 'connections',
  import: 'connections',
  profile: 'playback',
  playback: 'playback',
  interface: 'playback',
  storage: 'playback',
  duplicates: 'tools',
  'audio-audit': 'tools',
  stats: 'about',
  notifications: 'about',
  cache: 'about',
  about: 'about',
}

const activeTab = ref('connections')
const expandedGroups = reactive({
  connections: true,
  playback: false,
  tools: false,
  about: false,
})

const selectQuickTab = (groupId) => {
  activeTab.value = groupId
  for (const key of Object.keys(expandedGroups)) {
    expandedGroups[key] = key === groupId
  }
  uiStore.setSettingsSection(groupId === 'connections' ? 'import' : 'settings')
}

const toggleGroup = (groupId) => {
  const next = !expandedGroups[groupId]
  expandedGroups[groupId] = next
  if (next) {
    activeTab.value = groupId
    uiStore.setSettingsSection(groupId === 'connections' ? 'import' : 'settings')
  }
}

const openGroupForTarget = (target) => {
  if (!target) return
  const groupId = SECTION_TO_GROUP[target]
  if (groupId) {
    activeTab.value = groupId
    expandedGroups[groupId] = true
  }
}

let detectedScrollContainer = null
let scrollTicking = false

const findScrollContainer = (el) => {
  let parent = el?.parentElement
  while (parent) {
    const style = window.getComputedStyle(parent)
    if (style.overflowY === 'auto' || style.overflowY === 'scroll') {
      return parent
    }
    parent = parent.parentElement
  }
  return window
}

const checkSectionFromHash = () => {
  const hash = route.hash ? route.hash.replace('#', '') : (route.query.section || '')
  if (hash) {
    openGroupForTarget(hash)
  }
  if (['profile', 'stats', 'notifications', 'interface', 'playback', 'storage', 'cache', 'about', 'duplicates', 'audio-audit'].includes(hash)) {
    uiStore.setSettingsSection('settings')
  } else if (['channel', 'soundcloud', 'yandex', 'import'].includes(hash)) {
    uiStore.setSettingsSection('import')
  }
}

const updateActiveSectionOnScroll = () => {
  const profileEl = document.getElementById('profile')
  if (!profileEl || !expandedGroups.playback) return

  if (!detectedScrollContainer) {
    detectedScrollContainer = findScrollContainer(profileEl)
  }

  const isWindow = detectedScrollContainer === window || !detectedScrollContainer
  const containerTop = isWindow ? 0 : detectedScrollContainer.getBoundingClientRect().top
  const containerHeight = isWindow ? window.innerHeight : detectedScrollContainer.clientHeight
  const currentScrollTop = isWindow 
    ? (window.scrollY || document.documentElement.scrollTop) 
    : detectedScrollContainer.scrollTop

  // If near the very top of the page, import/integrations section is always active
  if (currentScrollTop < 60) {
    uiStore.setSettingsSection('import')
    return
  }

  const profileRect = profileEl.getBoundingClientRect()
  const profileTopRelativeToContainer = profileRect.top - containerTop

  // Threshold: when profile section reaches the upper portion of the viewport (<= 220px from container top or 35% of container height)
  const threshold = Math.min(220, containerHeight * 0.35)

  if (profileTopRelativeToContainer <= threshold) {
    uiStore.setSettingsSection('settings')
  } else {
    uiStore.setSettingsSection('import')
  }
}

const onScroll = () => {
  if (!scrollTicking) {
    requestAnimationFrame(() => {
      updateActiveSectionOnScroll()
      scrollTicking = false
    })
    scrollTicking = true
  }
}

const handleResetState = (event) => {
  if (event.detail.route === '/settings') {
    selectQuickTab('connections')
    const container = detectedScrollContainer || findScrollContainer(document.querySelector('.settings-view'))
    if (container && container !== window) {
      container.scrollTo({ top: 0, behavior: 'smooth' })
    } else {
      window.scrollTo({ top: 0, behavior: 'smooth' })
    }
    uiStore.setSettingsSection('import')
  }
}

watch([() => route.hash, () => route.query.section], () => {
  checkSectionFromHash()
  const target = route.query.section || (route.hash ? route.hash.replace('#', '') : null)
  if (target) {
    nextTick(() => {
      const el = document.getElementById(target)
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' })
        if (target !== 'profile') {
          el.classList.add('section-highlight')
          setTimeout(() => el.classList.remove('section-highlight'), 2200)
        }
      }
    })
  } else {
    const container = detectedScrollContainer || findScrollContainer(document.querySelector('.settings-view'))
    if (container && container !== window) {
      container.scrollTo({ top: 0, behavior: 'smooth' })
    } else {
      window.scrollTo({ top: 0, behavior: 'smooth' })
    }
  }
  setTimeout(updateActiveSectionOnScroll, 300)
})

onMounted(() => {
  checkSectionFromHash()

  const scrollToTargetSection = () => {
    const target = route.query.section || (route.hash ? route.hash.replace('#', '') : null)
    if (target) {
      openGroupForTarget(target)
      setTimeout(() => {
        const el = document.getElementById(target)
        if (el) {
          el.scrollIntoView({ behavior: 'smooth', block: 'start' })
          if (target !== 'profile') {
            el.classList.add('section-highlight')
            setTimeout(() => el.classList.remove('section-highlight'), 2200)
          }
        }
      }, 150)
    } else {
      const container = detectedScrollContainer || findScrollContainer(document.querySelector('.settings-view'))
      if (container && container !== window) {
        container.scrollTo({ top: 0, behavior: 'instant' })
      } else {
        window.scrollTo({ top: 0, behavior: 'instant' })
      }
    }
  }

  scrollToTargetSection()
  window.addEventListener('reset-view-state', handleResetState)

  nextTick(() => {
    const targetEl = document.getElementById('profile') || document.querySelector('.settings-view')
    detectedScrollContainer = findScrollContainer(targetEl)
    if (detectedScrollContainer && detectedScrollContainer !== window) {
      detectedScrollContainer.addEventListener('scroll', onScroll, { passive: true })
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll, { passive: true })

    setTimeout(() => {
      updateActiveSectionOnScroll()
    }, 200)
  })
})

onUnmounted(() => {
  if (detectedScrollContainer && detectedScrollContainer !== window) {
    detectedScrollContainer.removeEventListener('scroll', onScroll)
  }
  window.removeEventListener('scroll', onScroll)
  window.removeEventListener('resize', onScroll)
  window.removeEventListener('reset-view-state', handleResetState)
})
</script>

<style scoped>
.settings-view {
  padding: var(--sp-6) var(--sp-4) var(--sp-12);
  max-width: 680px;
  margin: 0 auto;
  width: 100%;
  box-sizing: border-box;
}

.settings-header {
  margin-bottom: var(--sp-4);
}

.settings-header h1 {
  font-size: 26px;
  font-weight: 700;
  color: var(--c-text-1);
  letter-spacing: -0.5px;
  margin: 0;
  line-height: 1.2;
}

.settings-tabs {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  scrollbar-width: none;
  -webkit-overflow-scrolling: touch;
  padding: 4px 2px 12px;
  margin-bottom: var(--sp-3);
}

.settings-tabs::-webkit-scrollbar {
  display: none;
}

.settings-tab-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  min-height: 38px;
  border-radius: var(--r-full, 9999px);
  background: var(--c-bg-2, #1a1a1a);
  color: var(--c-text-2, #b0b0b0);
  border: 1px solid rgba(255, 255, 255, 0.04);
  box-shadow: 3px 3px 6px var(--sh-dark, rgba(0, 0, 0, 0.45)),
    -2px -2px 4px var(--sh-light, rgba(255, 255, 255, 0.02));
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  flex-shrink: 0;
  cursor: pointer;
  font-family: inherit;
  transition: transform var(--dur-instant, 80ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    box-shadow var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.settings-tab-pill:hover {
  background: var(--c-bg-3, #222222);
  color: var(--c-text-1, #ffffff);
}

.settings-tab-pill:active {
  transform: scale(0.96);
}

.settings-tab-pill.active {
  background: var(--c-bg-1, #121212);
  color: var(--c-accent, #1db954);
  border-color: rgba(29, 185, 84, 0.35);
  box-shadow: inset 2px 2px 5px var(--sh-inset-dark, rgba(0, 0, 0, 0.55)),
    inset -1px -1px 3px var(--sh-inset-light, rgba(255, 255, 255, 0.03)),
    0 0 12px var(--c-accent-glow, rgba(29, 185, 84, 0.3));
}

.settings-group {
  margin-bottom: var(--sp-4);
  border-radius: var(--r-lg, 16px);
  background: var(--c-bg-1, #121212);
  border: 1px solid rgba(255, 255, 255, 0.04);
  box-shadow: 4px 4px 10px var(--sh-dark, rgba(0, 0, 0, 0.45)),
    -2px -2px 6px var(--sh-light, rgba(255, 255, 255, 0.02));
  overflow: hidden;
  transition: border-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.settings-group.expanded {
  border-color: rgba(255, 255, 255, 0.07);
}

.group-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  background: var(--c-bg-2, #1a1a1a);
  border: none;
  color: var(--c-text-1, #ffffff);
  cursor: pointer;
  text-align: left;
  font-family: inherit;
  transition: background var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.group-toggle:hover {
  background: var(--c-bg-3, #222222);
}

.group-toggle:active {
  background: var(--c-bg-1, #121212);
}

.group-toggle-left {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.group-icon {
  color: var(--c-accent, #1db954);
  flex-shrink: 0;
}

.group-titles {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.group-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--c-text-1, #ffffff);
  line-height: 1.25;
}

.group-sub {
  font-size: 12px;
  color: var(--c-text-2, #b0b0b0);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.group-toggle-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.group-count {
  font-size: 11px;
  font-weight: 700;
  color: var(--c-text-2, #b0b0b0);
  background: var(--c-bg-1, #121212);
  padding: 2px 8px;
  border-radius: var(--r-full, 9999px);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.5)),
    inset -1px -1px 2px var(--sh-inset-light, rgba(255, 255, 255, 0.02));
}

.group-chevron {
  color: var(--c-text-2, #b0b0b0);
  transition: transform var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.group-chevron.rotated {
  transform: rotate(180deg);
  color: var(--c-accent, #1db954);
}

.group-body {
  padding: 14px 12px 4px;
}

@media (max-width: 540px) {
  .settings-view {
    padding: var(--sp-4) 12px 100px;
  }

  .group-body {
    padding: 12px 10px 2px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .settings-tab-pill,
  .settings-group,
  .group-toggle,
  .group-chevron {
    transition: none;
  }
}
</style>
