<template>
  <div class="settings-view">
    <div class="settings-header">
      <h1>Настройки</h1>
    </div>

    <!-- Group 1: Подключения и канал -->
    <div id="group-connections" class="settings-group" :class="{ expanded: expandedGroups.connections }">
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
          <span class="neu-count">4</span>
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
    <div id="group-playback" class="settings-group" :class="{ expanded: expandedGroups.playback }">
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
          <span class="neu-count">3</span>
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
    <div id="group-tools" class="settings-group" :class="{ expanded: expandedGroups.tools }">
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
          <span class="neu-count">2</span>
          <ChevronDown :size="16" class="group-chevron" :class="{ rotated: expandedGroups.tools }" />
        </div>
      </button>
      <div v-show="expandedGroups.tools" class="group-body">
        <SettingsDuplicates />
        <SettingsAudioAudit />
      </div>
    </div>

    <!-- Group 4: О приложении -->
    <div id="group-about" class="settings-group" :class="{ expanded: expandedGroups.about }">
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
          <span class="neu-count">1</span>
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
import { reactive, onMounted, onUnmounted, nextTick, watch } from 'vue'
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

const SECTION_TO_GROUP = {
  connections: 'connections',
  channel: 'connections',
  soundcloud: 'connections',
  yandex: 'connections',
  spotify: 'connections',
  import: 'connections',
  settings: 'playback',
  profile: 'playback',
  playback: 'playback',
  interface: 'playback',
  storage: 'playback',
  tools: 'tools',
  duplicates: 'tools',
  'audio-audit': 'tools',
  stats: 'about',
  notifications: 'about',
  cache: 'about',
  about: 'about',
}

const GROUP_TOP_TARGETS = new Set(['connections', 'import', 'playback', 'profile', 'settings', 'tools'])

const expandedGroups = reactive({
  connections: true,
  playback: false,
  tools: false,
  about: false,
})

const syncSidebarSection = () => {
  if (expandedGroups.connections && !expandedGroups.playback && !expandedGroups.tools && !expandedGroups.about) {
    uiStore.setSettingsSection('import')
    return
  }
  if (!expandedGroups.connections && (expandedGroups.playback || expandedGroups.tools || expandedGroups.about)) {
    uiStore.setSettingsSection('settings')
  }
}

const toggleGroup = (groupId) => {
  const next = !expandedGroups[groupId]
  expandedGroups[groupId] = next
  if (next) {
    uiStore.setSettingsSection(groupId === 'connections' ? 'import' : 'settings')
  } else {
    syncSidebarSection()
  }
}

const openGroupForTarget = (target, collapseOthers = true) => {
  if (!target) return
  const groupId = SECTION_TO_GROUP[target]
  if (!groupId) return

  if (collapseOthers) {
    for (const key of Object.keys(expandedGroups)) {
      expandedGroups[key] = key === groupId
    }
  } else {
    expandedGroups[groupId] = true
  }
  uiStore.setSettingsSection(groupId === 'connections' ? 'import' : 'settings')
}

