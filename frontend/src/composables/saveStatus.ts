import { computed, onUnmounted, ref } from 'vue'
import { errText } from '../components/account/util.ts'

export type SaveState = 'idle' | 'saving' | 'saved' | 'error'

/**
 * 自動保存の進み具合を管理する。
 * 複数の保存が重なっても pending で数え、全部終わったら saved に移す。
 */
export function useSaveStatus(savedHoldMs = 3000) {
  const pending = ref(0)
  const status = ref<SaveState>('idle')
  const errorText = ref('')
  let timer: ReturnType<typeof setTimeout> | undefined

  function clearTimer() {
    if (timer != null) {
      clearTimeout(timer)
      timer = undefined
    }
  }

  function reset() {
    clearTimer()
    pending.value = 0
    status.value = 'idle'
    errorText.value = ''
  }

  async function run<T>(fn: () => Promise<T>, fallbackErr = '保存できませんでした'): Promise<{ ok: true; value: T } | { ok: false; error: string }> {
    clearTimer()
    pending.value++
    status.value = 'saving'
    errorText.value = ''
    try {
      const value = await fn()
      pending.value = Math.max(0, pending.value - 1)
      if (pending.value === 0) {
        status.value = 'saved'
        timer = setTimeout(() => {
          if (pending.value === 0 && status.value === 'saved') status.value = 'idle'
        }, savedHoldMs)
      }
      return { ok: true, value }
    } catch (e) {
      pending.value = Math.max(0, pending.value - 1)
      const msg = errText(e, fallbackErr)
      status.value = 'error'
      errorText.value = msg
      return { ok: false, error: msg }
    }
  }

  onUnmounted(clearTimer)

  return {
    pending,
    isPending: computed(() => pending.value > 0),
    status,
    errorText,
    run,
    reset,
  }
}
