import { ref } from 'vue'

export interface Toast {
  id: number
  message: string
  type: 'success' | 'error' | 'info' | 'warning'
}

const toasts = ref<Toast[]>([])
let nextId = 1

function addToast(message: string, type: Toast['type'] = 'info', duration = 4000) {
  const id = nextId++
  toasts.value.push({ id, message, type })
  if (duration > 0) {
    setTimeout(() => removeToast(id), duration)
  }
}

function removeToast(id: number) {
  toasts.value = toasts.value.filter(t => t.id !== id)
}

export function useToast() {
  return {
    toasts,
    addToast,
    removeToast,
    success: (msg: string) => addToast(msg, 'success', 0),
    error: (msg: string) => addToast(msg, 'error', 0),
    info: (msg: string) => addToast(msg, 'info', 0),
    warning: (msg: string) => addToast(msg, 'warning', 0),
  }
}
