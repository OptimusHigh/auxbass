<template>
  <div class="sort-chips">
    <div class="sort-buttons">
      <button 
        type="button"
        class="sort-btn mode-btn"
        :title="`Сортировка: ${currentOption.label}`"
        :aria-label="`Сортировка: ${currentOption.label}`"
        @click="onChipClick"
      >
        <component :is="iconComponent" :size="16" class="chip-icon" />
      </button>
      <button 
        type="button"
        class="sort-btn order-btn"
        :title="sortOrder === 'desc' ? 'По убыванию' : 'По возрастанию'"
        :aria-label="sortOrder === 'desc' ? 'По убыванию' : 'По возрастанию'"
        @click="toggleOrder"
      >
        <ArrowDown v-if="sortOrder === 'desc'" :size="16" />
        <ArrowUp v-else :size="16" />
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { Calendar, Type, User, Clock, Music, Disc3, ArrowUp, ArrowDown } from 'lucide-vue-next'

const iconMap = {
  Calendar,
  Type,
  User,
  Clock,
  Music,
  Disc3
}

const props = defineProps({
  currentOption: {
    type: Object,
    required: true
  },
  sortOrder: {
    type: String,
    required: true
  }
})

const iconComponent = computed(() => {
  // Support both 'icon' field from options (useSort uses this)
  // and fallback to Music if not provided
  return iconMap[props.currentOption.icon] || Music
})

const emit = defineEmits(['next', 'toggle-order'])

const onChipClick = () => {
  emit('next')
}

const toggleOrder = () => {
  emit('toggle-order')
}
</script>

<style scoped>
.sort-chips {
  display: flex;
  align-items: center;
  gap: 8px;
}

.sort-buttons {
  display: flex;
  height: 36px;
  border-radius: var(--r-sm);
  background: var(--c-bg-2);
  border: var(--border-subtle);
  overflow: hidden;
}

.sort-btn {
  height: 36px;
  width: 36px;
  padding: 0;
  border: none;
  background: transparent;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-text-2);
  cursor: pointer;
  transition: background-color 0.14s ease, color 0.14s ease;
  position: relative;
}

.sort-btn:hover {
  background: var(--c-bg-3);
  color: var(--c-text-1);
}

.sort-btn:hover .chip-icon {
  color: var(--c-accent);
}

.sort-btn:active {
  background: var(--c-bg-4);
}

.mode-btn::after {
  content: '';
  position: absolute;
  top: 8px;
  bottom: 8px;
  right: 0;
  width: 1px;
  background: rgba(255, 255, 255, 0.08);
}

.chip-icon {
  flex-shrink: 0;
}
</style>
