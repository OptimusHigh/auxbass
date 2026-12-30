<template>
  <div 
    class="expandable-search-container" 
    :class="{ 'is-open': isOpen, 'is-loading': loading }"
  >
    <!-- Collapsed Trigger Button -->
    <button 
      v-if="!isOpen" 
      type="button"
      class="search-trigger-btn" 
      @click="openSearch"
      :title="title || 'Поиск'"
    >
      <Search :size="18" class="search-trigger-icon" />
    </button>

    <!-- Expanded Search Bar -->
    <div v-else class="search-input-box">
      <Search :size="18" class="search-inner-icon" />
      <input
        ref="inputRef"
        type="text"
        :value="modelValue"
        :placeholder="placeholder"
        class="search-input-field"
        @input="handleInput"
        @keydown.esc.prevent="closeSearch"
      />
      <div class="search-trailing-slot">
        <div v-if="loading" class="search-spinner"></div>

        <!-- Clear query button -->
        <button
          v-else-if="modelValue"
          type="button"
          class="search-action-btn clear-btn"
          @click="clearQuery"
          title="Очистить"
          aria-label="Очистить"
        >
          <X :size="16" />
        </button>
      </div>

      <!-- Collapse / Close search bar button -->
      <button 
        type="button" 
        class="search-action-btn close-btn" 
        @click="closeSearch"
        title="Закрыть поиск (Esc)"
      >
        <X :size="18" />
      </button>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, nextTick } from 'vue'
import { Search, X } from 'lucide-vue-next'

const props = defineProps({
  modelValue: {
    type: String,
    default: ''
  },
  placeholder: {
    type: String,
    default: 'Поиск...'
  },
  loading: {
    type: Boolean,
    default: false
  },
  title: {
    type: String,
    default: 'Поиск'
  },
  // Allows parent to control open state externally via v-model:open
  open: {
    type: Boolean,
    default: false
  },
  // If true, search starts open when modelValue has text
  autoOpenOnValue: {
    type: Boolean,
    default: true
  }
})

const emit = defineEmits([
  'update:modelValue', 
  'update:open', 
  'input', 
  'clear', 
  'open', 
  'close'
])

const inputRef = ref(null)
const isOpen = ref(props.open || (props.autoOpenOnValue && Boolean(props.modelValue?.trim())))

// Sync prop changes
watch(() => props.open, (val) => {
  if (val !== isOpen.value) {
    isOpen.value = val
    if (val) {
      nextTick(() => inputRef.value?.focus())
    }
  }
})

// Auto open if query exists
watch(() => props.modelValue, (val) => {
  if (props.autoOpenOnValue && val && !isOpen.value) {
    isOpen.value = true
    emit('update:open', true)
  }
})

const openSearch = () => {
  isOpen.value = true
  emit('update:open', true)
  emit('open')
  nextTick(() => {
    inputRef.value?.focus()
  })
}

const closeSearch = () => {
  emit('update:modelValue', '')
  emit('clear')
  isOpen.value = false
  emit('update:open', false)
  emit('close')
}

const clearQuery = () => {
  emit('update:modelValue', '')
  emit('clear')
  nextTick(() => {
    inputRef.value?.focus()
  })
}

const handleInput = (event) => {
  emit('update:modelValue', event.target.value)
  emit('input', event)
}

defineExpose({
  open: openSearch,
  close: closeSearch,
  focus: () => inputRef.value?.focus()
})
</script>

<style scoped>
.expandable-search-container {
  display: flex;
  align-items: center;
  transition:
    flex var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    width var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  flex-shrink: 0;
}

.expandable-search-container.is-open {
  flex: 1;
  width: 100%;
  min-width: 0;
}

/* Collapsed square-rounded button (Clean Dark Utility) */
.search-trigger-btn {
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  border-radius: var(--r-sm, 6px);
  background: var(--c-bg-2, #181C19);
  border: var(--border-subtle, 1px solid rgba(255, 255, 255, 0.06));
  color: var(--c-text-2, #A3ACA7);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition:
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    border-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.search-trigger-btn:hover {
  background: var(--c-bg-3, #1F2521);
  border-color: rgba(255, 255, 255, 0.14);
  color: var(--c-text-1, #F3F5F4);
}

.search-trigger-btn:active {
  transform: scale(0.95);
  background: var(--c-bg-1, #131313);
}

.search-trigger-icon {
  color: var(--c-text-2, #A1A1AA);
  transition: color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.search-trigger-btn:hover .search-trigger-icon {
  color: var(--c-text-1, #F4F4F5);
}

/* Expanded Search Input Box */
.search-input-box {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  height: 36px;
  padding: 0 8px 0 10px;
  background: var(--c-bg-1, #131313);
  border: var(--border-subtle, 1px solid rgba(255, 255, 255, 0.06));
  border-radius: var(--r-sm, 6px);
  transition: border-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)), background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  animation: expandIn var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

@keyframes expandIn {
  from {
    opacity: 0;
    transform: scaleX(0.9);
  }
  to {
    opacity: 1;
    transform: scaleX(1);
  }
}

.search-input-box:focus-within {
  background: var(--c-bg-0, #0B0D0C);
  border-color: rgba(34, 197, 94, 0.55);
  box-shadow: 0 0 0 2px rgba(34, 197, 94, 0.14);
}

.search-inner-icon {
  color: var(--c-text-3, #6E7872);
  flex-shrink: 0;
}

.search-input-box:focus-within .search-inner-icon {
  color: var(--c-accent, #22C55E);
}

.search-input-field {
  flex: 1;
  min-width: 0;
  background: transparent;
  border: none;
  outline: none;
  color: var(--c-text-1, #F3F5F4);
  font-size: 13px;
  font-weight: 500;
  height: 100%;
  padding: 0;
}

.search-input-field::placeholder {
  color: var(--c-text-3, #6E7872);
}

.search-trailing-slot {
  width: 24px;
  height: 24px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.search-action-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: var(--r-xs, 4px);
  background: transparent;
  border: none;
  color: var(--c-text-3, #6E7872);
  cursor: pointer;
  transition:
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
  flex-shrink: 0;
  padding: 0;
}

.search-action-btn:hover {
  background: var(--c-bg-3, rgba(255, 255, 255, 0.1));
  color: var(--c-text-1, #F3F5F4);
}

.search-action-btn.close-btn {
  background: var(--c-bg-2, #181C19);
  color: var(--c-text-2, #A3ACA7);
  margin-left: 2px;
}

.search-action-btn.close-btn:hover {
  background: var(--c-bg-3, #1F2521);
  color: var(--c-text-1, #F3F5F4);
}

.search-spinner {
  width: 18px;
  height: 18px;
  border: 2px solid var(--c-bg-3, rgba(255, 255, 255, 0.1));
  border-top-color: var(--c-accent, #1db954);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  flex-shrink: 0;
}

@media (prefers-reduced-motion: reduce) {
  .expandable-search-container,
  .search-trigger-btn,
  .search-trigger-icon,
  .search-input-box,
  .search-action-btn {
    transition: none;
  }

  .search-input-box,
  .search-spinner {
    animation: none;
  }

  .search-trigger-btn:hover,
  .search-trigger-btn:active {
    transform: none;
  }
}

/* @keyframes spin — defined in design-system.css */
</style>
