<template>
  <div
    class="desktop-player"
    :class="{ playing: isPlaying }"
    @contextmenu.prevent="openMenu('track', track, 'player', $event)"
  >
    <!-- MODULE 1 (LEFT): Rotary Volume Knob + High 4-Column VU Meter -->
    <div class="deck-module deck-left">
      <div class="volume-unit">
        <span class="module-caption">VOLUME</span>
        <div
          class="volume-knob"
          :class="{ adjusting: isAdjustingVolume }"
          @mousedown.left="startVolumeAdjust"
          @wheel.prevent="handleVolumeWheel"
          :style="{ '--rotation': volumeRotation + 'deg' }"
          :title="`Громкость: ${Math.round(volume * 100)}% (колёсико или перетаскивание)`"
        >
          <svg class="volume-arc-svg" viewBox="0 0 80 80">
            <circle class="volume-arc-bg" cx="40" cy="40" r="36" fill="none" />
            <circle
              v-if="volume > 0.005"
              class="volume-arc-glow"
              cx="40"
              cy="40"
              r="36"
              fill="none"
              :stroke-dasharray="`${volumeArcLength} 226.19`"
            />
            <circle
              v-if="volume > 0.005"
              class="volume-arc-fill"
              cx="40"
              cy="40"
              r="36"
              fill="none"
              :stroke-dasharray="`${volumeArcLength} 226.19`"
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

      <!-- High Segmented 4-Band Stereo VU Meter -->
      <div class="vu-unit" title="Уровень выходного сигнала (VU Level)">
        <span class="module-caption">VU LEVEL</span>
        <div class="vu-well">
          <canvas ref="vuCanvas" class="vu-canvas"></canvas>
        </div>
        <div class="vu-footer">
          <span>L</span>
          <span class="vu-peak-tag">dB</span>
          <span>R</span>
        </div>
      </div>
    </div>

    <!-- MODULE 2 (CENTER): Recessed VFD Display + Full-Width Hardware Key Strip -->
    <div class="deck-module deck-center">
      <!-- Recessed VFD / LCD Window -->
      <div class="vfd-frame">
        <div class="vfd-screen" @click.left="handleLcdClick">
          <div class="vfd-glass-glare" aria-hidden="true"></div>

          <!-- Left: Interactive Green Waveform + Readout & Timer -->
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
          </div>

          <!-- Right inside VFD: Bright Cassette Reels Bay (spin ONLY when isPlaying) -->
          <div class="vfd-cassette-bay" :class="{ spinning: isPlaying }" aria-hidden="true">
            <div class="cassette-tape-bridge top"></div>
            <div class="cassette-tape-bridge bottom"></div>
            <svg class="cassette-reel" viewBox="0 0 46 46">
              <circle cx="23" cy="23" r="20.5" class="reel-outer" />
              <circle cx="23" cy="23" r="15" class="reel-tape" />
              <circle cx="23" cy="23" r="9.5" class="reel-ring" />
              <circle cx="23" cy="23" r="6" class="reel-hub" />
              <path d="M23 13v4.5M14.3 28l3.9-2.25M31.7 28l-3.9-2.25" class="reel-spokes" />
              <circle cx="23" cy="23" r="2.2" class="reel-pin" />
            </svg>
            <svg class="cassette-reel" viewBox="0 0 46 46">
              <circle cx="23" cy="23" r="20.5" class="reel-outer" />
              <circle cx="23" cy="23" r="15" class="reel-tape" />
              <circle cx="23" cy="23" r="9.5" class="reel-ring" />
              <circle cx="23" cy="23" r="6" class="reel-hub" />
              <path d="M23 13v4.5M14.3 28l3.9-2.25M31.7 28l-3.9-2.25" class="reel-spokes" />
              <circle cx="23" cy="23" r="2.2" class="reel-pin" />
            </svg>
          </div>
        </div>
      </div>

      <!-- Grouped Tactile Hardware Button Strip -->
      <div class="deck-keys-row" ref="eqGroupRef">
        <div class="transport-group">
          <button
            class="hw-btn hw-key"
            :class="{ active: shuffle }"
            @click="playerStore.toggleShuffle()"
            :title="shuffle ? 'Перемешивание: ВКЛ' : 'Перемешивание: ВЫКЛ'"
            aria-label="Перемешать"
          >
            <Shuffle :size="14" />
          </button>

          <button
            class="hw-btn hw-key"
            @click="playerStore.prev()"
            title="Предыдущий трек"
            aria-label="Предыдущий трек"
          >
            <SkipBack :size="15" fill="currentColor" />
          </button>

          <button
            class="hw-btn hw-play-btn"
            :class="{ active: isPlaying }"
            @click="playerStore.togglePlay()"
            :title="isPlaying ? 'Пауза (Space)' : 'Воспроизведение (Space)'"
            aria-label="Воспроизведение / Пауза"
          >
            <Pause v-if="isPlaying" :size="16" fill="currentColor" />
            <Play v-else :size="16" fill="currentColor" class="play-offset" />
          </button>

          <button
            class="hw-btn hw-key"
            @click="playerStore.next()"
            title="Следующий трек"
            aria-label="Следующий трек"
          >
            <SkipForward :size="15" fill="currentColor" />
          </button>

          <button
            class="hw-btn hw-key"
            :class="{ active: repeat !== 'none' }"
            @click="playerStore.toggleRepeat()"
            :title="repeatTitle"
            aria-label="Повтор"
          >
            <Repeat1 v-if="repeat === 'one'" :size="14" />
            <Repeat v-else :size="14" />
          </button>
        </div>

        <div class="dsp-group">
          <button
            class="hw-btn hw-labeled-btn"
            :class="{ active: playerStore.enhancerEnabled }"
            @click="toggleEnhancer"
            @contextmenu.prevent.stop="showEqPopover = !showEqPopover"
            :title="`Эквалайзер (ЛКМ: ${playerStore.enhancerEnabled ? 'выкл' : 'вкл'}, ПКМ: Bass/Treble)`"
          >
            <span class="hw-led-bar" :class="{ on: playerStore.enhancerEnabled }"></span>
            <span>EQ</span>
          </button>

          <button
            class="hw-btn hw-labeled-btn"
            :class="{ active: isCompActive }"
            @click="toggleCompressor"
            :title="`Компрессор Auto Gain (${isCompActive ? 'включён' : 'выключен'})`"
          >
            <span class="hw-led-bar" :class="{ on: isCompActive }"></span>
            <span>COMP</span>
          </button>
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

    <!-- MODULE 3 (RIGHT): Large Cover + Info + Aligned Utility Key Strip -->
    <div class="deck-module deck-right">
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

