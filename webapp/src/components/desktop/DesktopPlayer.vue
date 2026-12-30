<template>
  <div
    class="desktop-player"
    :class="{ playing: isPlaying }"
    @contextmenu.prevent="openMenu('track', track, 'player', $event)"
  >
    <!-- LEFT: Rotary Volume Knob + Stereo Segmented VU Meter -->
    <div class="deck-left">
      <div class="volume-unit">
        <div
          class="volume-knob"
          :class="{ adjusting: isAdjustingVolume }"
          @mousedown.left="startVolumeAdjust"
          @wheel.prevent="handleVolumeWheel"
          :style="{ '--rotation': volumeRotation + 'deg' }"
          :title="`Громкость: ${Math.round(volume * 100)}% (колёсико или перетаскивание)`"
        >
          <svg class="volume-arc-svg" viewBox="0 0 58 58">
            <circle class="volume-arc-bg" cx="29" cy="29" r="25" fill="none" />
            <circle
              v-if="volume > 0.005"
              class="volume-arc-glow"
              cx="29"
              cy="29"
              r="25"
              fill="none"
              :stroke-dasharray="`${volumeArcLength} 157.08`"
            />
            <circle
              v-if="volume > 0.005"
              class="volume-arc-fill"
              cx="29"
              cy="29"
              r="25"
              fill="none"
              :stroke-dasharray="`${volumeArcLength} 157.08`"
            />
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

      <!-- Segmented Green Stereo VU Meter -->
      <div class="vu-unit" title="Уровень выходного сигнала (L / R)">
        <div class="vu-well">
          <canvas ref="vuCanvas" class="vu-canvas"></canvas>
        </div>
        <div class="vu-footer">
          <span>L</span>
          <span class="vu-title">VU</span>
          <span>R</span>
        </div>
      </div>
    </div>

    <!-- CENTER: Recessed VFD Display + Tactile Transport & Hardware Buttons -->
    <div class="deck-center">
      <!-- Recessed VFD / LCD Window -->
      <div class="vfd-frame">
        <div class="vfd-screen" @click.left="handleLcdClick">
          <div class="vfd-glass-glare" aria-hidden="true"></div>

          <!-- Left: Interactive Waveform + Monospace Readout & Timer -->
          <div class="vfd-main">
            <div
              class="waveform-container"
              ref="waveformContainer"
              @click.left.stop="handleWaveformClick"
              @mousedown.left.stop="startSeek"
              @mousemove="handleWaveformHover"
              @mouseleave="handleWaveformLeave"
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

            <div class="vfd-info-row">
              <span
                v-if="networkMonitor.hasIssues.value"
                class="vfd-net-icon"
                :class="{ pulse: networkMonitor.connectionState.value === 'reconnecting' }"
                :title="networkStatusTitle"
              >
                <WifiOff :size="11" />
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
          </div>

          <!-- Right: Decorative Cassette Reels (Spin strictly when isPlaying === true) -->
          <div class="vfd-cassette-bay" :class="{ spinning: isPlaying }" aria-hidden="true">
            <div class="cassette-tape-bridge"></div>
            <svg class="cassette-reel" viewBox="0 0 36 36">
              <circle cx="18" cy="18" r="16" class="reel-outer" />
              <circle cx="18" cy="18" r="11" class="reel-tape" />
              <circle cx="18" cy="18" r="5.5" class="reel-hub" />
              <path d="M18 11.5v3M12.4 21.2l2.6-1.5M23.6 21.2l-2.6-1.5" class="reel-spokes" />
              <circle cx="18" cy="18" r="2" class="reel-pin" />
            </svg>
            <svg class="cassette-reel" viewBox="0 0 36 36">
              <circle cx="18" cy="18" r="16" class="reel-outer" />
              <circle cx="18" cy="18" r="11" class="reel-tape" />
              <circle cx="18" cy="18" r="5.5" class="reel-hub" />
              <path d="M18 11.5v3M12.4 21.2l2.6-1.5M23.6 21.2l-2.6-1.5" class="reel-spokes" />
              <circle cx="18" cy="18" r="2" class="reel-pin" />
            </svg>
          </div>
        </div>
      </div>

      <!-- Tactile Hardware Transport & Audio DSP Buttons -->
      <div class="deck-controls-row">
        <div class="transport-group">
          <button
            class="hw-btn hw-icon-btn"
            :class="{ active: shuffle }"
            @click="playerStore.toggleShuffle()"
            :title="shuffle ? 'Перемешивание: ВКЛ' : 'Перемешивание: ВЫКЛ'"
            aria-label="Перемешать"
          >
            <Shuffle :size="13" />
          </button>

          <button
            class="hw-btn hw-icon-btn"
            @click="playerStore.prev()"
            title="Предыдущий трек"
            aria-label="Предыдущий трек"
          >
            <SkipBack :size="14" fill="currentColor" />
          </button>

          <button
            class="hw-btn hw-play-btn"
            :class="{ active: isPlaying }"
            @click="playerStore.togglePlay()"
            :title="isPlaying ? 'Пауза (Space)' : 'Воспроизведение (Space)'"
            aria-label="Воспроизведение / Пауза"
          >
            <Pause v-if="isPlaying" :size="15" fill="currentColor" />
            <Play v-else :size="15" fill="currentColor" class="play-offset" />
          </button>

          <button
            class="hw-btn hw-icon-btn"
            @click="playerStore.next()"
            title="Следующий трек"
            aria-label="Следующий трек"
          >
            <SkipForward :size="14" fill="currentColor" />
          </button>

          <button
            class="hw-btn hw-icon-btn"
            :class="{ active: repeat !== 'none' }"
            @click="playerStore.toggleRepeat()"
            :title="repeatTitle"
            aria-label="Повтор"
          >
            <Repeat1 v-if="repeat === 'one'" :size="13" />
            <Repeat v-else :size="13" />
          </button>
        </div>

        <!-- Hardware DSP Shortcut Buttons: EQ & COMP -->
        <div class="dsp-group" ref="eqGroupRef">
          <button
            class="hw-btn hw-labeled-btn"
            :class="{ active: playerStore.enhancerEnabled }"
            @click="toggleEnhancer"
            @contextmenu.prevent.stop="showEqPopover = !showEqPopover"
            :title="`Эквалайзер (ЛКМ: ${playerStore.enhancerEnabled ? 'выкл' : 'вкл'}, ПКМ: Bass/Treble)`"
          >
            <span class="hw-led" :class="{ on: playerStore.enhancerEnabled }"></span>
            <span>EQ</span>
          </button>

          <button
            class="hw-btn hw-labeled-btn"
            :class="{ active: isCompActive }"
            @click="toggleCompressor"
            :title="`Компрессор Auto Gain (${isCompActive ? 'включён' : 'выключен'})`"
          >
            <span class="hw-led" :class="{ on: isCompActive }"></span>
            <span>COMP</span>
          </button>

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

    <!-- RIGHT: Mini Cover + Track Info + Honest Quality Badge + Utility Buttons -->
    <div class="deck-right">
      <div class="deck-track-meta" @click="$emit('expand')" title="Развернуть плеер">
        <div class="deck-mini-cover" :style="coverStyle">
          <img
            v-if="track?.cover_url && !playerImageError"
            :src="getCoverUrl(track.cover_url, CoverSize.MEDIUM)"
            alt=""
            @error="playerImageError = true"
          />
          <span v-else class="deck-cover-initials">{{ coverInitials }}</span>
        </div>

        <div class="deck-track-text">
          <div class="deck-track-title">{{ getDisplayTitle(track) }}</div>
          <div class="deck-track-artist">{{ getDisplayArtist(track) }}</div>
          <span v-if="qualityBadgeText" class="deck-quality-badge">{{ qualityBadgeText }}</span>
        </div>
      </div>

      <div class="deck-utilities">
        <button
          class="hw-btn hw-util-btn"
          :class="{ muted: isMuted || volume === 0 }"
          @click="playerStore.toggleMute()"
          :title="isMuted ? 'Включить звук' : 'Выключить звук'"
          aria-label="Звук"
        >
          <VolumeX v-if="isMuted || volume === 0" :size="15" />
          <Volume2 v-else :size="15" />
        </button>

        <button
          class="hw-btn hw-util-btn"
          :class="{ active: uiStore.isNowPlayingSidebarVisible }"
          @click="uiStore.toggleNowPlayingSidebar()"
          :title="uiStore.isNowPlayingSidebarVisible ? 'Скрыть панель «Сейчас играет» (Ctrl+J)' : 'Показать панель «Сейчас играет» (Ctrl+J)'"
          aria-label="Панель Сейчас играет"
        >
          <ListMusic :size="15" />
        </button>

        <button
          class="hw-btn hw-util-btn"
          :class="{ active: isAudioSettingsActive }"
          @click="goToPlaybackSettings"
          title="Настройки звука и воспроизведения"
          aria-label="Настройки звука"
        >
          <Settings :size="15" />
        </button>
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
  ListMusic,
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

