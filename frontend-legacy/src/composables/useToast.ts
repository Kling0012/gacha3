import { ref } from 'vue'

export interface Toast {
  id: number
  message: string
  type: 'success' | 'error' | 'info' | 'warning'
}

// 種類ごとの既定の表示時間（ミリ秒）。0 を明示すると自動で消えない。
const DEFAULT_DURATIONS: Record<Toast['type'], number> = {
  success: 4000,
  info: 4000,
  warning: 6000,
  error: 8000,
}

const toasts = ref<Toast[]>([])
let nextId = 1

interface TimerState {
  timer: ReturnType<typeof setTimeout> | null
  remaining: number
  startedAt: number
}
const timers = new Map<number, TimerState>()

function startTimer(id: number) {
  const state = timers.get(id)
  if (!state) return
  state.startedAt = Date.now()
  state.timer = setTimeout(() => removeToast(id), state.remaining)
}

function addToast(message: string, type: Toast['type'] = 'info', duration?: number) {
  const id = nextId++
  const ms = duration ?? DEFAULT_DURATIONS[type]
  toasts.value.push({ id, message, type })
  if (ms > 0) {
    timers.set(id, { timer: null, remaining: ms, startedAt: 0 })
    startTimer(id)
  }
}

function removeToast(id: number) {
  const state = timers.get(id)
  if (state?.timer) clearTimeout(state.timer)
  timers.delete(id)
  toasts.value = toasts.value.filter(t => t.id !== id)
}

/** マウスが乗っている間は消えるまでの時間を止める。 */
function pauseToast(id: number) {
  const state = timers.get(id)
  if (!state?.timer) return
  clearTimeout(state.timer)
  state.timer = null
  state.remaining = Math.max(state.remaining - (Date.now() - state.startedAt), 1000)
}

function resumeToast(id: number) {
  const state = timers.get(id)
  if (!state || state.timer) return
  startTimer(id)
}

export function useToast() {
  return {
    toasts,
    addToast,
    removeToast,
    pauseToast,
    resumeToast,
    success: (msg: string, duration?: number) => addToast(msg, 'success', duration),
    error: (msg: string, duration?: number) => addToast(msg, 'error', duration),
    info: (msg: string, duration?: number) => addToast(msg, 'info', duration),
    warning: (msg: string, duration?: number) => addToast(msg, 'warning', duration),
  }
}
