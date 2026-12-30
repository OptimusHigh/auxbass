<template>
  <header class="dj-console-header">
    <!-- Left: Brand & Model + Power/On Air Status -->
    <div class="header-left">
      <div class="brand-badge">
        <span class="brand-name">AUX-BASS</span>
        <span class="model-name">DJX-4000</span>
      </div>

      <div class="on-air-status" :class="{ active: isPlaying }">
        <span class="status-led"></span>
        <span class="status-label">{{ isPlaying ? 'ON AIR' : 'STANDBY' }}</span>
      </div>

      <!-- Master context badge -->
      <div v-if="contextTitle" class="context-rack-badge" :title="contextTitle">
        <span class="rack-type">{{ contextTypeLabel }}</span>
        <span class="rack-name">{{ contextTitle }}</span>
      </div>
    </div>

    <!-- Center: Master Stereo VU-Meter -->
    <div class="header-center">
      <div class="vu-meter-unit" :class="{ active: isPlaying }" title="Master Output VU Meter">
        <div class="vu-label">L</div>
        <div class="vu-channel">
          <span class="vu-led green" v-for="n in 5" :key="`l-g-${n}`"></span>
          <span class="vu-led yellow" v-for="n in 2" :key="`l-y-${n}`"></span>
          <span class="vu-led red"></span>
        </div>
        <div class="vu-divider">MASTER PEAK</div>
        <div class="vu-channel">
          <span class="vu-led green" v-for="n in 5" :key="`r-g-${n}`"></span>
          <span class="vu-led yellow" v-for="n in 2" :key="`r-y-${n}`"></span>
          <span class="vu-led red"></span>
        </div>
        <div class="vu-label">R</div>
      </div>
    </div>

    <!-- Right: Standby / Power Button -->
    <div class="header-right">
      <button 
        class="power-btn" 
        @click="$emit('close')" 
        title="Свернуть консоль (Esc)"
        aria-label="Свернуть"
      >
        <span class="power-led"></span>
        <span class="btn-text">EJECT</span>
        <span class="key-hint">ESC</span>
      </button>
    </div>
  </header>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  isPlaying: Boolean,
  contextInfo: Object,
  track: Object
})

defineEmits(['close'])

const contextTypeLabel = computed(() => {
  if (!props.contextInfo?.type) return 'SOURCE'
  const typeMap = {
    playlist: 'CRATE',
    album: 'ALBUM',
    artist: 'ARTIST',
    favorites: 'FAVORITES',
    channel: 'CHANNEL',
    history: 'HISTORY'
  }
  return typeMap[props.contextInfo.type.toLowerCase()] || props.contextInfo.type.toUpperCase()
})

const contextTitle = computed(() => {
  if (props.contextInfo?.name) return props.contextInfo.name
  if (props.track?.album_title) return props.track.album_title
  return ''
})
</script>