// Honest audio format/quality badge (only shown when real metadata exists)
const qualityBadgeText = computed(() => {
  const t = track.value
  if (!t) return ''
  if (playerStore.hdTrackInfo) return 'HD → MP3'
  const mime = (t.mime_type || '').toLowerCase()
  let codec = ''
  if (mime.includes('flac')) codec = 'FLAC'
  else if (mime.includes('wav')) codec = 'WAV'
  else if (mime.includes('aac') || mime.includes('mp4') || mime.includes('m4a')) codec = 'AAC'
  else if (mime.includes('ogg') || mime.includes('opus')) codec = 'OGG'
  else if (mime.includes('mpeg') || mime.includes('mp3')) codec = 'MP3'
  const br = t.bitrate ? `${t.bitrate}K` : ''
  if (codec && br) return `${codec} • ${br}`
  if (codec) return codec
  if (br) return `${br}BPS`
  return ''
})

// VFD readout text: ALBUM • ARTIST - TRACK (omits album if absent)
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

// Handle LCD click to expand full player (except when clicking waveform)
const handleLcdClick = (e) => {
  if (e.button !== 0) return
  if (isSeeking.value || e.target.closest('.waveform-container')) return
  emit('expand')
}

// Volume knob
const isAdjustingVolume = ref(false)
const startY = ref(0)
const startVolume = ref(0)