const scrollToTargetElement = (target, behavior = 'smooth') => {
  const container = detectedScrollContainer || findScrollContainer(document.querySelector('.settings-view'))
  if (!target) {
    if (container && container !== window) {
      container.scrollTo({ top: 0, behavior })
    } else {
      window.scrollTo({ top: 0, behavior })
    }
    return
  }

  const groupId = SECTION_TO_GROUP[target]
  const resolvedId = GROUP_TOP_TARGETS.has(target) && groupId ? `group-${groupId}` : target
  const el = document.getElementById(resolvedId) || (groupId ? document.getElementById(`group-${groupId}`) : null)

  if (el) {
    el.scrollIntoView({ behavior, block: 'start' })
    if (!GROUP_TOP_TARGETS.has(target)) {
      el.classList.add('section-highlight')
      setTimeout(() => el.classList.remove('section-highlight'), 2200)
    }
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

const getCurrentTarget = () => {
  return route.query.section || (route.hash ? route.hash.replace('#', '') : '')
}

const checkSectionFromHash = () => {
  const target = getCurrentTarget()
  if (target) {
    openGroupForTarget(target, true)
  } else {
    syncSidebarSection()
  }
}

const updateActiveSectionOnScroll = () => {
  const hasOtherOpen = expandedGroups.playback || expandedGroups.tools || expandedGroups.about
  if (!expandedGroups.connections) {
    if (hasOtherOpen) uiStore.setSettingsSection('settings')
    return
  }
  if (!hasOtherOpen) {
    uiStore.setSettingsSection('import')
    return
  }

  const firstOtherEl =
    (expandedGroups.playback && document.getElementById('group-playback')) ||
    (expandedGroups.tools && document.getElementById('group-tools')) ||
    (expandedGroups.about && document.getElementById('group-about'))

  if (!firstOtherEl) return

  if (!detectedScrollContainer) {
    detectedScrollContainer = findScrollContainer(firstOtherEl)
  }

  const isWindow = detectedScrollContainer === window || !detectedScrollContainer
  const containerTop = isWindow ? 0 : detectedScrollContainer.getBoundingClientRect().top
  const containerHeight = isWindow ? window.innerHeight : detectedScrollContainer.clientHeight
  const threshold = Math.min(220, containerHeight * 0.35)
  const topRelativeToContainer = firstOtherEl.getBoundingClientRect().top - containerTop

  uiStore.setSettingsSection(topRelativeToContainer <= threshold ? 'settings' : 'import')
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

const handleOpenSectionEvent = (event) => {
  const target = event.detail?.target
  if (!target) return
  openGroupForTarget(target, true)
  nextTick(() => {
    scrollToTargetElement(target, 'smooth')
  })
}

const handleResetState = (event) => {
  if (event.detail.route === '/settings') {
    openGroupForTarget('connections', true)
    scrollToTargetElement('', 'smooth')
  }
}

watch([() => route.hash, () => route.query.section], () => {
  const target = getCurrentTarget()
  checkSectionFromHash()
  nextTick(() => {
    scrollToTargetElement(target, 'smooth')
  })
})

onMounted(() => {
  const target = getCurrentTarget()
  checkSectionFromHash()

  nextTick(() => {
    const viewEl = document.querySelector('.settings-view')
    detectedScrollContainer = findScrollContainer(viewEl)
    if (detectedScrollContainer && detectedScrollContainer !== window) {
      detectedScrollContainer.addEventListener('scroll', onScroll, { passive: true })
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll, { passive: true })

    if (target) {
      setTimeout(() => {
        scrollToTargetElement(target, 'smooth')
      }, 120)
    } else {
      scrollToTargetElement('', 'instant')
    }

    setTimeout(() => {
      updateActiveSectionOnScroll()
    }, 200)
  })

  window.addEventListener('reset-view-state', handleResetState)
  window.addEventListener('settings:open-section', handleOpenSectionEvent)
})

onUnmounted(() => {
  if (detectedScrollContainer && detectedScrollContainer !== window) {
    detectedScrollContainer.removeEventListener('scroll', onScroll)
  }
  window.removeEventListener('scroll', onScroll)
  window.removeEventListener('resize', onScroll)
  window.removeEventListener('reset-view-state', handleResetState)
  window.removeEventListener('settings:open-section', handleOpenSectionEvent)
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
  margin-bottom: var(--sp-5);
}

.settings-header h1 {
  font-size: 26px;
  font-weight: 700;
  color: var(--c-text-1);
  letter-spacing: -0.5px;
  margin: 0;
  line-height: 1.2;
}

.settings-group {
  scroll-margin-top: 16px;
  margin-bottom: var(--sp-4);
  border-radius: var(--r-lg, 16px);
  background: var(--c-bg-1, #121212);
  border: 1px solid rgba(255, 255, 255, 0.04);
  box-shadow: 4px 4px 10px var(--sh-dark, rgba(0, 0, 0, 0.45)),
    -2px -2px 6px var(--sh-light, rgba(255, 255, 255, 0.02));
  overflow: hidden;
  transition: border-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.settings-group :deep(.settings-section) {
  scroll-margin-top: 16px;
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
  .settings-group,
  .group-toggle,
  .group-chevron {
    transition: none;
  }
}
</style>