// Volume knob (r=36 => C=226.19 => 270deg arc = 169.65)
const isAdjustingVolume = ref(false)
const startY = ref(0)
const startVolume = ref(0)

const volumeRotation = computed(() => -135 + volume.value * 270)

const volumeArcLength = computed(() => {
  const v = Math.max(0, Math.min(1, Number(volume.value) || 0))
  return (v * 169.65).toFixed(2)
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

    const jitter = (rng() - 0.5) * 0.22
    const val = Math.max(0.18, Math.min(0.98, (0.56 + wave * 0.35 + jitter) * envelope))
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

  const barWidth = 3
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
  const baseLineY = h - 3

  for (let i = 0; i < numBars; i++) {
    const x = i * step
    const barProgress = (x + barWidth / 2) / w
    const barH = Math.max(4, peaks[i] * (h - 5))
    const top = baseLineY - barH
    const isPlayed = barProgress <= currentP
    const isHovered = hoverP !== null && barProgress <= hoverP

    if (isPlayed) {
      const grad = ctx.createLinearGradient(0, top, 0, baseLineY)
      grad.addColorStop(0, '#4ADE80')
      grad.addColorStop(0.35, '#00E676')
      grad.addColorStop(1, '#15803D')
      ctx.fillStyle = grad
      ctx.shadowColor = 'rgba(0, 230, 118, 0.5)'
      ctx.shadowBlur = 4
    } else if (isHovered) {
      ctx.fillStyle = 'rgba(34, 197, 94, 0.65)'
      ctx.shadowBlur = 0
    } else {
      ctx.fillStyle = 'rgba(34, 197, 94, 0.24)'
      ctx.shadowBlur = 0
    }

    ctx.beginPath()
    if (ctx.roundRect) ctx.roundRect(x, top, barWidth, barH, 1.2)
    else ctx.rect(x, top, barWidth, barH)
    ctx.fill()
  }

  // Crisp baseline track + glowing playhead dot
  ctx.shadowBlur = 0
  ctx.fillStyle = 'rgba(34, 197, 94, 0.2)'
  ctx.fillRect(0, baseLineY, w, 1)

  const playheadX = Math.max(2, Math.min(w - 2, w * currentP))
  ctx.fillStyle = '#00E676'
  ctx.fillRect(0, baseLineY, playheadX, 1.5)
  ctx.beginPath()
  ctx.arc(playheadX, baseLineY + 0.5, 2.5, 0, Math.PI * 2)
  ctx.fillStyle = '#86EFAC'
  ctx.shadowColor = '#00E676'
  ctx.shadowBlur = 6
  ctx.fill()

  ctx.restore()
}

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

// 4-Column High Segmented Stereo VU Meter
const vuCanvas = ref(null)
let vuAnimationId = null
let isVuLoopRunning = false
const freqBuffer = new Uint8Array(32)
const NUM_VU_COLS = 4
const levels = new Float32Array(NUM_VU_COLS)
const peakHolds = new Float32Array(NUM_VU_COLS)
const peakTimers = new Int16Array(NUM_VU_COLS)

const getVuBandTargets = () => {
  if (!isPlaying.value) return [0, 0, 0, 0]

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
    const band = (start, end, boost) => {
      let sum = 0
      for (let i = start; i < end; i++) sum += freqBuffer[i]
      return Math.min(1, (sum / ((end - start) * 255)) * boost)
    }
    return [
      band(0, 4, 1.25),
      band(4, 10, 1.45),
      band(10, 18, 1.65),
      band(18, 28, 1.85),
    ]
  }

  // Fallback smooth rhythm animation when CORS restricts WebAudio analyser
  const now = performance.now() / 1000
  const beat = (now * 2.15) % 1
  const kick = Math.pow(Math.max(0, 1 - beat * 2.0), 2.2)
  const snare = Math.pow(Math.max(0, 1 - ((beat + 0.5) % 1) * 2.4), 2)
  return [
    Math.max(0.18, Math.min(0.95, 0.36 + kick * 0.55 + Math.sin(now * 5.2) * 0.1)),
    Math.max(0.18, Math.min(0.95, 0.42 + kick * 0.42 + Math.cos(now * 6.8) * 0.12)),
    Math.max(0.16, Math.min(0.95, 0.34 + snare * 0.48 + Math.sin(now * 8.4) * 0.14)),
    Math.max(0.14, Math.min(0.92, 0.28 + snare * 0.35 + Math.cos(now * 11.2) * 0.16)),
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

  const targets = getVuBandTargets()
  const numSegs = 12
  const gapY = 2
  const segH = Math.max(2, (h - gapY * (numSegs - 1)) / numSegs)
  const colGap = 4
  const colW = Math.max(6, (w - colGap * (NUM_VU_COLS - 1)) / NUM_VU_COLS)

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

    const x = c * (colW + colGap)
    const activeCount = Math.round(levels[c] * numSegs)
    const peakIdx = Math.min(numSegs - 1, Math.floor(peakHolds[c] * numSegs))

    for (let s = 0; s < numSegs; s++) {
      const y = h - (s + 1) * segH - s * gapY
      const isLit = s < activeCount
      const isPeak = isPlaying.value && s === peakIdx && peakHolds[c] > 0.15 && peakIdx >= activeCount

      if (isPeak) {
        ctx.fillStyle = '#86EFAC'
        ctx.shadowColor = 'rgba(0, 230, 118, 0.75)'
        ctx.shadowBlur = 4
      } else if (isLit) {
        ctx.fillStyle = s >= 9 ? '#00E676' : s >= 5 ? '#22C55E' : '#16A34A'
        ctx.shadowColor = 'rgba(34, 197, 94, 0.35)'
        ctx.shadowBlur = 2
      } else {
        ctx.fillStyle = 'rgba(34, 197, 94, 0.11)'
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
   HEAVY TACTILE HI-FI HARDWARE DECK (3-Module Metal Chassis)
   ═══════════════════════════════════════════════════════════════════════════ */
.desktop-player {
  height: var(--desktop-player-height, 122px);
  background: linear-gradient(180deg, #232825 0%, #191D1B 52%, #141816 100%);
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.12),
    inset 0 -8px 16px rgba(0, 0, 0, 0.45),
    0 -8px 24px rgba(0, 0, 0, 0.72);
  display: grid;
  grid-template-columns: 224px minmax(0, 1fr) 292px;
  align-items: stretch;
  padding: 0;
  gap: 0;
  position: sticky;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: var(--z-player-bar, 100);
  user-select: none;
}

.deck-module {
  display: flex;
  min-width: 0;
  padding: 10px 16px;
  position: relative;
}

/* Physical chassis vertical seam dividers (1px dark groove + 1px light bevel) */
.deck-left,
.deck-center {
  border-right: 1px solid rgba(0, 0, 0, 0.78);
  box-shadow: 1px 0 0 rgba(255, 255, 255, 0.06);
}

/* ─── MODULE 1 (LEFT): Large Volume Knob + Tall VU Meter ─── */
.deck-left {
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 8px 18px;
}

.volume-unit,
.vu-unit {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: space-between;
  height: 100%;
}

.module-caption {
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: var(--c-text-3);
  line-height: 1;
}

.volume-knob {
  position: relative;
  width: 70px;
  height: 70px;
  cursor: ns-resize;
  user-select: none;
  display: flex;
  align-items: center;
  justify-content: center;
}

.volume-arc-svg {
  position: absolute;
  inset: -5px;
  width: 80px;
  height: 80px;
  pointer-events: none;
  transform: rotate(135deg);
  transform-origin: center;
  overflow: visible;
  z-index: 1;
}

.volume-arc-bg {
  stroke: rgba(255, 255, 255, 0.08);
  stroke-width: 4;
  stroke-dasharray: 169.65 226.19;
  stroke-linecap: round;
}

.volume-arc-glow {
  stroke: #00E676;
  stroke-width: 6.5;
  stroke-linecap: round;
  opacity: 0.32;
  filter: blur(3px);
  transition: stroke-dasharray 0.06s ease-out;
}

.volume-arc-fill {
  stroke: #00E676;
  stroke-width: 4;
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
  width: 64px;
  height: 64px;
  border-radius: 50%;
  background: conic-gradient(
    from 180deg,
    #2C322E 0deg,
    #181C1A 90deg,
    #2F3632 180deg,
    #141816 270deg,
    #2C322E 360deg
  );
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow:
    0 5px 12px rgba(0, 0, 0, 0.85),
    inset 0 1px 1px rgba(255, 255, 255, 0.14);
  display: flex;
  align-items: center;
  justify-content: center;
}

.knob-inner {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: radial-gradient(circle at 32% 28%, #3A423D 0%, #1C211E 68%, #101412 100%);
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
  gap: 10px;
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

/* Tall 4-Column VU Meter */
.vu-well {
  width: 74px;
  height: 70px;
  padding: 5px 6px;
  background: #060A07;
  border: 1px solid rgba(34, 197, 94, 0.22);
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

.vu-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 70px;
  font-family: var(--font-mono);
  font-size: 8.5px;
  font-weight: 700;
  color: var(--c-text-3);
  line-height: 1;
}

.vu-peak-tag {
  color: var(--c-accent);
  opacity: 0.85;
}

/* ─── MODULE 2 (CENTER): Recessed VFD + Hardware Keys ─── */
.deck-center {
  flex-direction: column;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 18px;
}

.vfd-frame {
  background: #0B0D0C;
  border-radius: 6px;
  padding: 2px;
  border: 1px solid rgba(0, 0, 0, 0.85);
  box-shadow:
    inset 0 2px 6px rgba(0, 0, 0, 0.95),
    0 1px 0 rgba(255, 255, 255, 0.08);
}

.vfd-screen {
  position: relative;
  height: 64px;
  background: radial-gradient(ellipse at 36% 45%, #0D2014 0%, #060A07 76%);
  border: 1px solid rgba(34, 197, 94, 0.28);
  border-radius: 4px;
  padding: 6px 12px;
  display: flex;
  align-items: center;
  gap: 14px;
  cursor: pointer;
  overflow: hidden;
  box-shadow:
    inset 0 4px 12px rgba(0, 0, 0, 0.85),
    0 0 14px rgba(0, 230, 118, 0.05);
}

.vfd-glass-glare {
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.055) 0%, transparent 48%);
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
  gap: 4px;
  z-index: 1;
}

.waveform-container {
  position: relative;
  height: 30px;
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
  box-shadow: 0 0 6px rgba(0, 230, 118, 0.85);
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
  color: #00E676;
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
  color: #4ADE80;
  text-shadow: 0 0 8px rgba(0, 230, 118, 0.4);
}

.vfd-timer-sep {
  opacity: 0.5;
}

.vfd-timer-total {
  color: rgba(0, 230, 118, 0.72);
}

/* Cassette Window inside VFD */
.vfd-cassette-bay {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 14px;
  height: 100%;
  padding: 0 8px 0 14px;
  margin-right: -4px;
  border-left: 1px solid rgba(34, 197, 94, 0.24);
  background: radial-gradient(ellipse at center, rgba(16, 48, 26, 0.45) 0%, rgba(4, 10, 6, 0.75) 100%);
  flex-shrink: 0;
  z-index: 1;
}

.cassette-tape-bridge {
  position: absolute;
  left: 34px;
  right: 26px;
  height: 1.5px;
  background: rgba(0, 230, 118, 0.4);
  box-shadow: 0 0 6px rgba(0, 230, 118, 0.35);
  pointer-events: none;
}

.cassette-tape-bridge.top { top: 9px; }
.cassette-tape-bridge.bottom { bottom: 9px; }

.cassette-reel {
  width: 44px;
  height: 44px;
  animation: reel-spin 3s linear infinite;
  animation-play-state: paused;
  will-change: transform;
  filter: drop-shadow(0 0 6px rgba(0, 230, 118, 0.35));
}

.vfd-cassette-bay.spinning .cassette-reel {
  animation-play-state: running;
  filter: drop-shadow(0 0 10px rgba(0, 230, 118, 0.55));
}

@keyframes reel-spin {
  to { transform: rotate(360deg); }
}

.reel-outer {
  fill: #07150C;
  stroke: rgba(0, 230, 118, 0.65);
  stroke-width: 1.5;
}

.reel-tape {
  fill: rgba(34, 197, 94, 0.16);
  stroke: rgba(34, 197, 94, 0.42);
  stroke-width: 1.2;
}

.reel-ring {
  fill: none;
  stroke: rgba(0, 230, 118, 0.32);
  stroke-width: 1;
  stroke-dasharray: 4 3;
}

.reel-hub {
  fill: #0B2614;
  stroke: #00E676;
  stroke-width: 1.6;
}

.reel-spokes {
  stroke: #4ADE80;
  stroke-width: 2;
  stroke-linecap: round;
}

.reel-pin {
  fill: #86EFAC;
}

/* ─── Grouped Tactile Hardware Keys (Constrained Proportions) ─── */
.deck-keys-row {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 18px;
  width: 100%;
  min-width: 0;
}

.transport-group {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 0 1 auto;
  min-width: 0;
}

.dsp-group {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 0 1 auto;
  min-width: 0;
}

.hw-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 29px;
  padding: 0 8px;
  border-radius: 5px;
  background: linear-gradient(180deg, #2A302C 0%, #1B201D 100%);
  border: 1px solid rgba(0, 0, 0, 0.8);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.14),
    0 2px 4px rgba(0, 0, 0, 0.6);
  color: var(--c-text-2);
  cursor: pointer;
  transition: background 0.1s ease, color 0.1s ease, box-shadow 0.08s ease, transform 0.08s ease;
}

.hw-key {
  flex: 1 1 56px;
  min-width: 48px;
  max-width: 68px;
  width: 58px;
}

.hw-btn:hover {
  background: linear-gradient(180deg, #323934 0%, #222824 100%);
  color: var(--c-text-1);
}

.hw-btn:active {
  transform: translateY(1px);
  background: linear-gradient(180deg, #171A18 0%, #111412 100%);
  box-shadow: inset 0 2px 5px rgba(0, 0, 0, 0.88);
}

.hw-btn.active {
  color: #00E676;
  border-color: rgba(34, 197, 94, 0.48);
  box-shadow:
    inset 0 1px 0 rgba(0, 230, 118, 0.2),
    0 2px 6px rgba(0, 0, 0, 0.6),
    0 0 8px rgba(0, 230, 118, 0.18);
}

.hw-play-btn {
  flex: 1.2 1 74px;
  min-width: 62px;
  max-width: 78px;
  width: 74px;
  background: linear-gradient(180deg, #2EE66B 0%, #22C55E 48%, #16A34A 100%);
  color: #041208;
  border-color: rgba(0, 0, 0, 0.78);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.45),
    0 2px 10px rgba(0, 230, 118, 0.36);
}

.hw-play-btn:hover {
  background: linear-gradient(180deg, #4ADE80 0%, #22C55E 55%, #16A34A 100%);
  color: #041208;
}

.hw-play-btn:active {
  transform: translateY(1px);
  background: linear-gradient(180deg, #16A34A 0%, #15803D 100%);
  box-shadow: inset 0 2px 5px rgba(0, 0, 0, 0.5);
  color: #041208;
}

.play-offset {
  margin-left: 1px;
}

.hw-labeled-btn {
  flex: 1 1 60px;
  min-width: 50px;
  max-width: 68px;
  width: 62px;
  position: relative;
  flex-direction: column;
  gap: 2px;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--c-text-2);
}

.hw-labeled-btn.active {
  color: var(--c-text-1);
}

.hw-led-bar {
  width: 16px;
  height: 2.5px;
  border-radius: 2px;
  background: #303733;
  box-shadow: inset 0 1px 1px rgba(0, 0, 0, 0.7);
  transition: background-color 0.15s ease, box-shadow 0.15s ease;
}

.hw-led-bar.on {
  background: #00E676;
  box-shadow: 0 0 7px #00E676;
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

/* ─── MODULE 3 (RIGHT): Large Cover + Info + Aligned Utility Keys ─── */
.deck-right {
  flex-direction: column;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 16px;
}

.deck-track-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  cursor: pointer;
  min-width: 0;
  height: 64px;
}

.deck-mini-cover {
  width: 64px;
  height: 64px;
  border-radius: 6px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.12);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.55);
}

.deck-mini-cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.deck-cover-initials {
  font-size: 18px;
  font-weight: 700;
  color: var(--c-text-1);
}

.deck-track-text {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.deck-track-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--c-text-1);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.25;
}

.deck-track-artist {
  font-size: 12px;
  color: var(--c-text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.deck-quality-badge {
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  margin-top: 3px;
  padding: 2px 6px;
  border-radius: 3px;
  background: rgba(34, 197, 94, 0.14);
  border: 1px solid rgba(34, 197, 94, 0.4);
  color: #00E676;
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.05em;
  white-space: nowrap;
}

.deck-utilities {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  width: 100%;
}

.hw-util-btn {
  width: 100%;
  height: 29px;
}

.hw-util-btn.muted {
  color: var(--c-text-3);
  opacity: 0.7;
}

/* ─── Container-Aware Responsive Breakpoints (adapts smoothly to sidebar collapse) ─── */
@container workspace (max-width: 980px) {
  .desktop-player {
    grid-template-columns: 190px minmax(0, 1fr) 236px;
  }

  .deck-left {
    padding: 8px 12px;
    gap: 10px;
  }

  .deck-center {
    padding: 9px 12px;
  }

  .deck-right {
    padding: 9px 12px;
  }

  .vu-well {
    width: 60px;
  }

  .vu-footer {
    width: 56px;
  }

  .vfd-cassette-bay {
    gap: 8px;
    padding-left: 10px;
  }

  .cassette-reel {
    width: 34px;
    height: 34px;
  }

  .deck-keys-row {
    gap: 10px;
  }

  .hw-key {
    width: 48px;
    min-width: 38px;
  }

  .hw-play-btn {
    width: 60px;
    min-width: 48px;
  }

  .hw-labeled-btn {
    width: 52px;
    min-width: 44px;
  }
}

@container workspace (max-width: 780px) {
  .desktop-player {
    grid-template-columns: 98px minmax(0, 1fr) 172px;
  }

  .vu-unit,
  .vfd-cassette-bay {
    display: none;
  }

  .deck-left {
    justify-content: center;
    padding: 8px 10px;
  }

  .deck-mini-cover {
    width: 50px;
    height: 50px;
  }

  .hw-key {
    width: 40px;
    min-width: 34px;
  }

  .hw-play-btn {
    width: 50px;
    min-width: 44px;
  }

  .hw-labeled-btn {
    width: 44px;
    min-width: 40px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .cassette-reel,
  .vfd-marquee-track.scrolling {
    animation: none !important;
  }
}
</style>