const volumeRotation = computed(() => -135 + volume.value * 270)

// Radius 25 => circumference 157.08 => 270deg arc = 117.81
const volumeArcLength = computed(() => {
  const v = Math.max(0, Math.min(1, Number(volume.value) || 0))
  return (v * 117.81).toFixed(2)
})

const startVolumeAdjust = (e) => {
  if (e.button !== 0) return
  isAdjustingVolume.value = true
  startY.value = e.clientY
  startVolume.value = volume.value
  document.addEventListener('mousemove', onVolumeMove)
  document.addEventListener('mouseup', stopVolumeAdjust)
}

const onVolumeMove = (e) => {
  if (!isAdjustingVolume.value) return
  const delta = (startY.value - e.clientY) / 100
  playerStore.setVolume(Math.max(0, Math.min(1, startVolume.value + delta)))
}

const stopVolumeAdjust = () => {
  isAdjustingVolume.value = false
  document.removeEventListener('mousemove', onVolumeMove)
  document.removeEventListener('mouseup', stopVolumeAdjust)
}

const handleVolumeWheel = (e) => {
  const step = e.shiftKey ? 0.01 : 0.05
  const delta = e.deltaY > 0 ? -step : step
  playerStore.setVolume(Math.max(0, Math.min(1, volume.value + delta)))
}

// Deterministic hash-based waveform peak generator (zero traffic)
const peaksCache = new Map()
const getWaveformPeaks = (trackId, title, count = 90) => {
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

    const jitter = (rng() - 0.5) * 0.22
    const val = Math.max(0.16, Math.min(0.96, (0.55 + wave * 0.35 + jitter) * envelope))
    peaks.push(val)
  }

  peaksCache.set(cacheKey, peaks)
  return peaks
}

