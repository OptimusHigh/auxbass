<template>
  <div
    class="desktop-player"
    :class="{ playing: isPlaying }"
    @contextmenu.prevent="openMenu('track', track, 'player', $event)"
  >
    <!-- 4 Corner Chassis Screws -->
    <span class="chassis-screw screw-tl" aria-hidden="true"></span>
    <span class="chassis-screw screw-tr" aria-hidden="true"></span>
    <span class="chassis-screw screw-bl" aria-hidden="true"></span>
    <span class="chassis-screw screw-br" aria-hidden="true"></span>

    <!-- MODULE 1 (LEFT): Track Meta + Transport Deck (300px) -->
    <div class="deck-module deck-left">
      <!-- Compact Track Block -->
      <div class="deck-track-compact">
        <div class="deck-cover-wrap" @click="$emit('expand')" title="Развернуть плеер">
          <div class="deck-mini-cover" :style="coverStyle">
            <img
              v-if="track?.cover_url && !playerImageError"
              :src="getCoverUrl(track.cover_url, CoverSize.MEDIUM)"
              alt=""
              @error="playerImageError = true"
            />
            <span v-else class="deck-cover-initials">{{ coverInitials }}</span>
          </div>
          <button
            class="deck-panel-toggle"
            :class="{ active: uiStore.isNowPlayingSidebarVisible }"
            @click.stop="uiStore.toggleNowPlayingSidebar()"
            :title="uiStore.isNowPlayingSidebarVisible ? 'Скрыть панель «Сейчас играет» (Ctrl+J)' : 'Показать панель «Сейчас играет» (Ctrl+J)'"
            aria-label="Переключить панель Сейчас играет"
          >
            <PanelRight :size="12" />
          </button>
        </div>

        <div class="deck-track-text" @click="$emit('expand')" title="Развернуть плеер">
          <div class="deck-track-title">{{ getDisplayTitle(track) }}</div>
          <div class="deck-track-artist">{{ getDisplayArtist(track) }}</div>
        </div>
      </div>

      <!-- Transport Controls -->
      <div class="transport-block">
        <div class="transport-caption-row">
          <span class="module-caption">TRANSPORT</span>
        </div>

        <div class="transport-secondary-row">
          <div class="labeled-mini-key">
            <span class="mini-key-label">SHUFFLE</span>
            <button
              class="hw-btn hw-mini-btn"
              :class="{ active: shuffle }"
              @click="playerStore.toggleShuffle()"
              :title="shuffle ? 'Перемешивание: ВКЛ' : 'Перемешивание: ВЫКЛ'"
              aria-label="Перемешать"
            >
              <Shuffle :size="12" />
            </button>
          </div>

          <div class="labeled-mini-key">
            <span class="mini-key-label">REPEAT</span>
            <button
              class="hw-btn hw-mini-btn"
              :class="{ active: repeat !== 'none' }"
              @click="playerStore.toggleRepeat()"
              :title="repeatTitle"
              aria-label="Повтор"
            >
              <Repeat1 v-if="repeat === 'one'" :size="12" />
              <Repeat v-else :size="12" />
            </button>
          </div>
        </div>

        <div class="transport-primary-row">
          <button
            class="hw-btn hw-round-btn"
            @click="playerStore.prev()"
            title="Предыдущий трек"
            aria-label="Предыдущий трек"
          >
            <SkipBack :size="14" fill="currentColor" />
          </button>

          <div class="play-well">
            <button
              class="hw-play-circle"
              :class="{ active: isPlaying }"
              @click="playerStore.togglePlay()"
              :title="isPlaying ? 'Пауза (Space)' : 'Воспроизведение (Space)'"
              aria-label="Воспроизведение / Пауза"
            >
              <Pause v-if="isPlaying" :size="20" fill="currentColor" />
              <Play v-else :size="20" fill="currentColor" class="play-offset" />
            </button>
          </div>

          <button
            class="hw-btn hw-round-btn"
            @click="playerStore.next()"
            title="Следующий трек"
            aria-label="Следующий трек"
          >
            <SkipForward :size="14" fill="currentColor" />
          </button>
        </div>
      </div>
    </div>

    <!-- MODULE 2 (CENTER): Full-Height Recessed VFD Display (minmax(0, 1fr)) -->
    <div class="deck-module deck-center">
      <div class="vfd-frame">
        <div class="vfd-screen" @click.left="handleLcdClick">
          <div class="vfd-scanlines" aria-hidden="true"></div>
          <div class="vfd-glass-glare" aria-hidden="true"></div>

          <!-- Left: Top Marquee/Timer + High Symmetrical Waveform -->
          <div class="vfd-main">
            <div class="vfd-info-row">
              <span
                v-if="networkMonitor.hasIssues.value"
                class="vfd-net-icon"
                :class="{ pulse: networkMonitor.connectionState.value === 'reconnecting' }"
                :title="networkStatusTitle"
              >
                <WifiOff :size="12" />
              </span>

              <div class="vfd-marquee-viewport" ref="marqueeViewportRef">
                <div
                  class="vfd-marquee-track"
                  :class="{ scrolling: shouldMarquee && isPlaying }"
                  ref="marqueeTrackRef"
                >
                  <span class="vfd-readout-text">{{ vfdReadoutText }}</span>
                  <span
                    v-if="shouldMarquee && isPlaying"
                    class="vfd-readout-text vfd-marquee-clone"
                    aria-hidden="true"
                  >
                    {{ vfdReadoutText }}
                  </span>
                </div>
              </div>

              <div class="vfd-timer tabular-nums">
                <span>{{ formatTime(progress) }}</span>
                <span class="vfd-timer-sep">|</span>
                <span class="vfd-timer-total">{{ formatTime(duration) }}</span>
              </div>
            </div>

            <div
              class="waveform-container"
              ref="waveformContainer"
              @pointerdown.left.stop="startSeek"
              @pointermove="handleWaveformHover"
              @pointerleave="handleWaveformLeave"
              title="Перемотка трека"
            >
              <canvas ref="waveformCanvas" class="waveform-canvas"></canvas>
              <div
                v-if="hoverPercent !== null"
                class="waveform-hover-marker"
                :style="{ left: hoverPercent * 100 + '%' }"
              >
                <div class="waveform-hover-tip">{{ formatTime(hoverPercent * duration) }}</div>
              </div>
            </div>
          </div>

          <!-- Right inside VFD: Large Cassette Reels Bay (176px) -->
          <div class="vfd-cassette-bay" :class="{ spinning: isPlaying }" aria-hidden="true">
            <div class="cassette-tape-bridge top"></div>
            <div class="cassette-tape-bridge bottom"></div>
            <svg class="cassette-reel" viewBox="0 0 56 56">
              <circle cx="28" cy="28" r="25" class="reel-outer" />
              <circle cx="28" cy="28" r="18.5" class="reel-tape" />
              <circle cx="28" cy="28" r="12" class="reel-ring" />
              <circle cx="28" cy="28" r="7.5" class="reel-hub" />
              <path d="M28 15.5v5.5M17.2 34.2l4.8-2.8M38.8 34.2l-4.8-2.8" class="reel-spokes" />
              <circle cx="28" cy="28" r="2.6" class="reel-pin" />
            </svg>
            <svg class="cassette-reel" viewBox="0 0 56 56">
              <circle cx="28" cy="28" r="25" class="reel-outer" />
              <circle cx="28" cy="28" r="18.5" class="reel-tape" />
              <circle cx="28" cy="28" r="12" class="reel-ring" />
              <circle cx="28" cy="28" r="7.5" class="reel-hub" />
              <path d="M28 15.5v5.5M17.2 34.2l4.8-2.8M38.8 34.2l-4.8-2.8" class="reel-spokes" />
              <circle cx="28" cy="28" r="2.6" class="reel-pin" />
            </svg>
          </div>
        </div>
      </div>
    </div>

    <!-- MODULE 3 (RIGHT): Mixer (Volume + Stereo VU) & 2x2 DSP Grid (330px) -->
    <div class="deck-module deck-right">
      <!-- 1. Rotary Volume Knob with Radial Ticks -->
      <div class="volume-unit">
        <span class="module-caption">VOLUME</span>
        <div
          class="volume-knob"
          :class="{ adjusting: isAdjustingVolume }"
          @pointerdown.left="startVolumeAdjust"
          @wheel.prevent="handleVolumeWheel"
          :style="{ '--rotation': volumeRotation + 'deg' }"
          :title="`Громкость: ${Math.round(volume * 100)}% (колёсико или перетаскивание)`"
        >
          <svg class="volume-arc-svg" viewBox="0 0 92 92">
            <g class="volume-ticks">
              <line
                v-for="tick in volumeTicks"
                :key="tick.index"
                :x1="tick.x1"
                :y1="tick.y1"
                :x2="tick.x2"
                :y2="tick.y2"
                class="volume-tick"
                :class="{ lit: tick.lit }"
              />
            </g>
            <g class="volume-arc-group" transform="rotate(135 46 46)">
              <circle class="volume-arc-bg" cx="46" cy="46" r="35" fill="none" />
              <circle
                v-if="volume > 0.005"
                class="volume-arc-glow"
                cx="46"
                cy="46"
                r="35"
                fill="none"
                :stroke-dasharray="`${volumeArcLength} 219.91`"
              />
              <circle
                v-if="volume > 0.005"
                class="volume-arc-fill"
                cx="46"
                cy="46"
                r="35"
                fill="none"
                :stroke-dasharray="`${volumeArcLength} 219.91`"
              />
            </g>
          </svg>
          <div class="knob-outer">
            <div class="knob-inner">
              <div class="knob-indicator"></div>
            </div>
          </div>
        </div>
        <div class="vol-scale-row">
          <span class="vol-sign">−</span>
          <span class="vol-label">VOL</span>
          <span class="vol-sign">+</span>
        </div>
      </div>

      <!-- 2. Tall Stereo VU Meter with Center dB Scale -->
      <div class="vu-unit" title="Уровень выходного сигнала (VU Level)">
        <div class="vu-caption-row">
          <span class="module-caption">VU LEVEL</span>
        </div>
        <div class="vu-well">
          <canvas ref="vuCanvas" class="vu-canvas"></canvas>
          <div class="vu-db-scale" aria-hidden="true">
            <span v-for="mark in vuDbMarks" :key="mark">{{ mark }}</span>
          </div>
        </div>
        <div class="vu-footer">
          <span>dB</span>
          <span>dB</span>
        </div>
      </div>

      <!-- 3. 2x2 DSP & Utility Physical Button Matrix -->
      <div class="dsp-matrix" ref="eqGroupRef">
        <div class="dsp-cell">
          <span class="dsp-label">EQ</span>
          <button
            class="hw-btn hw-matrix-btn"
            :class="{ active: playerStore.enhancerEnabled }"
            @click="toggleEnhancer"
            @contextmenu.prevent.stop="showEqPopover = !showEqPopover"
            :title="`Эквалайзер (ЛКМ: ${playerStore.enhancerEnabled ? 'выкл' : 'вкл'}, ПКМ: Bass/Treble)`"
            aria-label="Эквалайзер"
          >
            <span class="hw-led-dot" :class="{ on: playerStore.enhancerEnabled }"></span>
          </button>
        </div>

        <div class="dsp-cell">
          <span class="dsp-label">COMP</span>
          <button
            class="hw-btn hw-matrix-btn"
            :class="{ active: isCompActive }"
            @click="toggleCompressor"
            :title="`Компрессор Auto Gain (${isCompActive ? 'включён' : 'выключен'})`"
            aria-label="Компрессор"
          >
            <span class="hw-led-dot" :class="{ on: isCompActive }"></span>
          </button>
        </div>

        <div class="dsp-cell">
          <button
            class="hw-btn hw-matrix-btn hw-icon-matrix"
            :class="{ muted: isMuted || volume === 0 }"
            @click="playerStore.toggleMute()"
            :title="isMuted ? 'Включить звук' : 'Выключить звук'"
            aria-label="Звук"
          >
            <VolumeX v-if="isMuted || volume === 0" :size="13" />
            <Volume2 v-else :size="13" />
          </button>
          <span class="dsp-label">MUTE</span>
        </div>

        <div class="dsp-cell">
          <button
            class="hw-btn hw-matrix-btn hw-icon-matrix"
            :class="{ active: isAudioSettingsActive }"
            @click="goToPlaybackSettings"
            title="Настройки звука и воспроизведения"
            aria-label="Настройки звука"
          >
            <Settings :size="13" />
          </button>
          <span class="dsp-label">SETTINGS</span>
        </div>

        <!-- Compact Bass / Treble Popover (opens on RMB on EQ) -->
        <div v-if="showEqPopover" class="eq-popover" @click.stop @contextmenu.stop>
          <div class="eq-popover-header">
            <span>ЭКВАЛАЙЗЕР</span>
            <button class="eq-popover-link" @click="goToPlaybackSettings" title="Все настройки звука">
              Настройки
            </button>
          </div>
          <div class="eq-slider-row">
            <div class="eq-slider-meta">
              <span>BASS</span>
              <span class="tabular-nums">{{ formatDb(playerStore.bassGain) }}</span>
            </div>
            <input
              type="range"
              min="-10"
              max="10"
              step="1"
              v-model.number="playerStore.bassGain"
              @input="ensureEnhancerOn"
              class="eq-range"
            />
          </div>
          <div class="eq-slider-row">
            <div class="eq-slider-meta">
              <span>TREBLE</span>
              <span class="tabular-nums">{{ formatDb(playerStore.trebleGain) }}</span>
            </div>
            <input
              type="range"
              min="-10"
              max="10"
              step="1"
              v-model.number="playerStore.trebleGain"
              @input="ensureEnhancerOn"
              class="eq-range"
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { usePlayerStore } from '@/stores/player'
import { useUIStore } from '@/stores/ui'
import { useContextMenu } from '@/composables/useContextMenu'
import { getCoverUrl, CoverSize, getDisplayTitle, getDisplayArtist } from '@/utils'
import {
  Play,
  Pause,
  Volume2,
  VolumeX,
  SkipBack,
  SkipForward,
  Shuffle,
  Repeat,
  Repeat1,
  PanelRight,
  Settings,
  WifiOff,
} from 'lucide-vue-next'
import { useNetworkMonitor } from '@/composables/useNetworkMonitor'
import { getAudioAnalyser } from '@/stores/playerEnhancer'

