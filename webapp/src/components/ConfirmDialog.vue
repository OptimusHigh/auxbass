<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="show" class="confirm-overlay" @click.self="$emit('cancel')">
        <div class="confirm-dialog">
          <div class="confirm-icon" :class="type">
            <component :is="icon" :size="32" />
          </div>
          
          <h3 class="confirm-title">{{ title }}</h3>
          <p class="confirm-message">{{ message }}</p>

          <div class="confirm-actions">
            <button class="btn-cancel" @click="$emit('cancel')">
              {{ cancelText }}
            </button>
            <button 
              class="btn-confirm" 
              :class="type"
              @click="$emit('confirm')"
            >
              {{ confirmText }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed } from 'vue'
import { Trash2, AlertTriangle, Info, HelpCircle } from 'lucide-vue-next'

const props = defineProps({
  show: Boolean,
  type: {
    type: String,
    default: 'warning', // warning, danger, info
  },
  title: {
    type: String,
    default: 'Подтверждение'
  },
  message: {
    type: String,
    default: 'Вы уверены?'
  },
  confirmText: {
    type: String,
    default: 'Да'
  },
  cancelText: {
    type: String,
    default: 'Отмена'
  }
})

const emit = defineEmits(['confirm', 'cancel'])

const icon = computed(() => {
  switch (props.type) {
    case 'danger': return Trash2
    case 'warning': return AlertTriangle
    case 'info': return Info
    default: return HelpCircle
  }
})
</script>

<style scoped>
.confirm-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.7);
  backdrop-filter: blur(8px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: var(--z-modal, 1200);
  padding: 20px;
}

.confirm-dialog {
  background: var(--c-bg-2);
  border-radius: var(--r-xl);
  padding: 28px;
  width: 100%;
  max-width: 320px;
  text-align: center;
  border: var(--border-neu);
  box-shadow: 
    12px 12px 24px var(--sh-dark),
    -6px -6px 12px var(--sh-light),
    0 0 40px rgba(0, 0, 0, 0.5);
}

.confirm-icon {
  font-size: 52px;
  margin-bottom: 18px;
  width: 80px;
  height: 80px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-left: auto;
  margin-right: auto;
  border-radius: var(--r-full);
  background: var(--c-bg-3);
  box-shadow: 
    inset 4px 4px 8px var(--sh-inset-dark),
    inset -2px -2px 4px var(--sh-inset-light);
}

.confirm-title {
  font-size: 18px;
  font-weight: 700;
  margin-bottom: 10px;
  color: var(--c-text-1);
}

.confirm-message {
  font-size: 14px;
  color: var(--c-text-3);
  margin-bottom: 26px;
  line-height: 1.5;
}

.confirm-actions {
  display: flex;
  gap: 14px;
}

.btn-cancel,
.btn-confirm {
  flex: 1;
  min-height: 44px;
  padding: 12px 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: var(--r-md);
  font-size: 16px;
  font-weight: 700;
  cursor: pointer;
  transition:
    transform var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    box-shadow var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    background-color var(--dur-fast, 150ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.btn-cancel {
  background: var(--c-bg-3);
  color: var(--c-text-2);
  box-shadow: 
    4px 4px 10px var(--sh-dark),
    -2px -2px 6px var(--sh-light);
}

.btn-cancel:active {
  transform: scale(0.98);
  box-shadow: 
    inset 2px 2px 4px var(--sh-inset-dark),
    inset -1px -1px 2px var(--sh-inset-light);
}

.btn-confirm {
  background: linear-gradient(180deg, var(--c-accent) 0%, var(--c-accent-dark) 100%);
  color: white;
  box-shadow: 
    4px 4px 10px var(--sh-dark),
    -2px -2px 6px var(--sh-light),
    0 4px 15px var(--c-accent-glow);
}

.btn-confirm:active {
  transform: scale(0.98);
  box-shadow: 
    inset 3px 3px 6px rgba(0, 0, 0, 0.3),
    inset -2px -2px 4px rgba(255, 255, 255, 0.1);
}

.btn-confirm.danger {
  background: linear-gradient(180deg, #F44336 0%, #D32F2F 100%);
  box-shadow: 
    4px 4px 10px var(--sh-dark),
    -2px -2px 6px var(--sh-light),
    0 4px 15px rgba(244, 67, 54, 0.3);
}

.btn-confirm.warning {
  background: linear-gradient(180deg, #FF9800 0%, #F57C00 100%);
  box-shadow: 
    4px 4px 10px var(--sh-dark),
    -2px -2px 6px var(--sh-light),
    0 4px 15px rgba(255, 152, 0, 0.3);
}

/* Dialog & Overlay Enter/Leave Transitions */
.fade-enter-active {
  transition: opacity var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.fade-leave-active {
  transition: opacity var(--dur-fast, 150ms) var(--ease-in, cubic-bezier(0.55, 0, 1, 0.45));
}

.fade-enter-active .confirm-dialog {
  transition:
    transform var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    opacity var(--dur-base, 220ms) var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}

.fade-leave-active .confirm-dialog {
  transition:
    transform var(--dur-fast, 150ms) var(--ease-in, cubic-bezier(0.55, 0, 1, 0.45)),
    opacity var(--dur-fast, 150ms) var(--ease-in, cubic-bezier(0.55, 0, 1, 0.45));
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.fade-enter-from .confirm-dialog {
  opacity: 0;
  transform: scale(0.94);
}

.fade-leave-to .confirm-dialog {
  opacity: 0;
  transform: scale(0.96);
}

@media (prefers-reduced-motion: reduce) {
  .btn-cancel,
  .btn-confirm,
  .fade-enter-active,
  .fade-leave-active,
  .fade-enter-active .confirm-dialog,
  .fade-leave-active .confirm-dialog {
    transition-duration: 0.01ms !important;
  }

  .fade-enter-from .confirm-dialog,
  .fade-leave-to .confirm-dialog {
    transform: none;
  }
}
</style>
