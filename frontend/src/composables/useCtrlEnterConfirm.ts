import { onMounted, onUnmounted } from 'vue'

// 確定ボタンとみなす要素。最後に現れたものを採用する（キャンセルは btn-secondary のため対象外）。
const PRIMARY_SELECTOR =
  'button[data-confirm], button[type="submit"], button.btn-primary, button.btn-danger, button.btn-accent'

function findRoot(target: EventTarget | null): HTMLElement | null {
  const el = target instanceof HTMLElement ? target : null
  const inPanel = el?.closest<HTMLElement>('[data-modal-panel]')
  if (inPanel) return inPanel
  // フォーカスが外にあるときは、開いている一番手前のダイアログを対象にする
  const panels = document.querySelectorAll<HTMLElement>('[data-modal-panel]')
  if (panels.length > 0) return panels[panels.length - 1]
  return el?.closest<HTMLElement>('form') ?? null
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key !== 'Enter' || !(e.ctrlKey || e.metaKey) || e.isComposing || e.repeat) return
  if (e.defaultPrevented) return
  const root = findRoot(e.target)
  if (!root) return
  const buttons = root.querySelectorAll<HTMLButtonElement>(PRIMARY_SELECTOR)
  const primary = buttons[buttons.length - 1]
  if (!primary || primary.disabled) return
  e.preventDefault()
  primary.click()
}

/** Ctrl+Enter（Mac は Cmd+Enter）で、ダイアログやフォームの確定ボタンを押す。App で一度だけ呼ぶ。 */
export function useCtrlEnterConfirm() {
  onMounted(() => document.addEventListener('keydown', handleKeydown))
  onUnmounted(() => document.removeEventListener('keydown', handleKeydown))
}