const emit = defineEmits(['expand'])

const route = useRoute()
const router = useRouter()
const playerStore = usePlayerStore()
const uiStore = useUIStore()
const { openMenu } = useContextMenu()
const networkMonitor = useNetworkMonitor()

// Store computeds
const track = computed(() => playerStore.currentTrack)
const isPlaying = computed(() => playerStore.isPlaying)
const progress = computed(() => playerStore.progress)
const duration = computed(() => playerStore.duration)
const volume = computed(() => playerStore.volume)
const isMuted = computed(() => playerStore.isMuted)
const shuffle = computed(() => playerStore.shuffle)
const repeat = computed(() => playerStore.repeat)

const repeatTitle = computed(() => {
  if (repeat.value === 'one') return 'Повтор одного трека'
  if (repeat.value === 'all') return 'Повтор всех треков'
  return 'Повтор выключен'
})

const networkStatusTitle = computed(() => {
  if (networkMonitor.connectionState.value === 'offline') return 'Нет сети'
  if (networkMonitor.connectionState.value === 'reconnecting') return 'Восстановление соединения...'
  return 'Медленная сеть'
})

// VFD readout text: ALBUM • ARTIST - TRACK
const vfdReadoutText = computed(() => {
  const t = track.value
  if (!t) return 'TG PLAYER • ГОТОВ К ВОСПРОИЗВЕДЕНИЮ'
  const title = (getDisplayTitle(t) || 'Без названия').toUpperCase()
  const artist = (getDisplayArtist(t) || '').toUpperCase()
  const album = (t.album?.name || t.album_name || '').trim().toUpperCase()
  const artistTrack = artist ? `${artist} - ${title}` : title
  return album ? `${album} • ${artistTrack}` : artistTrack
})

