<template>
  <section id="duplicates" class="settings-section">
    <div class="section-header">
      <h2>
        <Copy :size="18" />
        <span>Дубликаты в медиатеке</span>
      </h2>
      <span v-if="scanned" class="status-pill" :class="{ has_dups: groups.length > 0 }">
        {{ groups.length > 0 ? `${groups.length} групп` : 'Чисто' }}
      </span>
    </div>

    <div class="settings-card duplicates-card">
      <div class="dup-toolbar">
        <div class="dup-summary">
          <template v-if="!scanned">
            Проверка совпадений по исполнителю, названию и качеству аудио
          </template>
          <template v-else-if="groups.length === 0">
            Дубликатов в медиатеке из {{ totalTracks }} треков не найдено
          </template>
          <template v-else>
            Найдено {{ groups.length }} групп дубликатов из {{ totalTracks }} треков. Выберите копию, которую нужно оставить, и удалите лишние.
          </template>
        </div>

        <div class="dup-toolbar-btns">
          <button
            class="neu-btn-primary dup-scan-btn"
            :disabled="isScanning || isAutoResolving"
            @click="scanDuplicates"
          >
            <RefreshCw :size="14" :class="{ 'spin-anim': isScanning }" />
            <span>{{ isScanning ? 'Поиск...' : scanned ? 'Обновить' : 'Найти дубликаты' }}</span>
          </button>

          <button
            v-if="groups.length > 0"
            class="neu-btn-secondary dup-auto-btn"
            :disabled="isAutoResolving || isScanning"
            @click="handleAutoResolve"
          >
            <Sparkles :size="14" />
            <span>{{ isAutoResolving ? 'Очистка...' : 'Оставить лучшее везде' }}</span>
          </button>
        </div>
      </div>

      <div v-if="groups.length > 0" class="dup-groups-list">
        <div
          v-for="group in groups"
          :key="group.key"
          class="dup-group-card"
        >
          <div class="dup-group-head">
            <div class="dup-group-title">
              <span class="dup-artist">{{ group.artist }}</span>
              <span class="dup-sep">—</span>
              <span class="dup-title">{{ group.title }}</span>
            </div>
            <span class="dup-count-pill">{{ group.tracks.length }} копии</span>
          </div>

          <div class="dup-tracks-list">
            <div
              v-for="(track, idx) in group.tracks"
              :key="track.id"
              class="dup-track-row"
              :class="{
                keep: selectedKeep[group.key] === track.id,
                remove: selectedKeep[group.key] !== track.id,
              }"
              @click="selectedKeep[group.key] = track.id"
            >
              <div class="dup-radio" :class="{ checked: selectedKeep[group.key] === track.id }">
                <Check v-if="selectedKeep[group.key] === track.id" :size="12" />
              </div>

              <button
                type="button"
                class="dup-play-btn"
                title="Прослушать"
                @click.stop="playCandidate(track, group.tracks, idx)"
              >
                <Play :size="13" fill="currentColor" />
              </button>

              <div class="dup-track-meta">
                <div class="dup-track-specs">
                  <span v-if="track.approx_bitrate" class="spec-chip accent">
                    {{ track.approx_bitrate }} kbps
                  </span>
                  <span v-if="track.is_hd" class="spec-chip hd">HD</span>
                  <span v-if="track.file_size" class="spec-chip">
                    {{ formatSize(track.file_size) }}
                  </span>
                  <span v-if="track.duration" class="spec-chip">
                    {{ formatDuration(track.duration) }}
                  </span>
                  <span v-if="track.forward_source_name" class="spec-chip">
                    {{ track.forward_source_name }}
                  </span>
                </div>
                <div class="dup-track-sub">
                  <span>ID {{ track.id }}</span>
                  <span v-if="formatDate(track.added_at || track.created_at)">
                    • {{ formatDate(track.added_at || track.created_at) }}
                  </span>
                </div>
              </div>

              <div class="dup-keep-indicator">
                <span v-if="selectedKeep[group.key] === track.id" class="status-tag keep">
                  Останется
                </span>
                <span v-else class="status-tag remove">
                  Удалится
                </span>
              </div>
            </div>
          </div>

          <div class="dup-group-actions">
            <button
              type="button"
              class="dup-resolve-btn"
              :disabled="resolvingKey === group.key"
              @click="resolveGroup(group)"
            >
              <Trash2 :size="13" />
              <span>
                {{ resolvingKey === group.key ? 'Удаление...' : `Удалить лишние — ${group.tracks.length - 1}` }}
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { Copy, RefreshCw, Sparkles, Play, Check, Trash2 } from 'lucide-vue-next'
import { tracksApi } from '@/api/client'
import { usePlayerStore } from '@/stores/player'
import { useLibraryStore } from '@/stores/library'
import { useUIStore } from '@/stores/ui'
import { formatDuration } from '@/utils'
import { confirmDialog } from '../../composables/useConfirm'

