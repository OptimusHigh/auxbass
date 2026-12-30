<template>
  <div
    class="vfd-segment-bar"
    ref="displayRef"
    @mouseenter="onHover(true)"
    @mouseleave="onHover(false)"
    :title="text"
  >
    <div class="vfd-mesh-overlay" aria-hidden="true"></div>
    <span
      v-if="showWifiOff"
      class="vfd-net-icon"
      :class="{ pulse: networkReconnecting }"
      :title="networkStatusTitle"
    >
      <WifiOff :size="12" />
    </span>
    <canvas ref="canvasRef" class="vfd-segment-canvas"></canvas>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { WifiOff } from 'lucide-vue-next'
import { SEGMENTS, encodeString, getRandomGlitchMask } from '@/utils/segmentFont16'

const props = defineProps({
  text: {
    type: String,
    default: 'TG PLAYER',
  },
  timeText: {
    type: String,
    default: '0:00|0:00',
  },
  isPlaying: {
    type: Boolean,
    default: false,
  },
  showWifiOff: {
    type: Boolean,
    default: false,
  },
  networkReconnecting: {
    type: Boolean,
    default: false,
  },
  networkStatusTitle: {
    type: String,
    default: '',
  },
})

// 16-Segment Vector Path coordinates (viewBox 0 0 16 22)
const SEGMENT_PATHS = {
  A1: 'M 2.0 1.4 L 7.5 1.4 L 6.6 3.3 L 3.1 3.3 Z',
  A2: 'M 8.5 1.4 L 14.0 1.4 L 12.9 3.3 L 9.4 3.3 Z',
  F:  'M 1.4 2.1 L 3.3 3.7 L 3.3 9.6 L 1.4 10.5 Z',
  B:  'M 14.6 2.1 L 14.6 10.5 L 12.7 9.6 L 12.7 3.7 Z',
  G1: 'M 2.4 11.0 L 3.5 10.1 L 7.4 10.1 L 6.8 11.9 L 3.5 11.9 Z',
  G2: 'M 8.6 10.1 L 12.5 10.1 L 13.6 11.0 L 12.5 11.9 L 9.2 11.9 Z',
  E:  'M 1.4 11.5 L 3.3 12.4 L 3.3 18.3 L 1.4 19.9 Z',
  C:  'M 14.6 11.5 L 14.6 19.9 L 12.7 18.3 L 12.7 12.4 Z',
  D1: 'M 3.1 18.7 L 6.6 18.7 L 7.5 20.6 L 2.0 20.6 Z',
  D2: 'M 9.4 18.7 L 12.9 18.7 L 14.0 20.6 L 8.5 20.6 Z',
  J:  'M 7.3 3.6 L 8.7 3.6 L 8.7 9.8 L 7.3 9.8 Z',
  M:  'M 7.3 12.2 L 8.7 12.2 L 8.7 18.4 L 7.3 18.4 Z',
  H:  'M 3.8 4.2 L 5.0 3.7 L 7.1 9.4 L 5.9 9.9 Z',
  K:  'M 11.0 3.7 L 12.2 4.2 L 10.1 9.9 L 8.9 9.4 Z',
  L:  'M 5.9 12.1 L 7.1 12.6 L 5.0 18.3 L 3.8 17.8 Z',
  N:  'M 8.9 12.6 L 10.1 12.1 L 12.2 17.8 L 11.0 18.3 Z',
}

let MATRIX_SEG_ENTRIES = null
let ALL_SEG_ENTRIES = null