// Marquee overflow detection
const marqueeViewportRef = ref(null)
const marqueeTrackRef = ref(null)
const shouldMarquee = ref(false)

const checkMarqueeOverflow = () => {
  const vp = marqueeViewportRef.value
  const tr = marqueeTrackRef.value
  if (!vp || !tr) {
    shouldMarquee.value = false
    return
  }
  const firstSpan = tr.querySelector('.vfd-readout-text')
  const textW = firstSpan ? firstSpan.scrollWidth : tr.scrollWidth
  shouldMarquee.value = textW > vp.clientWidth + 4
}

// DSP Controls (EQ & COMP)
const showEqPopover = ref(false)
const eqGroupRef = ref(null)

const isCompActive = computed(() => Boolean(playerStore.enhancerEnabled && playerStore.autoGain))

const toggleEnhancer = () => {
  playerStore.enhancerEnabled = !playerStore.enhancerEnabled
}

const toggleCompressor = () => {
  if (isCompActive.value) {
    playerStore.autoGain = false
  } else {
    if (!playerStore.enhancerEnabled) {
      playerStore.enhancerEnabled = true
    }
    playerStore.autoGain = true
  }
}

const ensureEnhancerOn = () => {
  if (!playerStore.enhancerEnabled) {
    playerStore.enhancerEnabled = true
  }
}

const formatDb = (val) => {
  const n = Number(val) || 0
  return n > 0 ? `+${n} dB` : `${n} dB`
}

const isAudioSettingsActive = computed(() => route.path === '/settings')

const goToPlaybackSettings = () => {
  showEqPopover.value = false
  if (route.path === '/settings') {
    window.dispatchEvent(new CustomEvent('settings:open-section', { detail: { target: 'playback' } }))
  } else {
    router.push('/settings#playback')
  }
}

const handleDocumentClick = (e) => {
  if (showEqPopover.value && eqGroupRef.value && !eqGroupRef.value.contains(e.target)) {
    showEqPopover.value = false
  }
}

const handleLcdClick = (e) => {
  if (e.button !== 0) return
  if (isSeeking.value || e.target.closest('.waveform-container')) return
  emit('expand')
}

// Volume knob (r=35 => C=219.91 => 270deg arc = 164.93) + 19 radial tick marks
const isAdjustingVolume = ref(false)
let activeVolumePointerId = null
let activeVolumeTarget = null
const startY = ref(0)
const startVolume = ref(0)

const volumeRotation = computed(() => -135 + volume.value * 270)

const volumeArcLength = computed(() => {
  const v = Math.max(0, Math.min(1, Number(volume.value) || 0))
  return (v * 164.93).toFixed(2)
})

const TICK_COUNT = 19
const volumeTicks = computed(() => {
  const v = Math.max(0, Math.min(1, Number(volume.value) || 0))
  const cx = 46
  const cy = 46
  const rInner = 39.5
  const rOuter = 43.5
  const ticks = []
  for (let i = 0; i < TICK_COUNT; i++) {
    const ratio = i / (TICK_COUNT - 1)
    const angleDeg = -225 + ratio * 270
    const rad = (angleDeg * Math.PI) / 180
    ticks.push({
      index: i,
      x1: (cx + Math.cos(rad) * rInner).toFixed(2),
      y1: (cy + Math.sin(rad) * rInner).toFixed(2),
      x2: (cx + Math.cos(rad) * rOuter).toFixed(2),
      y2: (cy + Math.sin(rad) * rOuter).toFixed(2),
      lit: v > 0.005 && ratio <= v + 0.015,
    })
  }
  return ticks
})

const startVolumeAdjust = (e) => {
  if (e.button !== 0) return
  e.preventDefault()
  isAdjustingVolume.value = true
  activeVolumePointerId = e.pointerId
  activeVolumeTarget = e.currentTarget
  startY.value = e.clientY
  startVolume.value = volume.value
  try {
    activeVolumeTarget.setPointerCapture(e.pointerId)
  } catch (_) {}
  window.addEventListener('pointermove', onVolumeMove)
  window.addEventListener('pointerup', stopVolumeAdjust)
  window.addEventListener('pointercancel', stopVolumeAdjust)
}

const onVolumeMove = (e) => {
  if (!isAdjustingVolume.value) return
  if (activeVolumePointerId !== null && e.pointerId !== activeVolumePointerId) return
  const delta = (startY.value - e.clientY) / 110
  playerStore.setVolume(Math.max(0, Math.min(1, startVolume.value + delta)))
}

const stopVolumeAdjust = (e) => {
  if (!isAdjustingVolume.value) return
  if (e && activeVolumePointerId !== null && e.pointerId !== activeVolumePointerId) return
  isAdjustingVolume.value = false
  if (activeVolumeTarget && activeVolumePointerId !== null) {
    try {
      activeVolumeTarget.releasePointerCapture(activeVolumePointerId)
    } catch (_) {}
  }
  activeVolumePointerId = null
  activeVolumeTarget = null
  window.removeEventListener('pointermove', onVolumeMove)
  window.removeEventListener('pointerup', stopVolumeAdjust)
  window.removeEventListener('pointercancel', stopVolumeAdjust)
}

const handleVolumeWheel = (e) => {
  const step = e.shiftKey ? 0.01 : 0.05
  const delta = e.deltaY > 0 ? -step : step
  playerStore.setVolume(Math.max(0, Math.min(1, volume.value + delta)))
}

// Deterministic hash-based waveform peak generator (zero traffic)
const peaksCache = new Map()
const getWaveformPeaks = (trackId, title, count = 110) => {
  const cacheKey = `${trackId || title || 'default'}_${count}`
  if (peaksCache.has(cacheKey)) return peaksCache.get(cacheKey)

  const seedStr = `${trackId || ''}_${title || 'tg_player'}`
  let seed = 0
  for (let i = 0; i < seedStr.length; i++) {
    seed = (seed * 31 + seedStr.charCodeAt(i)) >>> 0
  }

  let state = seed || 123456789
  const rng = () => {
    state ^= state << 13
    state ^= state >>> 17
    state ^= state << 5
    return ((state >>> 0) % 10000) / 10000
  }

  const peaks = []
  const freq1 = 2 + (seed % 4)
  const freq2 = 5 + ((seed >> 2) % 6)
  const freq3 = 11 + ((seed >> 4) % 8)

  for (let i = 0; i < count; i++) {
    const t = i / count
    let envelope = 1
    if (t < 0.08) envelope = 0.35 + 0.65 * (t / 0.08)
    else if (t > 0.92) envelope = 0.35 + 0.65 * ((1 - t) / 0.08)

    const wave =
      0.35 * Math.sin(t * Math.PI * freq1) +
      0.25 * Math.sin(t * Math.PI * freq2 + 1.2) +
      0.15 * Math.sin(t * Math.PI * freq3 + 2.4)

    const jitter = (rng() - 0.5) * 0.24
    const val = Math.max(0.14, Math.min(0.98, (0.55 + wave * 0.36 + jitter) * envelope))
    peaks.push(val)
  }

  peaksCache.set(cacheKey, peaks)
  return peaks
}

