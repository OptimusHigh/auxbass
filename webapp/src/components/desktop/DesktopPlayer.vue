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

    <!-- MODULE 1 (LEFT): Transport Deck (184px) -->
    <div class="deck-module deck-left">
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

          <!-- Left: 16-Segment VFD Display + Symmetrical Waveform -->
          <div class="vfd-main">
            <VfdSegmentDisplay
              :text="vfdReadoutText"
              :time-text="vfdTimeText"
              :is-playing="isPlaying"
              :show-wifi-off="networkMonitor.hasIssues.value"
              :network-reconnecting="networkMonitor.connectionState.value === 'reconnecting'"
              :network-status-title="networkStatusTitle"
            />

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

    <!-- MODULE 3 (RIGHT): Mixer (Segmented Volume + Stereo VU) & 2x2 DSP Grid (330px) -->
    <div class="deck-module deck-right">
      <!-- 1. Discrete Segmented Rotary Volume Knob -->
      <div class="volume-unit">
        <span class="module-caption">VOLUME</span>
        <div
          class="volume-knob"
          :class="{ adjusting: isAdjustingVolume, fine: isFineVolume, 'is-muted': isMuted || volume <= 0.005 }"
          @pointerdown.left="startVolumeAdjust"
          @wheel.prevent.stop="handleVolumeWheel"
          :style="{ '--rotation': volumeRotation + 'deg' }"
          :title="`Громкость: ${Math.round(volume * 100)}% (колёсико — по сегментам 5%, Shift — точная подкрутка 1%)`"
        >
          <svg class="volume-arc-svg" viewBox="0 0 92 92">
            <!-- Outer calibration tick marks -->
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

            <!-- 20 Discrete Segmented LED Arc Sectors (5% each) -->
            <g class="volume-segments">
              <path
                v-for="seg in volumeSegments"
                :key="seg.index"
                :d="seg.d"
                class="volume-segment"
                :class="{
                  lit: seg.lit,
                  partial: seg.partial,
                  peak: seg.index >= 16 && seg.lit
                }"
                :style="seg.partial ? { opacity: seg.partialOpacity } : undefined"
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
          <span class="vol-label tabular-nums" :class="{ active: showVolReadout || isAdjustingVolume, fine: isFineVolume }">
            {{ volReadoutLabel }}
          </span>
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
import { useContextMenu } from '@/composables/useContextMenu'
import { getDisplayTitle, getDisplayArtist } from '@/utils'
import VfdSegmentDisplay from '@/components/desktop/VfdSegmentDisplay.vue'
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
  Settings,
} from 'lucide-vue-next'
import { useNetworkMonitor } from '@/composables/useNetworkMonitor'
import { getAudioAnalyser } from '@/stores/playerEnhancer'

const emit = defineEmits(['expand'])

const route = useRoute()
const router = useRouter()
const playerStore = usePlayerStore()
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

// VFD readout text & time synchronized with waveform
const vfdReadoutText = computed(() => {
  const t = track.value
  if (!t) return 'TG PLAYER • ГОТОВ К ВОСПРОИЗВЕДЕНИЮ'
  const title = (getDisplayTitle(t) || 'Без названия').toUpperCase()
  const artist = (getDisplayArtist(t) || '').toUpperCase()
  const album = (t.album?.name || t.album_name || '').trim().toUpperCase()
  const artistTrack = artist ? `${artist} - ${title}` : title
  return album ? `${album} • ${artistTrack}` : artistTrack
})

