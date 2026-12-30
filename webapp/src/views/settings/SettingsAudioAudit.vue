<template>
  <section id="audio-audit" class="settings-section">
    <div class="section-header">
      <h2>
        <AudioLines :size="18" />
        <span>Проверка аудио</span>
      </h2>
      <span v-if="audit.status !== 'idle'" class="status-pill" :class="{ has_issues: audit.mismatches.length > 0 }">
        {{ statusLabel }}
      </span>
    </div>

    <div class="settings-card audit-card">
      <div class="audit-toolbar">
        <div class="audit-summary">
          <template v-if="audit.status === 'idle'">
            Сверка звуковой дорожки с названием и исполнителем через Shazam
          </template>
          <template v-else-if="audit.status === 'running'">
            Проверено {{ audit.processed }} из {{ audit.total }} треков • совпало {{ audit.matched }} • не распознано {{ audit.unrecognized }}
          </template>
          <template v-else-if="audit.status === 'error'">
            Ошибка проверки: {{ audit.error_message || 'неизвестный сбой' }}
          </template>
          <template v-else>
            Проверено {{ audit.processed }} из {{ audit.total }} • совпало {{ audit.matched }} • не распознано {{ audit.unrecognized }} • расхождений {{ audit.mismatches.length }}
          </template>
        </div>

        <div v-if="audit.status === 'running' && audit.total > 0" class="audit-progress-track">
          <div class="audit-progress-fill" :style="{ width: `${progressPercent}%` }"></div>
        </div>

        <label class="audit-scope-toggle">
          <input v-model="includeAll" type="checkbox" :disabled="audit.status === 'running'" />
          <span>Проверять всю медиатеку, включая загруженные вручную</span>
        </label>

        <div class="audit-toolbar-btns">
          <button
            v-if="audit.status !== 'running'"
            class="neu-btn-primary audit-scan-btn"
            :disabled="isStarting"
            @click="startAudit(audit.status === 'completed')"
          >
            <RefreshCw :size="14" :class="{ 'spin-anim': isStarting }" />
            <span>{{ audit.status === 'completed' ? 'Проверить заново' : audit.status === 'cancelled' ? 'Продолжить проверку' : 'Проверить аудио' }}</span>
          </button>

          <button
            v-else
            class="neu-btn-secondary audit-stop-btn"
            :disabled="isStopping"
            @click="stopAudit"
          >
            <Square :size="14" />
            <span>{{ isStopping ? 'Остановка...' : 'Остановить' }}</span>
          </button>
        </div>
      </div>

      <div v-if="audit.mismatches.length > 0" class="audit-list">
        <div
          v-for="(item, idx) in audit.mismatches"
          :key="item.track_id"
          class="audit-item-card"
        >
          <div class="audit-item-main">
            <button
              type="button"
              class="audit-play-btn"
              title="Прослушать"
              @click="playItem(item, idx)"
            >
              <Play :size="13" fill="currentColor" />
            </button>

            <div class="audit-item-info">
              <div class="audit-db-line">
                <span class="audit-label">В базе:</span>
                <span class="audit-track-name">{{ item.artist }} — {{ item.title }}</span>
              </div>
              <div class="audit-shazam-line">
                <span class="audit-label warn">Shazam:</span>
                <span class="audit-shazam-name">{{ item.shazam_artist }} — {{ item.shazam_title }}</span>
              </div>
            </div>
          </div>

          <div class="audit-item-actions">
            <button
              type="button"
              class="audit-action-btn primary"
              :disabled="busyTrackId === item.track_id"
              @click="renameItem(item, true)"
            >
              <Sparkles :size="13" />
              <span>{{ busyAction === 'rename_dl' && busyTrackId === item.track_id ? 'Обработка...' : 'Исправить и скачать нужный' }}</span>
            </button>

            <button
              type="button"
              class="audit-action-btn"
              v-smooth-size
              :disabled="busyTrackId === item.track_id"
              @click="renameItem(item, false)"
            >
              <Pencil :size="13" />
              <span>{{ busyAction === 'rename' && busyTrackId === item.track_id ? 'Сохранение...' : 'Переименовать' }}</span>
            </button>

            <button
              type="button"
              class="audit-action-btn"
              v-smooth-size
              :disabled="busyTrackId === item.track_id"
              @click="redownloadItem(item)"
            >
              <Download :size="13" />
              <span>{{ busyAction === 'redownload' && busyTrackId === item.track_id ? 'Загрузка...' : 'Заменить файл' }}</span>
            </button>

            <button
              type="button"
              class="audit-action-btn"
              :disabled="busyTrackId === item.track_id"
              @click="ignoreItem(item)"
            >
              <Check :size="13" />
              <span>Оставить</span>
            </button>

            <button
              type="button"
              class="audit-action-btn danger"
              :disabled="busyTrackId === item.track_id"
              @click="deleteItem(item)"
            >
              <Trash2 :size="13" />
              <span>Удалить</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { AudioLines, RefreshCw, Square, Play, Sparkles, Pencil, Download, Check, Trash2 } from 'lucide-vue-next'