// Symmetrical Green VFD Waveform Canvas
const waveformCanvas = ref(null)
const waveformContainer = ref(null)
const hoverPercent = ref(null)
const isSeeking = ref(false)
let activeSeekPointerId = null
let activeSeekTarget = null

const drawWaveform = () => {
  const canvas = waveformCanvas.value
  const container = waveformContainer.value
  if (!canvas || !container) return

  const rect = container.getBoundingClientRect()
  if (rect.width <= 0 || rect.height <= 0) return

  const dpr = window.devicePixelRatio || 1
  const targetW = Math.round(rect.width * dpr)
  const targetH = Math.round(rect.height * dpr)
  if (canvas.width !== targetW || canvas.height !== targetH) {
    canvas.width = targetW
    canvas.height = targetH
  }

  const ctx = canvas.getContext('2d')
  ctx.save()
  ctx.scale(dpr, dpr)

  const w = rect.width
  const h = rect.height
  ctx.clearRect(0, 0, w, h)

  const barWidth = 2.5
  const barGap = 1.5
  const step = barWidth + barGap
  const numBars = Math.floor(w / step)
  if (numBars <= 0) {
    ctx.restore()
    return
  }

  const peaks = getWaveformPeaks(track.value?.id, track.value?.title, numBars)
  const currentP = Math.max(0, Math.min(1, progress.value / (duration.value || 1)))
  const hoverP = hoverPercent.value
  const centerY = h / 2
  const maxHalfH = Math.max(4, h / 2 - 4)

  for (let i = 0; i < numBars; i++) {
    const x = i * step
    const barProgress = (x + barWidth / 2) / w
    const halfH = Math.max(2.5, peaks[i] * maxHalfH)
    const top = centerY - halfH
    const totalH = halfH * 2
    const isPlayed = barProgress <= currentP
    const isHovered = hoverP !== null && barProgress <= hoverP

    if (isPlayed) {
      const grad = ctx.createLinearGradient(0, top, 0, top + totalH)
      grad.addColorStop(0, '#4ADE80')
      grad.addColorStop(0.5, '#00E676')
      grad.addColorStop(1, '#4ADE80')
      ctx.fillStyle = grad
      ctx.shadowColor = 'rgba(0, 230, 118, 0.5)'
      ctx.shadowBlur = 4
    } else if (isHovered) {
      ctx.fillStyle = 'rgba(34, 197, 94, 0.6)'
      ctx.shadowBlur = 0
    } else {
      ctx.fillStyle = 'rgba(34, 197, 94, 0.28)'
      ctx.shadowBlur = 0
    }

    ctx.beginPath()
    if (ctx.roundRect) ctx.roundRect(x, top, barWidth, totalH, 1.2)
    else ctx.rect(x, top, barWidth, totalH)
    ctx.fill()
  }

  // Central baseline + bright glowing playhead dot
  ctx.shadowBlur = 0
  ctx.fillStyle = 'rgba(34, 197, 94, 0.22)'
  ctx.fillRect(0, centerY - 0.5, w, 1)

  const playheadX = Math.max(3, Math.min(w - 3, w * currentP))
  ctx.fillStyle = '#00E676'
  ctx.fillRect(0, centerY - 0.75, playheadX, 1.5)

  ctx.beginPath()
  ctx.arc(playheadX, centerY, 3, 0, Math.PI * 2)
  ctx.fillStyle = '#A7F3D0'
  ctx.shadowColor = '#00E676'
  ctx.shadowBlur = 8
  ctx.fill()

  ctx.restore()
}

const calcSeekPercent = (clientX) => {
  const container = waveformContainer.value
  if (!container) return 0
  const rect = container.getBoundingClientRect()
  if (rect.width <= 0) return 0
  return Math.max(0, Math.min(1, (clientX - rect.left) / rect.width))
}

const handleWaveformHover = (e) => {
  if (isSeeking.value) return
  hoverPercent.value = calcSeekPercent(e.clientX)
  drawWaveform()
}

const handleWaveformLeave = () => {
  if (isSeeking.value) return
  hoverPercent.value = null
  drawWaveform()
}

const startSeek = (e) => {
  if (e.button !== 0 || !duration.value) return
  e.preventDefault()
  isSeeking.value = true
  activeSeekPointerId = e.pointerId
  activeSeekTarget = e.currentTarget
  try {
    activeSeekTarget.setPointerCapture(e.pointerId)
  } catch (_) {}
  handleProgressSeek(e)
  window.addEventListener('pointermove', onSeekMove)
  window.addEventListener('pointerup', stopSeek)
  window.addEventListener('pointercancel', stopSeek)
}

const handleProgressSeek = (e) => {
  if (!duration.value) return
  const percent = calcSeekPercent(e.clientX)
  hoverPercent.value = percent
  playerStore.seek(percent * duration.value)
  drawWaveform()
}

const onSeekMove = (e) => {
  if (!isSeeking.value) return
  if (activeSeekPointerId !== null && e.pointerId !== activeSeekPointerId) return
  handleProgressSeek(e)
}

const stopSeek = (e) => {
  if (!isSeeking.value) return
  if (e && activeSeekPointerId !== null && e.pointerId !== activeSeekPointerId) return
  isSeeking.value = false
  hoverPercent.value = null
  if (activeSeekTarget && activeSeekPointerId !== null) {
    try {
      activeSeekTarget.releasePointerCapture(activeSeekPointerId)
    } catch (_) {}
  }
  activeSeekPointerId = null
  activeSeekTarget = null
  window.removeEventListener('pointermove', onSeekMove)
  window.removeEventListener('pointerup', stopSeek)
  window.removeEventListener('pointercancel', stopSeek)
  drawWaveform()
}

// 2-Column Stereo VU Meter with Center dB Scale
const vuDbMarks = ['+3', '0', '-3', '-6', '-10', '-15', '-20', '-40']
const vuCanvas = ref(null)
let vuAnimationId = null
let isVuLoopRunning = false
const freqBuffer = new Uint8Array(32)
const NUM_VU_COLS = 2
const levels = new Float32Array(NUM_VU_COLS)
const peakHolds = new Float32Array(NUM_VU_COLS)
const peakTimers = new Int16Array(NUM_VU_COLS)

const getVuStereoTargets = () => {
  if (!isPlaying.value) return [0, 0]

  const analyser = getAudioAnalyser()
  let hasRealAudio = false
  if (analyser) {
    try {
      analyser.getByteFrequencyData(freqBuffer)
      let sum = 0
      for (let i = 0; i < freqBuffer.length; i++) sum += freqBuffer[i]
      if (sum > 20) hasRealAudio = true
    } catch (_) {
      hasRealAudio = false
    }
  }

  if (hasRealAudio) {
    let leftSum = 0
    let rightSum = 0
    for (let i = 0; i < 12; i++) {
      leftSum += freqBuffer[i * 2] || 0
      rightSum += freqBuffer[i * 2 + 1] || 0
    }
    const norm = 12 * 255
    return [
      Math.min(1, (leftSum / norm) * 1.65),
      Math.min(1, (rightSum / norm) * 1.65),
    ]
  }

  // Fallback smooth stereo rhythm animation when CORS restricts WebAudio analyser
  const now = performance.now() / 1000
  const beat = (now * 2.15) % 1
  const kick = Math.pow(Math.max(0, 1 - beat * 2.0), 2.2)
  const snare = Math.pow(Math.max(0, 1 - ((beat + 0.5) % 1) * 2.4), 2)
  return [
    Math.max(0.16, Math.min(0.95, 0.36 + kick * 0.52 + Math.sin(now * 5.2) * 0.11)),
    Math.max(0.16, Math.min(0.95, 0.34 + kick * 0.44 + snare * 0.24 + Math.cos(now * 6.4) * 0.12)),
  ]
}