const formatTime = (seconds) => {
  if (!seconds || isNaN(seconds)) return '0:00'
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

const vfdTimeText = computed(() => `${formatTime(progress.value)} | ${formatTime(duration.value)}`)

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

// ─── Discrete Segmented Volume Knob (20 segments = 5% step + Shift 1% fine tune) ───
const VOLUME_SEGMENTS = 20
const SEGMENT_STEP = 1 / VOLUME_SEGMENTS // 0.05 (5%)
const FINE_STEP = 0.01 // 1%
const TICK_COUNT = 21

const isAdjustingVolume = ref(false)
const isFineVolume = ref(false)
const showVolReadout = ref(false)
let volReadoutTimer = null
let activeVolumePointerId = null
let activeVolumeTarget = null
let lastVolumeY = 0
let dragStartY = 0
let hasVolumeDragged = false
let fineVolumeBuffer = 0

const flashVolReadout = () => {
  showVolReadout.value = true
  if (volReadoutTimer) clearTimeout(volReadoutTimer)
  volReadoutTimer = setTimeout(() => {
    showVolReadout.value = false
    if (!isAdjustingVolume.value) isFineVolume.value = false
    volReadoutTimer = null
  }, 1100)
}

const volReadoutLabel = computed(() => {
  if (isMuted.value) return 'MUTE'
  if (isAdjustingVolume.value || showVolReadout.value) {
    const pct = Math.round((Number(volume.value) || 0) * 100)
    return isFineVolume.value ? `${pct}%·F` : `${pct}%`
  }
  return 'VOL'
})

const volumeRotation = computed(() => -135 + volume.value * 270)

// Build 20 discrete SVG arc segment paths over 270deg (-225deg to +45deg)
const polarToCartesian = (cx, cy, r, angleDeg) => {
  const rad = (angleDeg * Math.PI) / 180
  return {
    x: cx + r * Math.cos(rad),
    y: cy + r * Math.sin(rad),
  }
}

const describeArc = (cx, cy, r, startAngle, endAngle) => {
  const start = polarToCartesian(cx, cy, r, startAngle)
  const end = polarToCartesian(cx, cy, r, endAngle)
  const largeArc = endAngle - startAngle <= 180 ? '0' : '1'
  return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`
}

const VOLUME_ARC_GEOM = Array.from({ length: VOLUME_SEGMENTS }, (_, i) => {
  const totalSweep = 270
  const slotAngle = totalSweep / VOLUME_SEGMENTS // 13.5 deg
  const gapAngle = 2.6
  const startAngle = -225 + i * slotAngle + gapAngle / 2
  const endAngle = -225 + (i + 1) * slotAngle - gapAngle / 2
  return {
    index: i,
    d: describeArc(46, 46, 35.5, startAngle, endAngle),
  }
})

const volumeSegments = computed(() => {
  const v = isMuted.value ? 0 : Math.max(0, Math.min(1, Number(volume.value) || 0))
  const exactSegments = v * VOLUME_SEGMENTS
  return VOLUME_ARC_GEOM.map((geom) => {
    const threshold = geom.index + 1
    const lit = v > 0.005 && exactSegments >= threshold - 0.001
    const prevThreshold = geom.index
    const partial = !lit && v > 0.005 && exactSegments > prevThreshold
    const partialOpacity = partial ? Math.max(0.35, Math.min(0.95, exactSegments - prevThreshold)) : 1
    return {
      ...geom,
      lit,
      partial,
      partialOpacity,
    }
  })
})

const volumeTicks = computed(() => {
  const v = isMuted.value ? 0 : Math.max(0, Math.min(1, Number(volume.value) || 0))
  const cx = 46
  const cy = 46
  const rInner = 40.5
  const rOuter = 44.0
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
      lit: v > 0.005 && ratio <= v + 0.005,
    })
  }
  return ticks
})

const onVolumeKeyState = (e) => {
  if (!isAdjustingVolume.value) return
  if (e.key === 'Shift') {
    isFineVolume.value = e.type === 'keydown'
  }
}

const startVolumeAdjust = (e) => {
  if (e.button !== 0) return
  e.preventDefault()
  isAdjustingVolume.value = true
  isFineVolume.value = Boolean(e.shiftKey)
  activeVolumePointerId = e.pointerId
  activeVolumeTarget = e.currentTarget
  dragStartY = e.clientY
  lastVolumeY = e.clientY
  hasVolumeDragged = false
  fineVolumeBuffer = Number(volume.value) || 0

  try {
    activeVolumeTarget.setPointerCapture(e.pointerId)
  } catch (_) {}

  window.addEventListener('pointermove', onVolumeMove)
  window.addEventListener('pointerup', stopVolumeAdjust)
  window.addEventListener('pointercancel', stopVolumeAdjust)
  window.addEventListener('keydown', onVolumeKeyState)
  window.addEventListener('keyup', onVolumeKeyState)
}

const onVolumeMove = (e) => {
  if (!isAdjustingVolume.value) return
  if (activeVolumePointerId !== null && e.pointerId !== activeVolumePointerId) return

  if (!hasVolumeDragged && Math.abs(e.clientY - dragStartY) < 2) {
    return
  }
  hasVolumeDragged = true

  const fine = Boolean(e.shiftKey)
  isFineVolume.value = fine
  const dy = lastVolumeY - e.clientY
  lastVolumeY = e.clientY

  // Normal drag: 140px full sweep; Shift fine drag: 460px full sweep (1% precision)
  const sensitivity = fine ? 460 : 140
  fineVolumeBuffer = Math.max(0, Math.min(1, fineVolumeBuffer + dy / sensitivity))
  const quantized = Math.round(fineVolumeBuffer * 100) / 100
  playerStore.setVolume(quantized)
  flashVolReadout()
}

const stopVolumeAdjust = (e) => {
  if (!isAdjustingVolume.value) return
  if (e && activeVolumePointerId !== null && e.pointerId !== activeVolumePointerId) return
  isAdjustingVolume.value = false
  isFineVolume.value = false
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
  window.removeEventListener('keydown', onVolumeKeyState)
  window.removeEventListener('keyup', onVolumeKeyState)
}

const handleVolumeWheel = (e) => {
  const dir = e.deltaY < 0 ? 1 : -1
  const current = Math.max(0, Math.min(1, Number(volume.value) || 0))
  let nextVol

  if (e.shiftKey) {
    // Fine smooth 1% step
    isFineVolume.value = true
    nextVol = Math.round(Math.max(0, Math.min(1, current + dir * FINE_STEP)) * 100) / 100
  } else {
    // Quantize strictly to discrete 5% segment steps
    isFineVolume.value = false
    if (dir > 0) {
      const nextSeg = Math.min(VOLUME_SEGMENTS, Math.floor(current * VOLUME_SEGMENTS + 1e-6) + 1)
      nextVol = Number((nextSeg * SEGMENT_STEP).toFixed(2))
    } else {
      const prevSeg = Math.max(0, Math.ceil(current * VOLUME_SEGMENTS - 1e-6) - 1)
      nextVol = Number((prevSeg * SEGMENT_STEP).toFixed(2))
    }
  }

  playerStore.setVolume(nextVol)
  flashVolReadout()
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

// Theme-synced canvas palette reader (cached per draw cycle)
const getDeckCanvasPalette = () => {
  if (typeof window === 'undefined') {
    return {
      bright: '#00E676',
      light: '#34F58C',
      accent: '#22C55E',
      peak: '#A7F3D0',
    }
  }
  const styles = getComputedStyle(document.documentElement)
  const readVar = (name, fallback) => styles.getPropertyValue(name).trim() || fallback
  return {
    bright: readVar('--c-accent-bright', '#00E676'),
    light: readVar('--c-accent-light', '#34F58C'),
    accent: readVar('--c-accent', '#22C55E'),
    peak: '#A7F3D0',
  }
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
  const palette = getDeckCanvasPalette()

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
      grad.addColorStop(0, palette.light)
      grad.addColorStop(0.5, palette.bright)
      grad.addColorStop(1, palette.light)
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
  ctx.fillStyle = palette.bright
  ctx.fillRect(0, centerY - 0.75, playheadX, 1.5)

  ctx.beginPath()
  ctx.arc(playheadX, centerY, 3, 0, Math.PI * 2)
  ctx.fillStyle = palette.peak
  ctx.shadowColor = palette.bright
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

// 2-Column Stereo VU Meter with Center dB Scale (synced with mute & volume)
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
  if (!isPlaying.value || isMuted.value || volume.value <= 0.005) return [0, 0]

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

  // Fallback smooth stereo rhythm animation scaled gently by volume when CORS restricts WebAudio analyser
  const volScale = 0.3 + 0.7 * Math.max(0, Math.min(1, Number(volume.value) || 0))
  const now = performance.now() / 1000
  const beat = (now * 2.15) % 1
  const kick = Math.pow(Math.max(0, 1 - beat * 2.0), 2.2)
  const snare = Math.pow(Math.max(0, 1 - ((beat + 0.5) % 1) * 2.4), 2)
  return [
    Math.max(0.08, Math.min(0.95, (0.36 + kick * 0.52 + Math.sin(now * 5.2) * 0.11) * volScale)),
    Math.max(0.08, Math.min(0.95, (0.34 + kick * 0.44 + snare * 0.24 + Math.cos(now * 6.4) * 0.12) * volScale)),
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
  const palette = getDeckCanvasPalette()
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
      const isPeak = isPlaying.value && !isMuted.value && s === peakIdx && peakHolds[c] > 0.15 && peakIdx >= activeCount
      const isHotZone = s >= numSegs - 2

      if (isPeak) {
        ctx.fillStyle = isHotZone ? palette.peak : palette.light
        ctx.shadowColor = 'rgba(0, 230, 118, 0.8)'
        ctx.shadowBlur = 4
      } else if (isLit) {
        if (isHotZone) {
          ctx.fillStyle = s === numSegs - 1 ? palette.light : palette.bright
          ctx.shadowColor = 'rgba(52, 245, 140, 0.55)'
        } else {
          ctx.fillStyle = s >= 7 ? palette.bright : palette.accent
          ctx.shadowColor = 'rgba(34, 197, 94, 0.35)'
        }
        ctx.shadowBlur = 2
      } else {
        ctx.fillStyle = isHotZone ? 'rgba(52, 245, 140, 0.13)' : 'rgba(34, 197, 94, 0.11)'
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

watch(isPlaying, (playing) => {
  if (playing) startVuLoop()
  else stopVuLoop()
})

watch(
  () => [isMuted.value, volume.value],
  () => {
    if (!isPlaying.value || isMuted.value) {
      drawVuMeter()
    }
  }
)

watch(
  () => playerStore.progress,
  () => {
    if (!isSeeking.value) drawWaveform()
  }
)

watch([track, duration], () => {
  nextTick(() => {
    drawWaveform()
  })
})

const handleResize = () => {
  drawWaveform()
  drawVuMeter()
}

let waveformResizeObserver = null

onMounted(() => {
  nextTick(() => {
    drawWaveform()
    drawVuMeter()

    if (isPlaying.value) startVuLoop()

    if (waveformContainer.value && typeof ResizeObserver !== 'undefined') {
      waveformResizeObserver = new ResizeObserver(() => {
        drawWaveform()
        drawVuMeter()
      })
      waveformResizeObserver.observe(waveformContainer.value)
    }
  })

  window.addEventListener('resize', handleResize)
  document.addEventListener('click', handleDocumentClick)
})

onUnmounted(() => {
  stopVuLoop()
  if (volReadoutTimer) {
    clearTimeout(volReadoutTimer)
    volReadoutTimer = null
  }
  if (waveformResizeObserver) {
    waveformResizeObserver.disconnect()
    waveformResizeObserver = null
  }
  window.removeEventListener('resize', handleResize)
  document.removeEventListener('click', handleDocumentClick)
  window.removeEventListener('pointermove', onVolumeMove)
  window.removeEventListener('pointerup', stopVolumeAdjust)
  window.removeEventListener('pointercancel', stopVolumeAdjust)
  window.removeEventListener('keydown', onVolumeKeyState)
  window.removeEventListener('keyup', onVolumeKeyState)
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
  background: var(--chassis-bg, linear-gradient(180deg, #242926 0%, #181C1A 52%, #121513 100%));
  border-top: 1px solid rgba(255, 255, 255, 0.10);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.06),
    inset 0 -8px 16px rgba(0, 0, 0, 0.45),
    0 -8px 24px rgba(0, 0, 0, 0.72);
  display: grid;
  grid-template-columns: 184px minmax(0, 1fr) 330px;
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
  background: var(--rubber-bg, linear-gradient(180deg, #262C29 0%, #181C1A 100%));
  border: 1px solid rgba(0, 0, 0, 0.82);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.14),
    0 2px 4px rgba(0, 0, 0, 0.65);
  color: var(--c-text-2);
  cursor: pointer;
  transition: background 0.12s ease, color 0.12s ease, border-color 0.12s ease, box-shadow 0.1s ease, transform 0.08s ease;
}

.hw-btn:hover {
  background: linear-gradient(180deg, #2F3632 0%, #1E2521 100%);
  color: var(--c-text-1);
}

.hw-btn:active {
  transform: scale(0.95);
  background: var(--rubber-pressed, linear-gradient(180deg, #161A18 0%, #101412 100%));
  box-shadow: inset 0 2px 5px rgba(0, 0, 0, 0.9);
}

.hw-btn.active {
  color: var(--c-accent-bright, #00E676);
  border-color: rgba(0, 230, 118, 0.52);
  box-shadow:
    inset 0 1px 0 rgba(0, 230, 118, 0.2),
    0 2px 6px rgba(0, 0, 0, 0.6),
    0 0 8px rgba(0, 230, 118, 0.22);
}

/* ─── MODULE 1 (LEFT): Transport Deck (184px) ─── */
.deck-left {
  align-items: center;
  justify-content: center;
  padding: 10px 16px;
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
  background: radial-gradient(circle at 35% 30%, #2B322E 0%, #181C1A 75%);
  border: 1px solid rgba(0, 0, 0, 0.85);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.14),
    0 3px 6px rgba(0, 0, 0, 0.72);
}

.hw-round-btn:hover {
  background: radial-gradient(circle at 35% 30%, #343D38 0%, #1E2521 75%);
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
  background: var(--c-bg-0, #0A0D0B);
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
  background: radial-gradient(circle at 35% 28%, #26332B 0%, #141C17 70%, #0A0D0B 100%);
  border: 2px solid var(--c-accent-bright, #00E676);
  color: var(--c-accent-bright, #00E676);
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
  background: radial-gradient(circle at 35% 28%, #2F4035 0%, #18231C 70%, #0E1410 100%);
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
  background: radial-gradient(circle at 35% 28%, #1E462B 0%, #122719 72%, #09160E 100%);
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
  background: var(--vfd-bg, #050A07);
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
  background: radial-gradient(ellipse at 34% 48%, #0C2215 0%, var(--vfd-bg, #050A07) 78%);
  border: 1px solid var(--vfd-border, rgba(34, 197, 94, 0.24));
  border-radius: 5px;
  display: flex;
  align-items: stretch;
  cursor: pointer;
  overflow: hidden;
  box-shadow:
    inset 0 5px 16px rgba(0, 0, 0, 0.9),
    inset 0 0 18px rgba(0, 230, 118, 0.08),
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
  padding: 7px 14px;
  gap: 4px;
  z-index: 1;
}

.waveform-container {
  position: relative;
  height: 52px;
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
  background: var(--c-text-1, #F3F5F4);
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
  color: var(--c-text-1, #F3F5F4);
  background: rgba(5, 10, 7, 0.92);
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
  border-left: 1px solid var(--vfd-border, rgba(34, 197, 94, 0.24));
  background: radial-gradient(ellipse at center, rgba(18, 62, 34, 0.45) 0%, rgba(5, 10, 7, 0.75) 100%);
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
  stroke: var(--c-accent-bright, #00E676);
  stroke-width: 1.6;
}

.reel-spokes {
  stroke: var(--c-accent-light, #34F58C);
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

/* 1. Discrete Segmented Volume Knob (width: 96px) */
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
  stroke: rgba(255, 255, 255, 0.16);
  stroke-width: 1.15;
  stroke-linecap: round;
  transition: stroke 0.08s ease;
}

.volume-tick.lit {
  stroke: rgba(0, 230, 118, 0.85);
}

.volume-segment {
  fill: none;
  stroke: rgba(255, 255, 255, 0.1);
  stroke-width: 4.5;
  stroke-linecap: butt;
  transition: stroke 0.07s ease, filter 0.07s ease, opacity 0.07s ease;
}

.volume-segment.lit {
  stroke: var(--c-accent-bright, #00E676);
  filter: drop-shadow(0 0 4px rgba(0, 230, 118, 0.78));
}

.volume-segment.lit.peak {
  stroke: var(--c-accent-light, #34F58C);
  filter: drop-shadow(0 0 5px rgba(52, 245, 140, 0.88));
}

.volume-segment.partial {
  stroke: var(--c-accent, #22C55E);
  filter: drop-shadow(0 0 3px rgba(34, 197, 94, 0.6));
}

.volume-knob.is-muted .volume-segment,
.volume-knob.is-muted .volume-tick {
  stroke: rgba(255, 255, 255, 0.09);
  filter: none;
}

.volume-knob.is-muted .knob-indicator {
  background: var(--c-text-3, #66706A);
  box-shadow: none;
}

.volume-knob.adjusting .volume-segment,
.volume-knob.adjusting .knob-inner {
  transition: none !important;
}

.volume-knob.fine .knob-indicator {
  background: #86EFAC;
  box-shadow: 0 0 10px var(--c-accent-light, #34F58C);
}

.knob-outer {
  width: 62px;
  height: 62px;
  border-radius: 50%;
  background: conic-gradient(
    from 180deg,
    #2B322E 0deg,
    #181C1A 90deg,
    #2F3632 180deg,
    #121513 270deg,
    #2B322E 360deg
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
  width: 46px;
  height: 46px;
  border-radius: 50%;
  background: radial-gradient(circle at 32% 28%, #363E39 0%, #181C1A 68%, #101412 100%);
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
  background: var(--c-accent-bright, #00E676);
  border-radius: 2px;
  box-shadow: 0 0 8px var(--c-accent-bright, #00E676);
}

.vol-scale-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 78px;
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--c-text-3);
  line-height: 1;
}

.vol-label {
  color: var(--c-text-2);
  transition: color 0.12s ease;
}

.vol-label.active {
  color: var(--c-accent-bright, #00E676);
}

.vol-label.fine {
  color: var(--c-accent-light, #34F58C);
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
  background: var(--vfd-bg, #050A07);
  border: 1px solid var(--vfd-border, rgba(34, 197, 94, 0.24));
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
  background: var(--c-bg-4, #262E29);
  box-shadow: inset 0 1px 1px rgba(0, 0, 0, 0.75);
  transition: background-color 0.15s ease, box-shadow 0.15s ease;
}

.hw-led-dot.on {
  background: var(--c-accent-bright, #00E676);
  box-shadow: 0 0 8px var(--c-accent-bright, #00E676);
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
  background: var(--c-bg-1, #101412);
  border: var(--border-hover, 1px solid rgba(255, 255, 255, 0.10));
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
  background: var(--c-bg-0, #0A0D0B);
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
  border: 1px solid var(--c-accent-text, #06140B);
  cursor: pointer;
}

/* Hide cassette bay when deck switches to full-width narrow footer mode */
@media (max-width: 1120px) {
  .vfd-cassette-bay {
    display: none;
  }
}

/* ─── Container-Aware Responsive Breakpoints ─── */
@container deck (max-width: 1080px) {
  .desktop-player {
    grid-template-columns: 172px minmax(0, 1fr) 304px;
  }

  .deck-left {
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

@container deck (max-width: 920px) {
  .vfd-cassette-bay {
    display: none;
  }
}

@container deck (max-width: 860px) {
  .desktop-player {
    grid-template-columns: 158px minmax(0, 1fr) 264px;
  }

  .vfd-cassette-bay,
  .vu-db-scale {
    display: none;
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

@container deck (max-width: 720px) {
  .desktop-player {
    grid-template-columns: 146px minmax(0, 1fr) 232px;
  }

  .deck-left {
    padding: 8px 10px;
  }

  .deck-right {
    gap: 6px;
    padding: 8px 10px;
  }

  .vfd-frame {
    margin: 10px 8px;
  }

  .volume-unit {
    width: 76px;
  }

  .dsp-matrix {
    width: 88px;
    gap: 8px 4px;
  }

  .hw-matrix-btn {
    width: 38px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .cassette-reel {
    animation: none !important;
  }
}
</style>
