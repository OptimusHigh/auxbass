import { reactive } from 'vue'

const state = reactive({
  show: false,
  type: 'warning',
  title: 'Подтверждение',
  message: 'Вы уверены?',
  confirmText: 'Да',
  cancelText: 'Отмена'
})

let pendingResolve = null

export function confirmDialog(options = {}) {
  if (pendingResolve) {
    pendingResolve(false)
    pendingResolve = null
  }
  state.type = options.type || 'warning'
  state.title = options.title || 'Подтверждение'
  state.message = options.message || 'Вы уверены?'
  state.confirmText = options.confirmText || 'Да'
  state.cancelText = options.cancelText || 'Отмена'
  state.show = true

  return new Promise((resolve) => {
    pendingResolve = resolve
  })
}

export function useConfirmState() {
  const handleConfirm = () => {
    state.show = false
    if (pendingResolve) {
      pendingResolve(true)
      pendingResolve = null
    }
  }

  const handleCancel = () => {
    state.show = false
    if (pendingResolve) {
      pendingResolve(false)
      pendingResolve = null
    }
  }

  return {
    state,
    handleConfirm,
    handleCancel
  }
}