const drawVuMeter = () => {
  const canvas = vuCanvas.value
  if (!canvas) return
  const rect = canvas.getBoundingClientRect()
  if (rect.width <= 0 || rect.height <= 0) return

  const dpr = window.devicePixelRatio || 1
  const w = Math.floor(rect.width)
  const h = Math.floor(rect.height)
  if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
    canvas.width = w * dpr
    canvas.height = h * dpr
  }

  const ctx = canvas.getContext('2d')
  ctx.save()
  ctx.scale(dpr, dpr)
  ctx.clearRect(0, 0, w, h)

  const targets = getVuStereoTargets()
  const numSegs = 14
  const gapY = 2
  const segH = Math.max(2, (h - gapY * (numSegs - 1)) / numSegs)
  const colW = w >= 48 ? 10 : Math.max(7, Math.floor((w - 8) / 2))
  const colXs = [0, w - colW]

  for (let c = 0; c < NUM_VU_COLS; c++) {
    const t = targets[c]
    levels[c] = t > levels[c] ? levels[c] + (t - levels[c]) * 0.55 : levels[c] * 0.8

    if (levels[c] >= peakHolds[c]) {
      peakHolds[c] = levels[c]
      peakTimers[c] = 16
    } else if (peakTimers[c] > 0) {
      peakTimers[c]--
    } else {
      peakHolds[c] = Math.max(0, peakHolds[c] - 0.04)
    }

    const x = colXs[c]
    const activeCount = Math.round(levels[c] * numSegs)
    const peakIdx = Math.min(numSegs - 1, Math.floor(peakHolds[c] * numSegs))

    for (let s = 0; s < numSegs; s++) {
      const y = h - (s + 1) * segH - s * gapY
      const isLit = s < activeCount
      const isPeak = isPlaying.value && s === peakIdx && peakHolds[c] > 0.15 && peakIdx >= activeCount
      const isHotZone = s >= numSegs - 2

      if (isPeak) {
        ctx.fillStyle = isHotZone ? '#FDE047' : '#86EFAC'
        ctx.shadowColor = isHotZone ? 'rgba(250, 204, 21, 0.8)' : 'rgba(0, 230, 118, 0.75)'
        ctx.shadowBlur = 4
      } else if (isLit) {
        if (isHotZone) {
          ctx.fillStyle = s === numSegs - 1 ? '#FACC15' : '#A3E635'
          ctx.shadowColor = 'rgba(250, 204, 21, 0.45)'
        } else {
          ctx.fillStyle = s >= 7 ? '#00E676' : '#22C55E'
          ctx.shadowColor = 'rgba(34, 197, 94, 0.35)'
        }
        ctx.shadowBlur = 2
      } else {
        ctx.fillStyle = isHotZone ? 'rgba(163, 230, 53, 0.11)' : 'rgba(34, 197, 94, 0.11)'
        ctx.shadowBlur = 0
      }

      ctx.beginPath()
      if (ctx.roundRect) ctx.roundRect(x, y, colW, segH, 1)
      else ctx.rect(x, y, colW, segH)
      ctx.fill()
    }
  }

  ctx.restore()
}

const startVuLoop = () => {
  if (isVuLoopRunning) return
  isVuLoopRunning = true
  let lastTime = 0
  const interval = 1000 / 35

  const frame = (ts) => {
    if (!isVuLoopRunning) return
    if (ts - lastTime >= interval) {
      lastTime = ts
      drawVuMeter()
    }
    if (isPlaying.value) {
      vuAnimationId = requestAnimationFrame(frame)
    } else {
      isVuLoopRunning = false
      levels.fill(0)
      peakHolds.fill(0)
      drawVuMeter()
    }
  }

  vuAnimationId = requestAnimationFrame(frame)
}

const stopVuLoop = () => {
  isVuLoopRunning = false
  if (vuAnimationId) {
    cancelAnimationFrame(vuAnimationId)
    vuAnimationId = null
  }
  levels.fill(0)
  peakHolds.fill(0)
  drawVuMeter()
}

// Cover fallback
const playerImageError = ref(false)
watch(
  () => track.value?.id || track.value?.cover_url,
  () => {
    playerImageError.value = false
  }
)

const coverStyle = computed(() => {
  if (track.value?.cover_url && !playerImageError.value) return {}
  const str = track.value?.title || 'M'
  let hash = 0
  for (let i = 0; i < str.length; i++) {
    hash = str.charCodeAt(i) + ((hash << 5) - hash)
  }
  const hue = Math.abs(hash % 360)
  return {
    background: `linear-gradient(135deg, hsl(${hue}, 40%, 24%) 0%, hsl(${(hue + 30) % 360}, 35%, 16%) 100%)`,
  }
})

const coverInitials = computed(() => {
  const title = track.value?.title || 'M'
  return title.substring(0, 2).toUpperCase()
})

const formatTime = (seconds) => {
  if (!seconds || isNaN(seconds)) return '0:00'
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

watch(isPlaying, (playing) => {
  if (playing) startVuLoop()
  else stopVuLoop()
})

watch(
  () => playerStore.progress,
  () => {
    if (!isSeeking.value) drawWaveform()
  }
)

watch([track, duration, vfdReadoutText], () => {
  nextTick(() => {
    drawWaveform()
    checkMarqueeOverflow()
  })
})

const handleResize = () => {
  drawWaveform()
  drawVuMeter()
  checkMarqueeOverflow()
}

let waveformResizeObserver = null

onMounted(() => {
  nextTick(() => {
    drawWaveform()
    drawVuMeter()
    checkMarqueeOverflow()

    if (isPlaying.value) startVuLoop()

    if (waveformContainer.value && typeof ResizeObserver !== 'undefined') {
      waveformResizeObserver = new ResizeObserver(() => {
        drawWaveform()
        drawVuMeter()
        checkMarqueeOverflow()
      })
      waveformResizeObserver.observe(waveformContainer.value)
    }
  })

  window.addEventListener('resize', handleResize)
  document.addEventListener('click', handleDocumentClick)
})

onUnmounted(() => {
  stopVuLoop()
  if (waveformResizeObserver) {
    waveformResizeObserver.disconnect()
    waveformResizeObserver = null
  }
  window.removeEventListener('resize', handleResize)
  document.removeEventListener('click', handleDocumentClick)
  window.removeEventListener('pointermove', onVolumeMove)
  window.removeEventListener('pointerup', stopVolumeAdjust)
  window.removeEventListener('pointercancel', stopVolumeAdjust)
  window.removeEventListener('pointermove', onSeekMove)
  window.removeEventListener('pointerup', stopSeek)
  window.removeEventListener('pointercancel', stopSeek)
})
</script>

<style scoped>
/* ═══════════════════════════════════════════════════════════════════════════
   DARK BRUSHED GUNMETAL HI-FI HARDWARE DECK (3-Module Metal Chassis)
   ═══════════════════════════════════════════════════════════════════════════ */
.desktop-player {
  height: var(--desktop-player-height, 124px);
  background: linear-gradient(180deg, #252A27 0%, #191D1B 48%, #131614 100%);
  border-top: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.06),
    inset 0 -8px 16px rgba(0, 0, 0, 0.45),
    0 -8px 24px rgba(0, 0, 0, 0.72);
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr) 330px;
  align-items: stretch;
  padding: 0;
  gap: 0;
  position: relative;
  z-index: 200;
  overflow: visible;
  user-select: none;
}