const playerStore = usePlayerStore()
const libraryStore = useLibraryStore()
const uiStore = useUIStore()

const isScanning = ref(false)
const isAutoResolving = ref(false)
const resolvingKey = ref(null)
const scanned = ref(false)
const totalTracks = ref(0)
const groups = ref([])
const selectedKeep = reactive({})

const scanDuplicates = async () => {
  if (isScanning.value) return
  isScanning.value = true
  try {
    const res = await tracksApi.getDuplicates()
    const data = res.data || {}
    totalTracks.value = data.total_tracks || 0
    groups.value = data.groups || []
    for (const g of groups.value) {
      if (g.tracks?.length) {
        selectedKeep[g.key] = g.tracks[0].id
      }
    }
    scanned.value = true
  } catch (err) {
    uiStore.toast?.error('Ошибка', err.response?.data?.detail || 'Не удалось просканировать медиатеку')
  } finally {
    isScanning.value = false
  }
}

const playCandidate = (track, list, index) => {
  playerStore.playTrack(track, list, index)
}

const resolveGroup = async (group) => {
  const keepId = selectedKeep[group.key] || group.tracks[0]?.id
  const deleteIds = group.tracks.filter(t => t.id !== keepId).map(t => t.id)
  if (!keepId || deleteIds.length === 0) return

  const confirmed = await confirmDialog({
    type: 'danger',
    title: 'Удалить лишние копии?',
    message: `Трек «${group.artist} — ${group.title}»: будет удалено ${deleteIds.length} дублирующих копий без возможности восстановления.`,
    confirmText: 'Удалить',
    cancelText: 'Отмена',
  })
  if (!confirmed) return

  resolvingKey.value = group.key
  try {
    await tracksApi.resolveDuplicates(keepId, deleteIds)
    groups.value = groups.value.filter(g => g.key !== group.key)
    libraryStore.fetchTracks({ refresh: true })
    uiStore.toast?.success('Готово', `Удалено копий: ${deleteIds.length}`)
  } catch (err) {
    uiStore.toast?.error('Ошибка', err.response?.data?.detail || 'Не удалось удалить дубликаты')
  } finally {
    resolvingKey.value = null
  }
}

const handleAutoResolve = async () => {
  if (isAutoResolving.value || groups.value.length === 0) return

  const totalToDelete = groups.value.reduce((acc, g) => acc + Math.max(0, (g.tracks?.length || 0) - 1), 0)
  const confirmed = await confirmDialog({
    type: 'danger',
    title: 'Оставить лучшее везде?',
    message: `Будет безвозвратно удалено ${totalToDelete} дубликатов из ${groups.value.length} групп. В каждой группе останется копия с лучшим качеством.`,
    confirmText: 'Удалить лишние',
    cancelText: 'Отмена',
  })
  if (!confirmed) return

  isAutoResolving.value = true
  try {
    const res = await tracksApi.autoResolveDuplicates()
    const deleted = res.data?.deleted_count || 0
    groups.value = []
    libraryStore.fetchTracks({ refresh: true })
    uiStore.toast?.success('Очистка завершена', `Удалено лишних копий: ${deleted}`)
  } catch (err) {
    uiStore.toast?.error('Ошибка', err.response?.data?.detail || 'Не удалось очистить дубликаты')
  } finally {
    isAutoResolving.value = false
  }
}

const formatSize = (bytes) => {
  if (!bytes) return ''
  return `${(bytes / (1024 * 1024)).toFixed(1)} МБ`
}

const formatDate = (iso) => {
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleDateString('ru-RU')
  } catch {
    return ''
  }
}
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

.status-pill.has_dups {
  color: #f59e0b;
  border-color: rgba(245, 158, 11, 0.3);
  background: rgba(245, 158, 11, 0.1);
}