const initPathObjects = () => {
  if (ALL_SEG_ENTRIES || typeof Path2D === 'undefined') return
  MATRIX_SEG_ENTRIES = Object.entries(SEGMENT_PATHS).map(([key, d]) => [
    SEGMENTS[key],
    new Path2D(d),
  ])
  const dp = new Path2D()
  dp.arc(14.8, 19.6, 1.05, 0, Math.PI * 2)
  const dot = new Path2D()
  dot.arc(8.0, 11.0, 1.55, 0, Math.PI * 2)
  const colon = new Path2D()
  colon.arc(8.0, 7.2, 1.4, 0, Math.PI * 2)
  colon.moveTo(9.4, 14.8)
  colon.arc(8.0, 14.8, 1.4, 0, Math.PI * 2)
  ALL_SEG_ENTRIES = [
    ...MATRIX_SEG_ENTRIES,
    [SEGMENTS.DP, dp],
    [SEGMENTS.DOT, dot],
    [SEGMENTS.COLON, colon],
  ]
}

const displayRef = ref(null)
const canvasRef = ref(null)
const marqueeCells = ref(24)
const isHovered = ref(false)
const marqueeOffset = ref(0)
const marqueeDwell = ref(8)
const isGlitching = ref(false)
const glitchMasks = ref([])
const glitchProgress = ref(0)

const reducedMotion = () =>
  typeof window !== 'undefined' &&
  window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches

// Compute dynamic cell pitch so both marquee text and right-aligned timer stay sharp without overlap
const getLayoutMetrics = (w, h) => {
  const cellH = Math.max(14, Math.min(18.5, h - 2))
  const scale = cellH / 22
  const cellW = 16 * scale
  const gap = 2.0
  const pitch = cellW + gap
  const timeLen = (props.timeText || '0:00|0:00').length
  const timeBlockW = timeLen * pitch - gap
  const timeStartX = Math.max(0, w - timeBlockW - 2)
  const sepX = timeStartX - 10
  const availLeftW = Math.max(0, sepX - 10)
  const leftCells = Math.max(4, Math.floor((availLeftW + gap) / pitch))
  return { cellH, scale, cellW, gap, pitch, timeLen, timeBlockW, timeStartX, sepX, leftCells }
}

const updateCellCount = () => {
  const canvas = canvasRef.value
  if (!canvas) return
  const w = canvas.clientWidth
  const h = canvas.clientHeight
  if (w <= 0 || h <= 0) return
  const { leftCells } = getLayoutMetrics(w, h)
  if (marqueeCells.value !== leftCells) {
    marqueeCells.value = leftCells
  }
}

const visibleLeftMasks = computed(() => {
  const count = marqueeCells.value
  const raw = (props.text || '').trim()
  if (!raw) return new Array(count).fill(0)

  let slice = raw
  if (raw.length > count && !reducedMotion()) {
    const loopStr = `${raw}   •   `
    const start = marqueeOffset.value % loopStr.length
    let out = ''
    for (let i = 0; i < count; i++) {
      out += loopStr[(start + i) % loopStr.length]
    }
    slice = out
  }

  const baseMasks = encodeString(slice, count)
  if (isGlitching.value && glitchMasks.value.length === count) {
    const resolved = Math.floor((glitchProgress.value / 100) * count)
    return baseMasks.map((m, idx) => (idx < resolved ? m : (glitchMasks.value[idx] ?? m)))
  }
  return baseMasks
})

const rightTimeMasks = computed(() => {
  const str = props.timeText || '0:00|0:00'
  return encodeString(str, str.length)
})

let drawRafId = null
const scheduleDraw = () => {
  if (drawRafId) return
  drawRafId = requestAnimationFrame(() => {
    drawRafId = null
    drawVfd()
  })
}

const drawCellPass = (ctx, masks, startX, startY, pitch, scale, skewTan, drawActive) => {
  const count = masks.length
  const entries = drawActive ? ALL_SEG_ENTRIES : MATRIX_SEG_ENTRIES
  for (let i = 0; i < count; i++) {
    const mask = masks[i]
    if (drawActive && !mask) continue
    ctx.save()
    ctx.translate(startX + i * pitch, startY)
    ctx.transform(1, 0, skewTan, 1, 0, 0)
    ctx.scale(scale, scale)
    for (let s = 0; s < entries.length; s++) {
      const [bit, path] = entries[s]
      const isOn = (mask & bit) !== 0
      if (drawActive ? isOn : !isOn) {
        ctx.fill(path)
      }
    }
    ctx.restore()
  }
}