/* Brushed gunmetal grain overlay */
.desktop-player::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 160 160' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='g'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85 0.12' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23g)'/%3E%3C/svg%3E");
  opacity: 0.035;
  pointer-events: none;
  z-index: 0;
}

/* 4 Corner Chassis Screws */
.chassis-screw {
  position: absolute;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: radial-gradient(circle at 30% 30%, #444B47 0%, #1C201E 75%);
  border: 0.5px solid rgba(0, 0, 0, 0.85);
  box-shadow: 0 0.5px 0 rgba(255, 255, 255, 0.15);
  opacity: 0.45;
  pointer-events: none;
  z-index: 2;
}

.chassis-screw::after {
  content: '';
  position: absolute;
  top: 50%;
  left: 1px;
  right: 1px;
  height: 1px;
  background: rgba(0, 0, 0, 0.85);
  transform: translateY(-50%) rotate(-28deg);
}

.screw-tl { top: 6px; left: 6px; }
.screw-tr { top: 6px; right: 6px; }
.screw-bl { bottom: 6px; left: 6px; }
.screw-br { bottom: 6px; right: 6px; }

.deck-module {
  display: flex;
  min-width: 0;
  position: relative;
  z-index: 1;
}

/* Physical chassis vertical seam dividers (1px dark groove + 1px light bevel) */
.deck-left,
.deck-center {
  border-right: 1px solid rgba(0, 0, 0, 0.7);
  box-shadow: 1px 0 0 rgba(255, 255, 255, 0.06);
}

.module-caption {
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: var(--c-text-3);
  line-height: 1;
  text-transform: uppercase;
  white-space: nowrap;
}

/* Shared Tactile Hardware Button */
.hw-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 5px;
  background: linear-gradient(180deg, #2B312D 0%, #1B201D 100%);
  border: 1px solid rgba(0, 0, 0, 0.82);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.14),
    0 2px 4px rgba(0, 0, 0, 0.65);
  color: var(--c-text-2);
  cursor: pointer;
  transition: background 0.12s ease, color 0.12s ease, border-color 0.12s ease, box-shadow 0.1s ease, transform 0.08s ease;
}

.hw-btn:hover {
  background: linear-gradient(180deg, #343C37 0%, #222824 100%);
  color: var(--c-text-1);
}

.hw-btn:active {
  transform: scale(0.95);
  background: linear-gradient(180deg, #161917 0%, #101311 100%);
  box-shadow: inset 0 2px 5px rgba(0, 0, 0, 0.9);
}

.hw-btn.active {
  color: #00E676;
  border-color: rgba(0, 230, 118, 0.52);
  box-shadow:
    inset 0 1px 0 rgba(0, 230, 118, 0.2),
    0 2px 6px rgba(0, 0, 0, 0.6),
    0 0 8px rgba(0, 230, 118, 0.22);
}

/* ─── MODULE 1 (LEFT): Track Meta + Transport Deck (300px) ─── */
.deck-left {
  align-items: center;
  gap: 16px;
  padding: 10px 16px;
}

.deck-track-compact {
  width: 84px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 5px;
}

.deck-cover-wrap {
  position: relative;
  width: 68px;
  height: 68px;
  cursor: pointer;
}

.deck-mini-cover {
  width: 68px;
  height: 68px;
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.14);
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.6);
}

.deck-mini-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.2s ease;
}

.deck-cover-wrap:hover .deck-mini-cover img {
  transform: scale(1.04);
}

.deck-cover-initials {
  font-size: 18px;
  font-weight: 700;
  color: var(--c-text-1);
}

.deck-panel-toggle {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 20px;
  height: 20px;
  border-radius: 4px;
  background: rgba(11, 13, 12, 0.78);
  border: 1px solid rgba(255, 255, 255, 0.16);
  color: var(--c-text-1);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  opacity: 0.65;
  backdrop-filter: blur(4px);
  transition: opacity 0.15s ease, color 0.15s ease, border-color 0.15s ease, background-color 0.15s ease;
  z-index: 2;
}

.deck-panel-toggle:hover {
  opacity: 1;
  background: rgba(18, 21, 19, 0.94);
  border-color: rgba(255, 255, 255, 0.3);
}

.deck-panel-toggle.active {
  opacity: 0.9;
  color: #00E676;
  border-color: rgba(0, 230, 118, 0.5);
}

.deck-panel-toggle:active {
  transform: scale(0.92);
}

.deck-track-text {
  width: 100%;
  min-width: 0;
  cursor: pointer;
}

.deck-track-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--c-text-1);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.2;
}

.deck-track-artist {
  font-size: 10px;
  color: var(--c-text-3);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.25;
}

/* Transport Controls */
.transport-block {
  flex: 1;
  min-width: 0;
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-items: stretch;
  padding: 1px 0;
}

.transport-caption-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.transport-caption-row::before,
.transport-caption-row::after {
  content: '';
  flex: 1;
  height: 1px;
  background: rgba(255, 255, 255, 0.1);
}

.transport-secondary-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 4px;
}

.labeled-mini-key {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}

.mini-key-label {
  font-family: var(--font-mono);
  font-size: 7.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--c-text-3);
  line-height: 1;
}

.hw-mini-btn {
  width: 36px;
  height: 22px;
  border-radius: 4px;
}

.transport-primary-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
}

.hw-round-btn {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #2D332F 0%, #191D1B 75%);
  border: 1px solid rgba(0, 0, 0, 0.85);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.14),
    0 3px 6px rgba(0, 0, 0, 0.72);
}

.hw-round-btn:hover {
  background: radial-gradient(circle at 35% 30%, #373E3A 0%, #202522 75%);
}

.hw-round-btn:active {
  transform: scale(0.94);
  box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.9);
}

.play-well {
  width: 60px;
  height: 60px;
  border-radius: 50%;
  padding: 3px;
  background: #0D100E;
  border: 1px solid rgba(255, 255, 255, 0.07);
  box-shadow:
    inset 0 3px 8px rgba(0, 0, 0, 0.95),
    0 1px 0 rgba(255, 255, 255, 0.08);
  display: flex;
  align-items: center;
  justify-content: center;
}

.hw-play-circle {
  width: 54px;
  height: 54px;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 28%, #29362E 0%, #141C17 70%, #0D120F 100%);
  border: 2px solid #00E676;
  color: #00E676;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow:
    0 0 16px rgba(0, 230, 118, 0.42),
    inset 0 1px 2px rgba(255, 255, 255, 0.16),
    inset 0 0 10px rgba(0, 230, 118, 0.16);
  transition: background 0.14s ease, box-shadow 0.14s ease, transform 0.08s ease;
}