.duplicates-card {
  background: var(--c-bg-2, #1a1a1a);
  border: 1px solid rgba(255, 255, 255, 0.04);
  border-radius: var(--r-lg, 16px);
  padding: 16px;
  box-shadow: 5px 5px 10px var(--sh-dark, rgba(0, 0, 0, 0.5)),
    -3px -3px 6px var(--sh-light, rgba(255, 255, 255, 0.03));
}

.dup-toolbar {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.dup-summary {
  font-size: 0.85rem;
  color: var(--c-text-2, #b0b0b0);
  line-height: 1.4;
}

.dup-toolbar-btns {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.dup-scan-btn,
.dup-auto-btn {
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

.dup-scan-btn {
  background: var(--c-accent, #1db954);
  color: #ffffff;
  box-shadow: 0 0 12px var(--c-accent-glow, rgba(29, 185, 84, 0.35));
}

.dup-auto-btn {
  background: var(--c-bg-3, #222222);
  color: var(--c-text-1, #ffffff);
  box-shadow: 3px 3px 6px var(--sh-dark, rgba(0, 0, 0, 0.45)),
    -2px -2px 4px var(--sh-light, rgba(255, 255, 255, 0.03));
}

.dup-scan-btn:disabled,
.dup-auto-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.dup-groups-list {
  margin-top: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-height: 460px;
  overflow-y: auto;
}

.dup-group-card {
  background: var(--c-bg-1, #121212);
  border: 1px solid rgba(255, 255, 255, 0.04);
  border-radius: var(--r-md, 12px);
  padding: 12px;
  box-shadow: inset 3px 3px 6px var(--sh-inset-dark, rgba(0, 0, 0, 0.5)),
    inset -2px -2px 4px var(--sh-inset-light, rgba(255, 255, 255, 0.02));
}

.dup-group-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.dup-group-title {
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--c-text-1, #ffffff);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dup-sep {
  margin: 0 5px;
  color: var(--c-text-2, #b0b0b0);
}

.dup-count-pill {
  font-size: 0.72rem;
  color: var(--c-text-2, #b0b0b0);
  background: var(--c-bg-2, #1a1a1a);
  padding: 3px 8px;
  border-radius: 6px;
  flex-shrink: 0;
}

.dup-tracks-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.dup-track-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 10px;
  background: var(--c-bg-2, #1a1a1a);
  border: 1px solid rgba(255, 255, 255, 0.03);
  cursor: pointer;
  transition: all 0.15s ease;
}

.dup-track-row:hover {
  background: var(--c-bg-3, #222222);
}

.dup-track-row.keep {
  background: var(--c-bg-1, #121212);
  border-color: var(--c-accent, #1db954);
  box-shadow: 0 0 10px rgba(29, 185, 84, 0.2);
}

.dup-track-row.remove {
  opacity: 0.78;
}

.dup-track-row.remove:hover {
  opacity: 1;
}

.dup-radio {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 2px solid rgba(255, 255, 255, 0.25);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  color: #ffffff;
  transition: all 0.15s ease;
}

.dup-radio.checked {
  background: var(--c-accent, #1db954);
  border-color: var(--c-accent, #1db954);
}

.status-tag {
  font-size: 0.72rem;
  font-weight: 600;
  padding: 3px 8px;
  border-radius: 6px;
}

.status-tag.keep {
  color: var(--c-accent, #1db954);
  background: rgba(29, 185, 84, 0.15);
}

.status-tag.remove {
  color: #f87171;
  background: rgba(248, 113, 113, 0.12);
}

.dup-play-btn {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  border: none;
  background: var(--c-bg-3, #222222);
  color: var(--c-text-1, #ffffff);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}

.dup-track-meta {
  flex: 1;
  min-width: 0;
}

.dup-track-specs {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-bottom: 3px;
}

.spec-chip {
  font-size: 0.72rem;
  padding: 2px 6px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.06);
  color: var(--c-text-2, #b0b0b0);
}

.spec-chip.accent {
  color: var(--c-accent, #1db954);
  background: rgba(29, 185, 84, 0.14);
}

.spec-chip.hd {
  color: var(--c-secondary, #00bcd4);
  background: rgba(0, 188, 212, 0.15);
}

.dup-track-sub {
  font-size: 0.72rem;
  color: var(--c-text-2, #b0b0b0);
}

.dup-keep-indicator {
  font-size: 0.75rem;
  color: var(--c-accent, #1db954);
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.keep-hint {
  color: var(--c-text-2, #b0b0b0);
}

.dup-group-actions {
  margin-top: 10px;
  display: flex;
  justify-content: flex-end;
}

.dup-resolve-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px;
  font-size: 0.78rem;
  font-weight: 600;
  color: #f87171;
  background: rgba(248, 113, 113, 0.1);
  border: 1px solid rgba(248, 113, 113, 0.25);
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.dup-resolve-btn:hover {
  background: rgba(248, 113, 113, 0.18);
}

.spin-anim {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