// Green VFD Waveform Canvas
const waveformCanvas = ref(null)
const waveformContainer = ref(null)
const hoverPercent = ref(null)
const isSeeking = ref(false)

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
  const baseLineY = h - 2

  for (let i = 0; i < numBars; i++) {
    const x = i * step
    const barProgress = (x + barWidth / 2) / w
    const barH = Math.max(3, peaks[i] * (h - 4))
    const top = baseLineY - barH
    const isPlayed = barProgress <= currentP
    const isHovered = hoverP !== null && barProgress <= hoverP

    if (isPlayed) {
      const grad = ctx.createLinearGradient(0, top, 0, baseLineY)
      grad.addColorStop(0, '#00E676')
      grad.addColorStop(1, '#16A34A')
      ctx.fillStyle = grad
      ctx.shadowColor = 'rgba(0, 230, 118, 0.35)'
      ctx.shadowBlur = 3
    } else if (isHovered) {
      ctx.fillStyle = 'rgba(34, 197, 94, 0.55)'
      ctx.shadowBlur = 0
    } else {
      ctx.fillStyle = 'rgba(34, 197, 94, 0.18)'
      ctx.shadowBlur = 0
    }

    ctx.beginPath()
    if (ctx.roundRect) ctx.roundRect(x, top, barWidth, barH, 1)
    else ctx.rect(x, top, barWidth, barH)
    ctx.fill()
  }

  // Baseline progress indicator line
  ctx.shadowBlur = 0
  ctx.fillStyle = 'rgba(34, 197, 94, 0.15)'
  ctx.fillRect(0, baseLineY, w, 1)
  ctx.fillStyle = '#00E676'
  ctx.fillRect(0, baseLineY, w * currentP, 1.5)

  ctx.restore()
}

// Waveform seek & hover
const handleWaveformClick = (e) => {
  if (e.button !== 0) return
  const container = waveformContainer.value
  if (!container || !duration.value) return
  const rect = container.getBoundingClientRect()
  const percent = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
  playerStore.seek(percent * duration.value)
}

const handleWaveformHover = (e) => {
  const container = waveformContainer.value
  if (!container || isSeeking.value) return
  const rect = container.getBoundingClientRect()
  hoverPercent.value = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
  drawWaveform()
}

const handleWaveformLeave = () => {
  if (isSeeking.value) return
  hoverPercent.value = null
  drawWaveform()
}

const startSeek = (e) => {
  if (e.button !== 0) return
  isSeeking.value = true
  handleProgressSeek(e)
  document.addEventListener('mousemove', onSeekMove)
  document.addEventListener('mouseup', stopSeek)
}

const handleProgressSeek = (e) => {
  const container = waveformContainer.value
  if (!container || !duration.value) return
  const rect = container.getBoundingClientRect()
  const percent = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
  hoverPercent.value = percent
  playerStore.seek(percent * duration.value)
  drawWaveform()
}

const onSeekMove = (e) => {
  if (!isSeeking.value) return
  handleProgressSeek(e)
}

const stopSeek = () => {
  isSeeking.value = false
  hoverPercent.value = null
  document.removeEventListener('mousemove', onSeekMove)
  document.removeEventListener('mouseup', stopSeek)
  drawWaveform()
}

// Stereo Segmented VU Meter (L / R)
const vuCanvas = ref(null)
let vuAnimationId = null
let isVuLoopRunning = false
const freqBuffer = new Uint8Array(32)
let levelL = 0
let levelR = 0
let peakHoldL = 0
let peakHoldR = 0
let peakTimerL = 0
let peakTimerR = 0