.hw-play-circle:hover {
  background: radial-gradient(circle at 35% 28%, #324438 0%, #19241D 70%, #101712 100%);
  box-shadow:
    0 0 22px rgba(0, 230, 118, 0.62),
    inset 0 1px 2px rgba(255, 255, 255, 0.22),
    inset 0 0 12px rgba(0, 230, 118, 0.24);
}

.hw-play-circle:active {
  transform: scale(0.95);
  box-shadow:
    0 0 12px rgba(0, 230, 118, 0.45),
    inset 0 3px 8px rgba(0, 0, 0, 0.85);
}

.hw-play-circle.active {
  background: radial-gradient(circle at 35% 28%, #1E462B 0%, #122719 72%, #0B1910 100%);
  box-shadow:
    0 0 20px rgba(0, 230, 118, 0.55),
    inset 0 0 14px rgba(0, 230, 118, 0.28);
}

.play-offset {
  margin-left: 2px;
}

/* ─── MODULE 2 (CENTER): Full-Height VFD Display ─── */
.deck-center {
  padding: 0;
  align-items: center;
}

.vfd-frame {
  width: 100%;
  height: 100px;
  margin: 12px 16px;
  background: #050907;
  border-radius: 7px;
  padding: 2px;
  border: 1px solid rgba(0, 0, 0, 0.9);
  box-shadow:
    inset 0 5px 16px rgba(0, 0, 0, 0.9),
    0 1px 0 rgba(255, 255, 255, 0.08);
  display: flex;
}

.vfd-screen {
  position: relative;
  flex: 1;
  min-width: 0;
  height: 100%;
  background: radial-gradient(ellipse at 34% 48%, #0E2316 0%, #050907 78%);
  border: 1px solid rgba(34, 197, 94, 0.28);
  border-radius: 5px;
  display: flex;
  align-items: stretch;
  cursor: pointer;
  overflow: hidden;
  box-shadow:
    inset 0 5px 16px rgba(0, 0, 0, 0.9),
    0 0 16px rgba(0, 230, 118, 0.06);
}

.vfd-scanlines {
  position: absolute;
  inset: 0;
  background: repeating-linear-gradient(
    0deg,
    rgba(0, 230, 118, 0.03) 0px,
    rgba(0, 230, 118, 0.03) 1px,
    transparent 1px,
    transparent 3px
  );
  pointer-events: none;
  z-index: 3;
}

.vfd-glass-glare {
  position: absolute;
  inset: 0;
  background: linear-gradient(165deg, rgba(255, 255, 255, 0.065) 0%, rgba(255, 255, 255, 0.015) 36%, transparent 54%);
  pointer-events: none;
  z-index: 4;
}

.vfd-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  padding: 8px 14px;
  gap: 6px;
  z-index: 1;
}

.vfd-info-row {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 18px;
  min-width: 0;
}

.vfd-net-icon {
  display: inline-flex;
  align-items: center;
  color: var(--c-error);
  flex-shrink: 0;
}

.vfd-net-icon.pulse {
  animation: net-pulse 1.5s ease-in-out infinite;
}

@keyframes net-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.3; }
}

.vfd-marquee-viewport {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  position: relative;
}

.vfd-marquee-track {
  display: inline-flex;
  align-items: center;
  white-space: nowrap;
}

.vfd-marquee-track.scrolling {
  animation: vfd-marquee 18s linear infinite;
}

.vfd-marquee-clone {
  padding-left: 40px;
}

@keyframes vfd-marquee {
  0%, 12% { transform: translateX(0); }
  88%, 100% { transform: translateX(-50%); }
}

.vfd-readout-text {
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: #34F58C;
  text-shadow: 0 0 8px rgba(0, 230, 118, 0.45);
  white-space: nowrap;
}

.vfd-timer {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  color: #34F58C;
  text-shadow: 0 0 8px rgba(0, 230, 118, 0.45);
}

.vfd-timer-sep {
  opacity: 0.5;
}

.vfd-timer-total {
  color: rgba(52, 245, 140, 0.72);
}

.waveform-container {
  position: relative;
  height: 54px;
  width: 100%;
  cursor: pointer;
  touch-action: none;
}

.waveform-canvas {
  width: 100%;
  height: 100%;
  display: block;
}

.waveform-hover-marker {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 1.5px;
  background: #F3F5F4;
  pointer-events: none;
  transform: translateX(-50%);
  box-shadow: 0 0 6px rgba(0, 230, 118, 0.85);
  z-index: 4;
}

.waveform-hover-tip {
  position: absolute;
  top: 2px;
  left: 50%;
  transform: translateX(-50%);
  padding: 1px 5px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: #F3F5F4;
  background: rgba(5, 9, 7, 0.92);
  border: 1px solid var(--c-accent);
  border-radius: 3px;
  white-space: nowrap;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.75);
}

/* Cassette Window inside VFD (176px) */
.vfd-cassette-bay {
  position: relative;
  width: 176px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  padding: 0 12px;
  border-left: 1px solid rgba(34, 197, 94, 0.28);
  background: radial-gradient(ellipse at center, rgba(18, 62, 34, 0.45) 0%, rgba(5, 14, 8, 0.72) 100%);
  z-index: 1;
}

.cassette-tape-bridge {
  position: absolute;
  left: 42px;
  right: 42px;
  height: 1.5px;
  background: rgba(0, 230, 118, 0.45);
  box-shadow: 0 0 6px rgba(0, 230, 118, 0.4);
  pointer-events: none;
}

.cassette-tape-bridge.top { top: 21px; }
.cassette-tape-bridge.bottom { bottom: 21px; }

.cassette-reel {
  width: 54px;
  height: 54px;
  animation: reel-spin 3s linear infinite;
  animation-play-state: paused;
  will-change: transform;
  filter: drop-shadow(0 0 7px rgba(0, 230, 118, 0.42));
}

.vfd-cassette-bay.spinning .cassette-reel {
  animation-play-state: running;
  filter: drop-shadow(0 0 11px rgba(0, 230, 118, 0.65));
}

@keyframes reel-spin {
  to { transform: rotate(360deg); }
}

.reel-outer {
  fill: #07190E;
  stroke: rgba(0, 230, 118, 0.72);
  stroke-width: 1.6;
}

.reel-tape {
  fill: rgba(34, 197, 94, 0.2);
  stroke: rgba(34, 197, 94, 0.48);
  stroke-width: 1.2;
}

.reel-ring {
  fill: none;
  stroke: rgba(0, 230, 118, 0.35);
  stroke-width: 1;
  stroke-dasharray: 4 3;
}

.reel-hub {
  fill: #0C2E18;
  stroke: #00E676;
  stroke-width: 1.6;
}

.reel-spokes {
  stroke: #4ADE80;
  stroke-width: 2.2;
  stroke-linecap: round;
}

.reel-pin {
  fill: #86EFAC;
}

/* ─── MODULE 3 (RIGHT): Mixer & 2x2 DSP Grid (330px) ─── */
.deck-right {
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 10px 16px;
}

/* 1. Volume Knob (width: 96px) */
.volume-unit {
  width: 96px;
  height: 100%;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: space-between;
}

.volume-knob {
  position: relative;
  width: 66px;
  height: 66px;
  cursor: ns-resize;
  user-select: none;
  touch-action: none;
  display: flex;
  align-items: center;
  justify-content: center;
}

.volume-arc-svg {
  position: absolute;
  inset: -13px;
  width: 92px;
  height: 92px;
  pointer-events: none;
  overflow: visible;
  z-index: 1;
}

.volume-tick {
  stroke: rgba(255, 255, 255, 0.2);
  stroke-width: 1.25;
  stroke-linecap: round;
  transition: stroke 0.08s ease;
}

.volume-tick.lit {
  stroke: #00E676;
  filter: drop-shadow(0 0 3px rgba(0, 230, 118, 0.75));
}

.volume-arc-bg {
  stroke: rgba(255, 255, 255, 0.08);
  stroke-width: 3.5;
  stroke-dasharray: 164.93 219.91;
  stroke-linecap: round;
}

