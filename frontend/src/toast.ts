import { reactive } from 'vue'

// 積むトースト（skill 版）。toast() は今までどおり呼べる。返り値の update で同じトーストの文を変えられる
export type ToastItem = { id: number; text: string; action: { label: string; run: () => void } | null; left: number; start: number; tm?: ReturnType<typeof setTimeout>; gone: boolean }
export const toasts = reactive<ToastItem[]>([])
export const toastState = reactive({ paused: false, announce: '' })
let seq = 0

export function dismiss(id: number) {
  const i = toasts.findIndex((t) => t.id === id)
  if (i < 0) return
  clearTimeout(toasts[i].tm)
  toasts.splice(i, 1)
}
function arm(t: ToastItem) {
  clearTimeout(t.tm)
  t.tm = undefined
  if (t.action) return
  if (toastState.paused || (typeof document !== 'undefined' && document.hidden)) return
  t.start = Date.now()
  t.tm = setTimeout(() => dismiss(t.id), t.left)
}
export function pauseAll() {
  for (const t of toasts) if (t.tm) { clearTimeout(t.tm); t.tm = undefined; t.left = Math.max(800, t.left - (Date.now() - t.start)) }
}
export function resumeAll() { for (const t of toasts) arm(t) }
function say(text: string) { toastState.announce = ''; setTimeout(() => (toastState.announce = text), 30) }

export function toast(text: string, action?: { label: string; run: () => void }) {
  const t: ToastItem = { id: ++seq, text, action: action ?? null, left: action ? 0 : 4000, start: 0, gone: false }
  toasts.unshift(t)
  if (toasts.length > 5) toasts.splice(5).forEach((x) => clearTimeout(x.tm))
  say(text)
  arm(toasts[0])
  return { update(next: string) { const x = toasts.find((y) => y.id === t.id); if (!x) return; x.text = next; if (!x.action) x.left = 4000; say(next); arm(x) } }
}
export function runToastAction(id: number) {
  const t = toasts.find((x) => x.id === id)
  t?.action?.run()
  dismiss(id)
}
if (typeof document !== 'undefined') document.addEventListener('visibilitychange', () => (document.hidden ? pauseAll() : resumeAll()))

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.setAttribute('readonly', '')
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand('copy')
    ta.remove()
    return ok
  }
}