const getStereoVuLevels = () => {
  if (!isPlaying.value) {
    return { targetL: 0, targetR: 0 }
  }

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
    // Low-mid & high-mid energy for L/R visual balance
    let sumLow = 0
    let sumHigh = 0
    for (let i = 0; i < 12; i++) sumLow += freqBuffer[i]
    for (let i = 4; i < 20; i++) sumHigh += freqBuffer[i]
    const l = Math.min(1, (sumLow / (12 * 255)) * 1.45)
    const r = Math.min(1, (sumHigh / (16 * 255)) * 1.55)
    return { targetL: l, targetR: r }
  }

  // Fallback smooth rhythm envelope when CORS restricts WebAudio analyser
  const now = performance.now() / 1000
  const beat = (now * 2.1) % 1
  const pulse = Math.pow(Math.max(0, 1 - beat * 1.8), 2)
  const modL = 0.42 + pulse * 0.42 + Math.sin(now * 6.5) * 0.12
  const modR = 0.40 + pulse * 0.40 + Math.cos(now * 7.1) * 0.12
  return {
    targetL: Math.max(0.15, Math.min(0.95, modL)),
    targetR: Math.max(0.15, Math.min(0.95, modR)),
  }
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

  const { targetL, targetR } = getStereoVuLevels()
  levelL = targetL > levelL ? levelL + (targetL - levelL) * 0.55 : levelL * 0.82
  levelR = targetR > levelR ? levelR + (targetR - levelR) * 0.55 : levelR * 0.82

  if (levelL >= peakHoldL) {
    peakHoldL = levelL
    peakTimerL = 16
  } else if (peakTimerL > 0) {
    peakTimerL--
  } else {
    peakHoldL = Math.max(0, peakHoldL - 0.04)
  }

  if (levelR >= peakHoldR) {
    peakHoldR = levelR
    peakTimerR = 16
  } else if (peakTimerR > 0) {
    peakTimerR--
  } else {
    peakHoldR = Math.max(0, peakHoldR - 0.04)
  }

  const numSegs = 10
  const gapY = 2
  const segH = Math.max(2, (h - gapY * (numSegs - 1)) / numSegs)
  const colGap = 4
  const colW = Math.max(6, (w - colGap) / 2)

  const drawChannel = (x, level, peak) => {
    const activeCount = Math.round(level * numSegs)
    const peakIdx = Math.min(numSegs - 1, Math.floor(peak * numSegs))

    for (let s = 0; s < numSegs; s++) {
      const y = h - (s + 1) * segH - s * gapY
      const isLit = s < activeCount
      const isPeak = isPlaying.value && s === peakIdx && peak > 0.15 && peakIdx >= activeCount

      if (isPeak) {
        ctx.fillStyle = '#86EFAC'
        ctx.shadowColor = 'rgba(0, 230, 118, 0.7)'
        ctx.shadowBlur = 4
      } else if (isLit) {
        ctx.fillStyle = s >= 8 ? '#00E676' : s >= 5 ? '#22C55E' : '#16A34A'
        ctx.shadowColor = 'rgba(34, 197, 94, 0.35)'
        ctx.shadowBlur = 2
      } else {
        ctx.fillStyle = 'rgba(34, 197, 94, 0.10)'
        ctx.shadowBlur = 0
      }

      ctx.fillRect(x, y, colW, segH)
    }
  }

  drawChannel(0, levelL, peakHoldL)
  drawChannel(colW + colGap, levelR, peakHoldR)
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
      levelL = 0
      levelR = 0
      peakHoldL = 0
      peakHoldR = 0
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
  levelL = 0
  levelR = 0
  peakHoldL = 0
  peakHoldR = 0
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
  document.removeEventListener('mousemove', onVolumeMove)
  document.removeEventListener('mouseup', stopVolumeAdjust)
  document.removeEventListener('mousemove', onSeekMove)
  document.removeEventListener('mouseup', stopSeek)
})
</script>

<style scoped>
/* ═══════════════════════════════════════════════════════════════════════════
   DARK TACTILE HI-FI HARDWARE DECK (Магнитола)
   ═══════════════════════════════════════════════════════════════════════════ */