.volume-arc-glow {
  stroke: #00E676;
  stroke-width: 6;
  stroke-linecap: round;
  opacity: 0.34;
  filter: blur(3px);
  transition: stroke-dasharray 0.06s ease-out;
}

.volume-arc-fill {
  stroke: #00E676;
  stroke-width: 3.5;
  stroke-linecap: round;
  filter: drop-shadow(0 0 5px rgba(0, 230, 118, 0.85));
  transition: stroke-dasharray 0.06s ease-out;
}

.volume-knob.adjusting .volume-arc-fill,
.volume-knob.adjusting .volume-arc-glow,
.volume-knob.adjusting .knob-inner {
  transition: none !important;
}

.knob-outer {
  width: 66px;
  height: 66px;
  border-radius: 50%;
  background: conic-gradient(
    from 180deg,
    #2E3531 0deg,
    #181C1A 90deg,
    #323935 180deg,
    #141816 270deg,
    #2E3531 360deg
  );
  border: 1px solid rgba(255, 255, 255, 0.14);
  box-shadow:
    0 5px 12px rgba(0, 0, 0, 0.85),
    inset 0 1px 1px rgba(255, 255, 255, 0.16);
  display: flex;
  align-items: center;
  justify-content: center;
}

.knob-inner {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: radial-gradient(circle at 32% 28%, #3B433E 0%, #1C211E 68%, #101412 100%);
  border: 1px solid rgba(0, 0, 0, 0.85);
  box-shadow:
    inset 0 1px 2px rgba(255, 255, 255, 0.18),
    0 3px 6px rgba(0, 0, 0, 0.85);
  position: relative;
  transform: rotate(var(--rotation));
  transition: transform 0.08s ease-out;
}

.knob-indicator {
  position: absolute;
  top: 5px;
  left: 50%;
  transform: translateX(-50%);
  width: 3px;
  height: 11px;
  background: #00E676;
  border-radius: 2px;
  box-shadow: 0 0 8px #00E676;
}

.vol-scale-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 68px;
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.1em;
  color: var(--c-text-3);
  line-height: 1;
}

.vol-label {
  color: var(--c-text-2);
}

/* 2. Tall Stereo VU Meter (width: 72px) */
.vu-unit {
  width: 72px;
  height: 100%;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: space-between;
}

.vu-caption-row {
  display: flex;
  align-items: center;
  gap: 4px;
  width: 100%;
}

.vu-caption-row::before,
.vu-caption-row::after {
  content: '';
  flex: 1;
  height: 1px;
  background: rgba(255, 255, 255, 0.1);
}

.vu-well {
  position: relative;
  width: 66px;
  height: 76px;
  padding: 4px 5px;
  background: #060A07;
  border: 1px solid rgba(34, 197, 94, 0.24);
  border-radius: 5px;
  box-shadow:
    inset 0 3px 10px rgba(0, 0, 0, 0.92),
    0 1px 0 rgba(255, 255, 255, 0.07);
}

.vu-canvas {
  width: 100%;
  height: 100%;
  display: block;
}

.vu-db-scale {
  position: absolute;
  top: 3px;
  bottom: 3px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  align-items: center;
  font-family: var(--font-mono);
  font-size: 7.5px;
  font-weight: 700;
  line-height: 1;
  color: rgba(243, 245, 244, 0.6);
  pointer-events: none;
  font-variant-numeric: tabular-nums;
}

.vu-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 56px;
  font-family: var(--font-mono);
  font-size: 8.5px;
  font-weight: 700;
  color: var(--c-text-3);
  line-height: 1;
}

/* 3. 2x2 DSP & Utility Physical Matrix (width: 112px) */
.dsp-matrix {
  position: relative;
  width: 112px;
  flex-shrink: 0;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px 8px;
  align-items: center;
}

.dsp-cell {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
}

.dsp-label {
  font-family: var(--font-mono);
  font-size: 8.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--c-text-2);
  line-height: 1;
}

.hw-matrix-btn {
  width: 46px;
  height: 24px;
  border-radius: 4px;
}

.hw-led-dot {
  width: 14px;
  height: 3.5px;
  border-radius: 2px;
  background: #2C332F;
  box-shadow: inset 0 1px 1px rgba(0, 0, 0, 0.75);
  transition: background-color 0.15s ease, box-shadow 0.15s ease;
}

.hw-led-dot.on {
  background: #00E676;
  box-shadow: 0 0 8px #00E676;
}

.hw-icon-matrix.muted {
  color: #F87171;
  border-color: rgba(239, 68, 68, 0.45);
  box-shadow:
    inset 0 1px 0 rgba(239, 68, 68, 0.15),
    0 2px 6px rgba(0, 0, 0, 0.6),
    0 0 7px rgba(239, 68, 68, 0.22);
}

/* Compact EQ Popover */
.eq-popover {
  position: absolute;
  bottom: calc(100% + 12px);
  right: 0;
  width: 220px;
  padding: 12px;
  background: #141816;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 8px;
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.85);
  z-index: 300;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.eq-popover-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--c-text-2);
}

.eq-popover-link {
  background: none;
  border: none;
  color: var(--c-accent);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  padding: 0;
}

.eq-popover-link:hover {
  text-decoration: underline;
}

.eq-slider-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.eq-slider-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  color: var(--c-text-2);
}

.eq-range {
  -webkit-appearance: none;
  appearance: none;
  width: 100%;
  height: 4px;
  border-radius: 2px;
  background: #0B0D0C;
  border: 1px solid rgba(255, 255, 255, 0.08);
  outline: none;
  cursor: pointer;
}

.eq-range::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 13px;
  height: 13px;
  border-radius: 50%;
  background: var(--c-accent);
  border: 1px solid #041208;
  cursor: pointer;
}

/* ─── Container-Aware Responsive Breakpoints ─── */
@container workspace (max-width: 1080px) {
  .desktop-player {
    grid-template-columns: 276px minmax(0, 1fr) 304px;
  }

  .deck-left {
    gap: 12px;
    padding: 10px 12px;
  }

  .deck-right {
    gap: 10px;
    padding: 10px 12px;
  }

  .vfd-frame {
    margin: 12px 10px;
  }

  .vfd-cassette-bay {
    width: 140px;
    gap: 10px;
    padding: 0 8px;
  }

  .cassette-tape-bridge {
    left: 34px;
    right: 34px;
  }

  .cassette-tape-bridge.top { top: 26px; }
  .cassette-tape-bridge.bottom { bottom: 26px; }

  .cassette-reel {
    width: 44px;
    height: 44px;
  }

  .dsp-matrix {
    width: 100px;
    gap: 8px 6px;
  }

  .hw-matrix-btn {
    width: 42px;
  }
}

@container workspace (max-width: 860px) {
  .desktop-player {
    grid-template-columns: 256px minmax(0, 1fr) 264px;
  }

  .vfd-cassette-bay,
  .vu-db-scale {
    display: none;
  }

  .deck-track-compact {
    width: 72px;
  }

  .deck-cover-wrap,
  .deck-mini-cover {
    width: 60px;
    height: 60px;
  }

  .transport-primary-row {
    gap: 6px;
  }

  .play-well {
    width: 54px;
    height: 54px;
  }

  .hw-play-circle {
    width: 48px;
    height: 48px;
  }

  .hw-round-btn {
    width: 30px;
    height: 30px;
  }

  .volume-unit {
    width: 84px;
  }

  .vu-unit {
    width: 50px;
  }

  .vu-well {
    width: 44px;
  }

  .vu-footer {
    width: 36px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .cassette-reel,
  .vfd-marquee-track.scrolling {
    animation: none !important;
  }
}
</style>
