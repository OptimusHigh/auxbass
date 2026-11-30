<template>
  <BaseTrackItem
    :track="track"
    :dimmed="isInPlaylist"
    :allTracks="[track]"
  >
    <template #action>
      <button 
        v-if="!isInPlaylist"
        class="track-search-btn add"
        @click="$emit('add', track)"
        :disabled="isAdding"
        title="Добавить в плейлист"
      >
        <span v-if="isAdding" class="btn-dots">...</span>
        <Plus v-else :size="16" :stroke-width="2.5" />
      </button>
      <button 
        v-else
        class="track-search-btn check"
        @click="$emit('remove', track)"
        :disabled="isRemoving"
        title="Убрать из плейлиста"
      >
        <span v-if="isRemoving" class="btn-dots">...</span>
        <Check v-else :size="16" :stroke-width="2.5" />
      </button>
    </template>
  </BaseTrackItem>
</template>

<script setup>
import BaseTrackItem from './BaseTrackItem.vue'
import { Check, Plus } from 'lucide-vue-next'

defineProps({
  track: { type: Object, required: true },
  isInPlaylist: Boolean,
  isAdding: Boolean,
  isRemoving: Boolean
})

defineEmits(['add', 'remove'])
</script>

<style scoped>
.track-search-btn {
  width: 32px;
  height: 32px;
  min-width: 0;
  padding: 0;
  border-radius: 50%;
  background: var(--c-accent);
  border: none;
  color: var(--c-accent-text, #000);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow:
    3px 3px 8px var(--sh-dark),
    -1px -1px 4px var(--sh-light),
    0 0 10px rgba(29, 185, 84, 0.25);
  transition: transform 0.15s ease, background 0.15s ease, box-shadow 0.15s ease;
}

.track-search-btn.check {
  background: var(--c-bg-3);
  color: var(--c-accent);
  border: 1px solid rgba(29, 185, 84, 0.35);
  box-shadow:
    inset 2px 2px 4px var(--sh-inset-dark),
    inset -1px -1px 3px var(--sh-inset-light);
}

.track-search-btn:hover:not(:disabled) {
  transform: scale(1.08);
}

.track-search-btn:active:not(:disabled) {
  transform: scale(0.94);
}

.track-search-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  transform: none;
}

.track-search-btn.check:hover:not(:disabled) {
  background: var(--c-error);
  border-color: var(--c-error);
  color: #fff;
  box-shadow: 0 0 10px rgba(244, 67, 54, 0.35);
}

.btn-dots {
  font-size: 12px;
  font-weight: 700;
  line-height: 1;
}
</style>