const drawVfd = () => {
  const canvas = canvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  initPathObjects()
  if (!ALL_SEG_ENTRIES) return

  const dpr = window.devicePixelRatio || 1
  const w = canvas.clientWidth
  const h = canvas.clientHeight
  if (w <= 0 || h <= 0) return

  const targetW = Math.round(w * dpr)
  const targetH = Math.round(h * dpr)
  if (canvas.width !== targetW || canvas.height !== targetH) {
    canvas.width = targetW
    canvas.height = targetH
  }

  ctx.save()
  ctx.scale(dpr, dpr)
  ctx.clearRect(0, 0, w, h)

  const { cellH, scale, pitch, timeStartX, sepX } = getLayoutMetrics(w, h)
  const leftMasks = visibleLeftMasks.value
  const timeMasks = rightTimeMasks.value
  const startY = (h - cellH) / 2
  const skewTan = -0.085 // Subtle VFD italic slant for maximum readability

  // Clip helper so skewed marquee characters never touch separator/timer
  const drawClippedLeft = (drawActive) => {
    ctx.save()
    ctx.beginPath()
    ctx.rect(0, 0, Math.max(0, sepX - 4), h)
    ctx.clip()
    drawCellPass(ctx, leftMasks, 2, startY, pitch, scale, skewTan, drawActive)
    ctx.restore()
  }

  const getVfdColors = () => {
    if (typeof window === 'undefined') {
      return { bright: '#00E676', light: '#34F58C' }
    }
    const styles = getComputedStyle(document.documentElement)
    return {
      bright: styles.getPropertyValue('--c-accent-bright').trim() || '#00E676',
      light: styles.getPropertyValue('--c-accent-light').trim() || '#34F58C',
    }
  }
  const vfdColors = getVfdColors()

  // PASS 1: Dim ghost inactive segments across both track readout & timer
  ctx.fillStyle = 'rgba(0, 230, 118, 0.08)'
  drawClippedLeft(false)
  drawCellPass(ctx, timeMasks, timeStartX, startY, pitch, scale, skewTan, false)

  // Subtle vertical separator glow between metadata and timer
  if (sepX > 40) {
    ctx.fillStyle = 'rgba(0, 230, 118, 0.18)'
    ctx.fillRect(sepX, startY + 2, 1, cellH - 4)
  }

  // PASS 2: Green phosphor glow layer
  ctx.shadowColor = isHovered.value
    ? 'rgba(0, 230, 118, 0.85)'
    : 'rgba(0, 230, 118, 0.65)'
  ctx.shadowBlur = (isHovered.value ? 6 : 4.5) * dpr
  ctx.fillStyle = isHovered.value ? vfdColors.light : vfdColors.bright
  drawClippedLeft(true)

  ctx.fillStyle = vfdColors.light
  drawCellPass(ctx, timeMasks, timeStartX, startY, pitch, scale, skewTan, true)

  // PASS 3: Bright VFD filament inner core (slightly translucent so segments stay crisp)
  ctx.shadowBlur = 0
  ctx.fillStyle = 'rgba(209, 255, 224, 0.78)'
  drawClippedLeft(true)
  drawCellPass(ctx, timeMasks, timeStartX, startY, pitch, scale, skewTan, true)

  ctx.restore()
}

// Glitch decode transition on track change
let glitchAnimId = null
let lastGlitchTime = 0