.desktop-player {
  height: var(--desktop-player-height, 98px);
  background: var(--chassis-bg, linear-gradient(180deg, #1E2220 0%, #141715 100%));
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.04),
    0 -6px 20px rgba(0, 0, 0, 0.65);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 18px;
  gap: 18px;
  position: sticky;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: var(--z-player-bar, 100);
  user-select: none;
}

/* ─── LEFT: Rotary Volume Knob + VU Level ─── */
.deck-left {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-shrink: 0;
}

.volume-unit {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
}

.volume-knob {
  position: relative;
  width: 50px;
  height: 50px;
  cursor: ns-resize;
  user-select: none;
}

.volume-arc-svg {
  position: absolute;
  top: -4px;
  left: -4px;
  width: 58px;
  height: 58px;
  pointer-events: none;
  transform: rotate(135deg);
  transform-origin: center;
  overflow: visible;
  z-index: 1;
}

.volume-arc-bg {
  stroke: rgba(255, 255, 255, 0.09);
  stroke-width: 2.5;
  stroke-dasharray: 117.81 157.08;
  stroke-linecap: round;
}

.volume-arc-glow {
  stroke: var(--c-accent-light, #00E676);
  stroke-width: 5;
  stroke-linecap: round;
  opacity: 0.35;
  filter: blur(2.5px);
  transition: stroke-dasharray 0.06s ease-out;
}

.volume-arc-fill {
  stroke: var(--c-accent, #22C55E);
  stroke-width: 2.5;
  stroke-linecap: round;
  filter: drop-shadow(0 0 4px rgba(0, 230, 118, 0.65));
  transition: stroke-dasharray 0.06s ease-out;
}

.volume-knob.adjusting .volume-arc-fill,
.volume-knob.adjusting .volume-arc-glow,
.volume-knob.adjusting .knob-inner {
  transition: none !important;
}

.knob-outer {
  width: 50px;
  height: 50px;
  border-radius: 50%;
  background: linear-gradient(145deg, #272B29 0%, #121513 100%);
  border: 1px solid rgba(255, 255, 255, 0.09);
  box-shadow:
    0 3px 8px rgba(0, 0, 0, 0.75),
    inset 0 1px 0 rgba(255, 255, 255, 0.08);
  display: flex;
  align-items: center;
  justify-content: center;
}

.knob-inner {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #303633 0%, #1A1E1C 75%, #111412 100%);
  border: 1px solid rgba(0, 0, 0, 0.75);
  box-shadow:
    inset 0 1px 1px rgba(255, 255, 255, 0.12),
    0 2px 4px rgba(0, 0, 0, 0.8);
  position: relative;
  transform: rotate(var(--rotation));
  transition: transform 0.08s ease-out;
}

.knob-indicator {
  position: absolute;
  top: 4px;
  left: 50%;
  transform: translateX(-50%);
  width: 2.5px;
  height: 8px;
  background: var(--c-accent-light, #00E676);
  border-radius: 2px;
  box-shadow: 0 0 6px rgba(0, 230, 118, 0.8);
}

.vol-scale-row {
  display: flex;
  align-items: center;
  gap: 7px;
  font-family: var(--font-mono);
  font-size: 8.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--c-text-3);
}

.vol-label {
  color: var(--c-text-2);
}

.vol-sign {
  opacity: 0.65;
}

/* VU Meter Unit */
.vu-unit {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
}

.vu-well {
  width: 34px;
  height: 54px;
  padding: 4px;
  background: var(--vfd-bg, #060A07);
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: 4px;
  box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.9);
}

.vu-canvas {
  width: 100%;
  height: 100%;
  display: block;
}

.vu-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 34px;
  font-family: var(--font-mono);
  font-size: 8px;
  font-weight: 700;
  color: var(--c-text-3);
}

.vu-title {
  color: var(--c-accent);
  opacity: 0.8;
}

/* ─── CENTER: Recessed VFD + Tactile Buttons ─── */
.deck-center {
  flex: 1;
  min-width: 0;
  max-width: 720px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.vfd-frame {
  background: #0C0E0D;
  border-radius: 6px;
  padding: 2px;
  border: 1px solid rgba(255, 255, 255, 0.06);
  box-shadow:
    inset 0 2px 6px rgba(0, 0, 0, 0.95),
    0 1px 0 rgba(255, 255, 255, 0.05);
}

.vfd-screen {
  position: relative;
  height: 46px;
  background: var(--vfd-bg, #060A07);
  border: 1px solid var(--vfd-border, rgba(34, 197, 94, 0.22));
  border-radius: 4px;
  padding: 4px 10px;
  display: flex;
  align-items: center;
  gap: 12px;
  cursor: pointer;
  overflow: hidden;
  box-shadow: inset 0 0 18px rgba(0, 0, 0, 0.92);
}

.vfd-glass-glare {
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.045) 0%, transparent 45%);
  pointer-events: none;
  z-index: 3;
}

.vfd-main {
  flex: 1;
  min-width: 0;
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 2px;
  z-index: 1;
}

.waveform-container {
  position: relative;
  flex: 1;
  min-height: 20px;
  width: 100%;
  cursor: pointer;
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
  box-shadow: 0 0 6px rgba(0, 230, 118, 0.8);
  z-index: 4;
}

.waveform-hover-tip {
  position: absolute;
  bottom: 100%;
  left: 50%;
  transform: translateX(-50%);
  margin-bottom: 3px;
  padding: 2px 5px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: #F3F5F4;
  background: #060A07;
  border: 1px solid var(--c-accent);
  border-radius: 3px;
  white-space: nowrap;
}

.vfd-info-row {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 14px;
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
  padding-left: 36px;
}

@keyframes vfd-marquee {
  0%, 12% { transform: translateX(0); }
  88%, 100% { transform: translateX(-50%); }
}

.vfd-readout-text {
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  color: var(--c-accent-light, #00E676);
  text-shadow: 0 0 8px rgba(0, 230, 118, 0.4);
  white-space: nowrap;
}

.vfd-timer {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 700;
  color: var(--c-accent, #22C55E);
  text-shadow: 0 0 6px rgba(0, 230, 118, 0.35);
}

.vfd-timer-sep {
  opacity: 0.45;
}

.vfd-timer-total {
  color: rgba(0, 230, 118, 0.72);
}

/* Cassette Reels Bay inside VFD */
.vfd-cassette-bay {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding-left: 10px;
  border-left: 1px solid rgba(34, 197, 94, 0.14);
  flex-shrink: 0;
  z-index: 1;
}

.cassette-tape-bridge {
  position: absolute;
  bottom: 5px;
  left: 24px;
  right: 14px;
  height: 1px;
  background: rgba(34, 197, 94, 0.35);
  pointer-events: none;
}

.cassette-reel {
  width: 30px;
  height: 30px;
  animation: reel-spin 3.2s linear infinite;
  animation-play-state: paused;
  will-change: transform;
}

.vfd-cassette-bay.spinning .cassette-reel {
  animation-play-state: running;
}

@keyframes reel-spin {
  to { transform: rotate(360deg); }
}

.reel-outer {
  fill: #08120B;
  stroke: rgba(34, 197, 94, 0.45);
  stroke-width: 1.2;
}

.reel-tape {
  fill: rgba(22, 163, 74, 0.14);
  stroke: rgba(34, 197, 94, 0.25);
  stroke-width: 1;
}

.reel-hub {
  fill: #0A1B10;
  stroke: #00E676;
  stroke-width: 1.4;
}

.reel-spokes {
  stroke: #00E676;
  stroke-width: 1.6;
  stroke-linecap: round;
}

.reel-pin {
  fill: #00E676;
}

/* ─── Tactile Physical Buttons Row ─── */
.deck-controls-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.transport-group {
  display: flex;
  align-items: center;
  gap: 5px;
}

.dsp-group {
  position: relative;
  display: flex;
  align-items: center;
  gap: 5px;
}

.hw-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  height: 28px;
  border-radius: 4px;
  background: linear-gradient(180deg, #272B29 0%, #1B1F1D 100%);
  border: 1px solid rgba(0, 0, 0, 0.75);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.08),
    0 2px 4px rgba(0, 0, 0, 0.55);
  color: var(--c-text-2);
  cursor: pointer;
  transition: background 0.1s ease, color 0.1s ease, box-shadow 0.08s ease, transform 0.08s ease;
}

.hw-btn:hover {
  background: linear-gradient(180deg, #2F3532 0%, #212623 100%);
  color: var(--c-text-1);
}

.hw-btn:active {
  transform: translateY(1px);
  background: linear-gradient(180deg, #171A18 0%, #121513 100%);
  box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.85);
}

.hw-icon-btn {
  width: 34px;
  padding: 0;
}

.hw-icon-btn.active {
  color: var(--c-accent-light);
  border-color: rgba(34, 197, 94, 0.4);
  box-shadow:
    inset 0 1px 0 rgba(0, 230, 118, 0.15),
    0 0 8px rgba(34, 197, 94, 0.18);
}

.hw-play-btn {
  width: 48px;
  padding: 0;
  background: linear-gradient(180deg, #22C55E 0%, #16A34A 100%);
  color: #041208;
  border-color: rgba(0, 0, 0, 0.7);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.35),
    0 2px 8px rgba(34, 197, 94, 0.32);
}

.hw-play-btn:hover {
  background: linear-gradient(180deg, #29D968 0%, #19B251 100%);
  color: #041208;
}

.hw-play-btn:active {
  transform: translateY(1px);
  background: linear-gradient(180deg, #16A34A 0%, #15803D 100%);
  box-shadow: inset 0 2px 5px rgba(0, 0, 0, 0.45);
}

.play-offset {
  margin-left: 1px;
}

.hw-labeled-btn {
  padding: 0 10px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--c-text-2);
}

.hw-labeled-btn.active {
  color: var(--c-text-1);
  border-color: rgba(34, 197, 94, 0.38);
}

.hw-led {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #2C332F;
  border: 1px solid rgba(0, 0, 0, 0.65);
  transition: background-color 0.15s ease, box-shadow 0.15s ease;
}

.hw-led.on {
  background: var(--c-accent-light, #00E676);
  box-shadow: 0 0 6px rgba(0, 230, 118, 0.9);
}

/* Compact EQ Popover */
.eq-popover {
  position: absolute;
  bottom: calc(100% + 10px);
  right: 0;
  width: 210px;
  padding: 12px;
  background: #141715;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 8px;
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.8);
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
  letter-spacing: 0.06em;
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
  border: 1px solid rgba(255, 255, 255, 0.06);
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

/* ─── RIGHT: Mini Cover + Meta + Utility Buttons ─── */
.deck-right {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
  min-width: 0;
}

.deck-track-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  min-width: 0;
  max-width: 220px;
}

.deck-mini-cover {
  width: 52px;
  height: 52px;
  border-radius: var(--r-sm);
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.09);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 3px 10px rgba(0, 0, 0, 0.5);
}

.deck-mini-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.deck-cover-initials {
  font-size: 15px;
  font-weight: 700;
  color: var(--c-text-1);
}

.deck-track-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.deck-track-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--c-text-1);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.deck-track-artist {
  font-size: 11.5px;
  color: var(--c-text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.deck-quality-badge {
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  margin-top: 2px;
  padding: 1px 5px;
  border-radius: 3px;
  background: var(--c-accent-tint);
  border: 1px solid rgba(34, 197, 94, 0.35);
  color: var(--c-accent-light);
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.04em;
  white-space: nowrap;
}

.deck-utilities {
  display: flex;
  align-items: center;
  gap: 5px;
}

.hw-util-btn {
  width: 30px;
  height: 30px;
  padding: 0;
}

.hw-util-btn.active {
  color: var(--c-accent-light);
  border-color: rgba(34, 197, 94, 0.4);
}

.hw-util-btn.muted {
  color: var(--c-text-3);
  opacity: 0.65;
}

/* ─── Responsive Breakpoints (1100px & 900px) ─── */
@media (max-width: 1100px) {
  .desktop-player {
    padding: 8px 12px;
    gap: 12px;
  }

  .deck-track-meta {
    max-width: 170px;
  }

  .vfd-cassette-bay {
    gap: 6px;
    padding-left: 8px;
  }

  .cassette-reel {
    width: 26px;
    height: 26px;
  }
}

@media (max-width: 900px) {
  .vu-unit,
  .vfd-cassette-bay,
  .deck-track-text {
    display: none;
  }

  .deck-mini-cover {
    width: 44px;
    height: 44px;
  }

  .hw-icon-btn {
    width: 30px;
  }

  .hw-play-btn {
    width: 42px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .cassette-reel,
  .vfd-marquee-track.scrolling {
    animation: none !important;
  }
}
</style>