import { tracksApi } from '@/api/client'
import { usePlayerStore } from '@/stores/player'
import { useLibraryStore } from '@/stores/library'
import { useUIStore } from '@/stores/ui'

const playerStore = usePlayerStore()
const libraryStore = useLibraryStore()
const uiStore = useUIStore()

const includeAll = ref(false)
const isStarting = ref(false)
const isStopping = ref(false)
const busyTrackId = ref(null)
const busyAction = ref(null)
let pollTimer = null

const audit = ref({
  status: 'idle',
  include_all: false,
  total: 0,
  processed: 0,
  matched: 0,
  unrecognized: 0,
  errors: 0,
  error_message: null,
  ignored_count: 0,
  mismatches: [],
})

const progressPercent = computed(() => {
  if (!audit.value.total) return 0
  return Math.min(100, Math.round((audit.value.processed / audit.value.total) * 100))
})

const statusLabel = computed(() => {
  if (audit.value.status === 'running') return `${progressPercent.value}%`
  if (audit.value.mismatches.length > 0) return `${audit.value.mismatches.length} расхождений`
  if (audit.value.status === 'completed') return 'Чисто'
  if (audit.value.status === 'cancelled') return 'Пауза'
  return 'Ошибка'
})

const stopPolling = () => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

const fetchStatus = async () => {
  try {
    const res = await tracksApi.getAudioAuditStatus()
    audit.value = res.data
    if (res.data.status === 'running' && !pollTimer) {
      pollTimer = setInterval(fetchStatus, 2500)
    } else if (res.data.status !== 'running') {
      stopPolling()
    }
  } catch (err) {
    console.error('Failed to fetch audio audit status:', err)
  }
}

const startAudit = async (rescan = false) => {
  isStarting.value = true
  try {
    const res = await tracksApi.startAudioAudit({
      include_all: includeAll.value,
      rescan,
    })
    audit.value = res.data
    if (res.data.status === 'running' && !pollTimer) {
      pollTimer = setInterval(fetchStatus, 2500)
    }
  } catch (err) {
    uiStore.showToast(err.response?.data?.detail || 'Не удалось запустить проверку', 'error')
  } finally {
    isStarting.value = false
  }
}

const stopAudit = async () => {
  isStopping.value = true
  try {
    const res = await tracksApi.stopAudioAudit()
    audit.value = res.data
    stopPolling()
  } catch (err) {
    uiStore.showToast('Не удалось остановить проверку', 'error')
  } finally {
    isStopping.value = false
  }
}

const playItem = (item, idx) => {
  const queue = audit.value.mismatches.map((m) => ({
    id: m.track_id,
    title: m.title,
    artist: m.artist,
    duration: m.duration,
    file_id: m.file_id,
  }))
  playerStore.playTrack(queue[idx], queue, idx)
}

