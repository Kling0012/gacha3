import { ref, shallowRef } from 'vue'

export const toastText = ref('')
export const toastAction = shallowRef<{ label: string; run: () => void } | null>(null)
let t: ReturnType<typeof setTimeout> | undefined
export function toast(text: string, action?: { label: string; run: () => void }) {
  toastText.value = text
  toastAction.value = action ?? null
  clearTimeout(t)
  t = setTimeout(() => { toastText.value = ''; toastAction.value = null }, action ? 5000 : 2200)
}
export function runToastAction() {
  toastAction.value?.run()
  toastText.value = ''
  toastAction.value = null
}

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