const stepGlitch = (now) => {
  if (!isGlitching.value) {
    glitchAnimId = null
    return
  }
  if (now - lastGlitchTime >= 35) {
    lastGlitchTime = now
    glitchProgress.value += 20
    for (let i = 0; i < glitchMasks.value.length; i++) {
      if (Math.random() > 0.35) {
        glitchMasks.value[i] = getRandomGlitchMask()
      }
    }
    if (glitchProgress.value >= 100) {
      isGlitching.value = false
      glitchAnimId = null
      scheduleDraw()
      return
    }
    scheduleDraw()
  }
  glitchAnimId = requestAnimationFrame(stepGlitch)
}

const triggerGlitch = () => {
  if (reducedMotion()) {
    scheduleDraw()
    return
  }
  isGlitching.value = true
  glitchProgress.value = 0
  glitchMasks.value = Array.from({ length: marqueeCells.value }, () => getRandomGlitchMask())
  lastGlitchTime = performance.now()
  if (!glitchAnimId) {
    glitchAnimId = requestAnimationFrame(stepGlitch)
  }
}

const onHover = (hovering) => {
  isHovered.value = hovering
  scheduleDraw()
}

let resizeObserver = null
let marqueeTimer = null

const syncMarqueeTimer = () => {
  if (marqueeTimer) {
    clearInterval(marqueeTimer)
    marqueeTimer = null
  }
  const needsScroll = props.isPlaying && (props.text || '').trim().length > marqueeCells.value && !reducedMotion()
  if (!needsScroll) return

  marqueeTimer = setInterval(() => {
    if (isHovered.value) return
    if (marqueeDwell.value > 0) {
      marqueeDwell.value--
      return
    }
    const loopLen = (props.text || '').trim().length + 7
    marqueeOffset.value = (marqueeOffset.value + 1) % loopLen
    if (marqueeOffset.value === 0) {
      marqueeDwell.value = 8
    }
    scheduleDraw()
  }, 210)
}

watch(
  () => props.text,
  () => {
    marqueeOffset.value = 0
    marqueeDwell.value = 8
    triggerGlitch()
    syncMarqueeTimer()
  }
)

watch(
  () => props.timeText,
  () => {
    scheduleDraw()
  }
)

watch(
  () => [props.isPlaying, marqueeCells.value],
  () => {
    syncMarqueeTimer()
    scheduleDraw()
  }
)

onMounted(() => {
  initPathObjects()
  updateCellCount()
  scheduleDraw()
  syncMarqueeTimer()

  if (displayRef.value && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => {
      updateCellCount()
      syncMarqueeTimer()
      scheduleDraw()
    })
    resizeObserver.observe(displayRef.value)
  }
})

onUnmounted(() => {
  if (resizeObserver) {
    resizeObserver.disconnect()
    resizeObserver = null
  }
  if (marqueeTimer) {
    clearInterval(marqueeTimer)
    marqueeTimer = null
  }
  if (glitchAnimId) {
    cancelAnimationFrame(glitchAnimId)
    glitchAnimId = null
  }
  if (drawRafId) {
    cancelAnimationFrame(drawRafId)
    drawRafId = null
  }
})
</script>

<style scoped>
.vfd-segment-bar {
  position: relative;
  display: flex;
  align-items: center;
  gap: 6px;
  height: 22px;
  width: 100%;
  min-width: 0;
  overflow: hidden;
  user-select: none;
}

.vfd-mesh-overlay {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(0, 230, 118, 0.025) 1px, transparent 1px),
    linear-gradient(90deg, rgba(0, 230, 118, 0.025) 1px, transparent 1px);
  background-size: 3px 3px;
  pointer-events: none;
  z-index: 2;
}

.vfd-net-icon {
  display: inline-flex;
  align-items: center;
  color: var(--c-error);
  flex-shrink: 0;
  z-index: 3;
}

.vfd-net-icon.pulse {
  animation: vfd-net-pulse 1.5s ease-in-out infinite;
}

@keyframes vfd-net-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.3; }
}

.vfd-segment-canvas {
  flex: 1;
  min-width: 0;
  width: 100%;
  height: 100%;
  display: block;
  position: relative;
  z-index: 1;
}
</style>