const renameItem = async (item, downloadDesired) => {
  busyTrackId.value = item.track_id
  busyAction.value = downloadDesired ? 'rename_dl' : 'rename'
  try {
    await tracksApi.renameAudioAuditTrack(item.track_id, downloadDesired)
    audit.value.mismatches = audit.value.mismatches.filter((m) => m.track_id !== item.track_id)
    await libraryStore.fetchTracks({ refresh: true })
    uiStore.showToast(
      downloadDesired
        ? `Переименовано в «${item.shazam_title}» и скачан «${item.title}»`
        : `Трек переименован в «${item.shazam_title}»`,
      'success'
    )
  } catch (err) {
    uiStore.showToast(err.response?.data?.detail || 'Не удалось исправить трек', 'error')
  } finally {
    busyTrackId.value = null
    busyAction.value = null
  }
}

const redownloadItem = async (item) => {
  busyTrackId.value = item.track_id
  busyAction.value = 'redownload'
  try {
    await tracksApi.redownloadAudioAuditTrack(item.track_id)
    audit.value.mismatches = audit.value.mismatches.filter((m) => m.track_id !== item.track_id)
    await libraryStore.fetchTracks({ refresh: true })
    uiStore.showToast(`Трек «${item.title}» перекачан`, 'success')
  } catch (err) {
    uiStore.showToast(err.response?.data?.detail || 'Не удалось перекачать трек', 'error')
  } finally {
    busyTrackId.value = null
    busyAction.value = null
  }
}

const ignoreItem = async (item) => {
  busyTrackId.value = item.track_id
  busyAction.value = 'ignore'
  try {
    const res = await tracksApi.ignoreAudioAuditTrack(item.track_id)
    audit.value = res.data
    uiStore.showToast('Трек оставлен без изменений', 'info')
  } catch (err) {
    uiStore.showToast('Не удалось сохранить выбор', 'error')
  } finally {
    busyTrackId.value = null
    busyAction.value = null
  }
}

const deleteItem = async (item) => {
  busyTrackId.value = item.track_id
  busyAction.value = 'delete'
  try {
    await tracksApi.delete(item.track_id)
    audit.value.mismatches = audit.value.mismatches.filter((m) => m.track_id !== item.track_id)
    await libraryStore.fetchTracks({ refresh: true })
    uiStore.showToast(`Трек «${item.title}» удалён`, 'success')
  } catch (err) {
    uiStore.showToast('Не удалось удалить трек', 'error')
  } finally {
    busyTrackId.value = null
    busyAction.value = null
  }
}

onMounted(() => {
  fetchStatus()
})

onUnmounted(() => {
  stopPolling()
})
</script>

<style scoped>
.settings-section {
  margin-bottom: var(--sp-6);
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--sp-3);
}