<style scoped>
.dj-console-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 24px;
  background: var(--chassis-bg, linear-gradient(180deg, #2A2A2A 0%, #1D1D1D 48%, #141414 100%));
  border-bottom: 2px solid var(--c-bg-0, #0C0C0C);
  box-shadow: 
    inset 0 1px 0 rgba(255, 255, 255, 0.08),
    0 4px 12px rgba(0, 0, 0, 0.6);
  position: relative;
  z-index: 10;
  flex-shrink: 0;
  user-select: none;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 16px;
}

.brand-badge {
  display: flex;
  align-items: baseline;
  gap: 6px;
  padding: 4px 10px;
  background: var(--vfd-bg, #050A07);
  border-radius: var(--r-xs);
  border: 1px solid rgba(255, 255, 255, 0.06);
  box-shadow: inset 1px 1px 3px rgba(0, 0, 0, 0.8);
}

.brand-name {
  font-size: 11px;
  font-weight: 900;
  letter-spacing: 1.5px;
  color: var(--c-accent);
}

.model-name {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 1px;
  color: var(--c-text-3);
  font-family: var(--font-mono, monospace);
}

.on-air-status {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 4px 10px;
  border-radius: var(--r-xs);
  background: var(--vfd-bg, #050A07);
  border: var(--border-subtle);
}

.status-led {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #3a1515;
  transition: all 0.2s ease;
}

.status-label {
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 1px;
  color: var(--c-text-3);
  font-family: var(--font-mono, monospace);
}

.on-air-status.active {
  border-color: rgba(239, 68, 68, 0.3);
}

.on-air-status.active .status-led {
  background: #ef4444;
  box-shadow: 0 0 10px #ef4444;
  animation: ledPulse 1.2s infinite alternate;
}

.on-air-status.active .status-label {
  color: #ff6b6b;
}

@keyframes ledPulse {
  0% { opacity: 0.7; }
  100% { opacity: 1; }
}

.context-rack-badge {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 12px;
  background: var(--c-bg-2, #1B1B1B);
  border-radius: var(--r-xs);
  border: var(--border-subtle);
  max-width: 260px;
}

.rack-type {
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 1px;
  color: var(--c-accent);
  font-family: var(--font-mono, monospace);
}

.rack-name {
  font-size: 11px;
  font-weight: 600;
  color: var(--c-text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Center: VU Meter */
.header-center {
  display: flex;
  align-items: center;
}

.vu-meter-unit {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 14px;
  background: var(--vfd-bg, #050A07);
  border-radius: var(--r-xs);
  border: var(--vfd-border, 1px solid rgba(34, 197, 94, 0.24));
  box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.9);
}

.vu-label {
  font-size: 10px;
  font-weight: 800;
  color: var(--c-text-3);
  font-family: var(--font-mono, monospace);
}

.vu-divider {
  font-size: 8px;
  font-weight: 800;
  letter-spacing: 1px;
  color: var(--c-text-3);
  font-family: var(--font-mono, monospace);
  padding: 0 4px;
}

.vu-channel {
  display: flex;
  align-items: center;
  gap: 3px;
}

.vu-led {
  width: 5px;
  height: 10px;
  border-radius: 1px;
  background: var(--c-bg-3, #242424);
  transition: all 0.1s ease;
}

.vu-meter-unit.active .vu-led.green {
  animation: vuGreen 0.35s infinite alternate ease-in-out;
}

.vu-meter-unit.active .vu-led.yellow {
  animation: vuYellow 0.5s infinite alternate ease-in-out;
}

.vu-meter-unit.active .vu-led.red {
  animation: vuRed 0.8s infinite alternate ease-in-out;
}

.vu-channel .vu-led:nth-child(1) { animation-delay: 0.05s; }
.vu-channel .vu-led:nth-child(2) { animation-delay: 0.12s; }
.vu-channel .vu-led:nth-child(3) { animation-delay: 0.08s; }
.vu-channel .vu-led:nth-child(4) { animation-delay: 0.18s; }
.vu-channel .vu-led:nth-child(5) { animation-delay: 0.22s; }
.vu-channel .vu-led:nth-child(6) { animation-delay: 0.15s; }
.vu-channel .vu-led:nth-child(7) { animation-delay: 0.28s; }

@keyframes vuGreen {
  0% { background: #0B1910; }
  100% { background: var(--c-accent); box-shadow: 0 0 6px var(--c-accent-glow); }
}

@keyframes vuYellow {
  0% { background: #0F2316; }
  100% { background: var(--c-accent-bright); box-shadow: 0 0 6px rgba(0, 230, 118, 0.8); }
}

@keyframes vuRed {
  0% { background: #142D1D; }
  100% { background: var(--c-accent-light); box-shadow: 0 0 8px rgba(52, 245, 140, 0.9); }
}

/* Right: Power/Eject */
.header-right {
  display: flex;
  align-items: center;
}

.power-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  background: var(--rubber-bg, linear-gradient(180deg, #2E2E2E 0%, #1F1F1F 100%));
  border: 1px solid rgba(0, 0, 0, 0.85);
  border-radius: var(--r-xs);
  color: var(--c-text-2);
  cursor: pointer;
  box-shadow: 
    0 2px 4px rgba(0, 0, 0, 0.6),
    inset 0 1px 0 rgba(255, 255, 255, 0.1);
  transition: all 0.15s ease;
}

.power-btn:hover {
  background: linear-gradient(180deg, #363636 0%, #242424 100%);
  color: var(--c-text-1);
  border-color: rgba(255, 255, 255, 0.14);
}

.power-btn:active {
  transform: translateY(1px);
  box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.8);
}

.power-led {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #ff4444;
  box-shadow: 0 0 6px #ff4444;
}

.btn-text {
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 1px;
}

.key-hint {
  font-size: 9px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: 3px;
  background: rgba(0, 0, 0, 0.5);
  color: var(--c-text-3);
  font-family: var(--font-mono, monospace);
  border: 1px solid rgba(255, 255, 255, 0.05);
}
</style>