.section-header h2 {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 1rem;
  font-weight: 700;
  color: var(--c-text-1, #ffffff);
  margin: 0;
}

.status-pill {
  padding: 4px 10px;
  font-size: 0.75rem;
  font-weight: 600;
  border-radius: 999px;
  background: var(--c-bg-2, #1a1a1a);
  color: var(--c-text-2, #b0b0b0);
  border: 1px solid rgba(255, 255, 255, 0.04);
}

.status-pill.has_issues {
  color: #f59e0b;
  border-color: rgba(245, 158, 11, 0.3);
  background: rgba(245, 158, 11, 0.1);
}

.audit-card {
  background: var(--c-bg-2, #1a1a1a);
  border: 1px solid rgba(255, 255, 255, 0.04);
  border-radius: var(--r-lg, 16px);
  padding: 16px;
  box-shadow: 5px 5px 10px var(--sh-dark, rgba(0, 0, 0, 0.5)),
    -3px -3px 6px var(--sh-light, rgba(255, 255, 255, 0.03));
}

.audit-toolbar {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.audit-summary {
  font-size: 0.85rem;
  color: var(--c-text-2, #b0b0b0);
  line-height: 1.4;
}

.audit-progress-track {
  width: 100%;
  height: 8px;
  border-radius: 999px;
  background: var(--c-bg-1, #121212);
  box-shadow: inset 2px 2px 4px var(--sh-inset-dark, rgba(0, 0, 0, 0.6)),
    inset -1px -1px 3px var(--sh-inset-light, rgba(255, 255, 255, 0.03));
  overflow: hidden;
}

.audit-progress-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--c-accent, #1db954), var(--c-secondary, #00bcd4));
  box-shadow: 0 0 10px var(--c-accent-glow, rgba(29, 185, 84, 0.4));
  transition: width 0.25s ease;
}

.audit-scope-toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 0.8rem;
  color: var(--c-text-2, #b0b0b0);
  cursor: pointer;
}

.audit-scope-toggle input {
  accent-color: var(--c-accent, #1db954);
}

.audit-toolbar-btns {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.audit-scan-btn,
.audit-stop-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 9px 15px;
  font-size: 0.82rem;
  font-weight: 600;
  border-radius: 10px;
  cursor: pointer;
  border: 1px solid rgba(255, 255, 255, 0.04);
  transition: all 0.15s ease;
}

.audit-scan-btn {
  background: var(--c-accent, #1db954);
  color: #ffffff;
  box-shadow: 0 0 12px var(--c-accent-glow, rgba(29, 185, 84, 0.35));
}

.audit-stop-btn {
  background: var(--c-bg-3, #222222);
  color: var(--c-text-1, #ffffff);
  box-shadow: 3px 3px 6px var(--sh-dark, rgba(0, 0, 0, 0.45)),
    -2px -2px 4px var(--sh-light, rgba(255, 255, 255, 0.03));
}

.audit-scan-btn:disabled,
.audit-stop-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.audit-list {
  margin-top: 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 460px;
  overflow-y: auto;
}

.audit-item-card {
  background: var(--c-bg-1, #121212);
  border: 1px solid rgba(255, 255, 255, 0.04);
  border-radius: var(--r-md, 12px);
  padding: 12px;
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark, rgba(0, 0, 0, 0.5)),
    inset -2px -2px 4px var(--sh-inset-light, rgba(255, 255, 255, 0.02));
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.audit-item-main {
  display: flex;
  align-items: center;
  gap: 10px;
}

.audit-play-btn {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.05);
  background: var(--c-bg-2, #1a1a1a);
  color: var(--c-text-1, #ffffff);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  box-shadow: 3px 3px 6px var(--sh-dark, rgba(0, 0, 0, 0.45)),
    -2px -2px 4px var(--sh-light, rgba(255, 255, 255, 0.03));
  transition: transform 0.15s ease;
}

.audit-play-btn:active {
  transform: scale(0.95);
}

.audit-item-info {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.audit-db-line,
.audit-shazam-line {
  font-size: 0.82rem;
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.audit-label {
  color: var(--c-text-2, #b0b0b0);
  font-weight: 600;
}

.audit-label.warn {
  color: #f59e0b;
}

.audit-track-name {
  color: var(--c-text-1, #ffffff);
  font-weight: 600;
}

.audit-shazam-name {
  color: var(--c-text-2, #b0b0b0);
}

.audit-item-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.audit-action-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 11px;
  font-size: 0.76rem;
  font-weight: 600;
  border-radius: 8px;
  border: 1px solid rgba(255, 255, 255, 0.05);
  background: var(--c-bg-2, #1a1a1a);
  color: var(--c-text-1, #ffffff);
  cursor: pointer;
  box-shadow: 3px 3px 6px var(--sh-dark, rgba(0, 0, 0, 0.4)),
    -2px -2px 4px var(--sh-light, rgba(255, 255, 255, 0.02));
  transition: transform 0.15s ease;
}

.audit-action-btn.primary {
  background: var(--c-accent, #1db954);
  color: #ffffff;
}

.audit-action-btn.danger {
  color: #ef4444;
}

.audit-action-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.spin-anim {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}
</style>
