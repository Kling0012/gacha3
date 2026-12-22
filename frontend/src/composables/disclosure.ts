// 浮かぶメニュー（AccountMenu・DrawLog・TargetDetail）の開閉とキーボード操作を共通化。
// Tab で外へ出た時（focusout）・外を押した時（pointerdown）・Esc・画面移動で閉じ、下の操作を隠さない（WCAG 2.2 SC 2.4.11）。
import { getCurrentInstance, onBeforeUnmount, ref, useId, watch, type Ref } from 'vue'
import { useRoute } from 'vue-router'

export interface UseDisclosureOptions {
  root: Ref<HTMLElement | undefined>
  trigger?: Ref<HTMLElement | undefined>
  route?: { fullPath: string }
}

export function useDisclosure(options: UseDisclosureOptions) {
  const { root, trigger } = options
  const open = ref(false)
  const panelId = getCurrentInstance() ? useId() : 'disclosure-panel'
  const route = options.route ?? (getCurrentInstance() ? useRoute() : undefined)

  function focusTrigger() {
    const el = trigger?.value ?? root.value?.querySelector<HTMLElement>('button')
    el?.focus()
  }

  function close(restoreFocus = false) {
    if (!open.value) return
    open.value = false
    if (restoreFocus) focusTrigger()
  }

  function toggle() {
    open.value = !open.value
  }

  function onFocusOut(e: FocusEvent) {
    if (!open.value) return
    const next = e.relatedTarget as Node | null
    // パネル内のチェック切替や絞り込みなどで relatedTarget が null になる時は閉じない
    if (!next) return
    if (root.value && !root.value.contains(next)) close()
  }

  function onPointerDown(e: PointerEvent) {
    if (!open.value) return
    const target = e.target as Node | null
    if (target && root.value && !root.value.contains(target)) close()
  }

  function onKeyDown(e: KeyboardEvent) {
    if (e.key !== 'Escape' || !open.value) return
    const active = document.activeElement
    const wasInside = !!(active && root.value?.contains(active))
    e.preventDefault()
    close(wasInside)
  }

  let listening = false
  function bindDoc() {
    if (listening || typeof document === 'undefined') return
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    listening = true
  }
  function unbindDoc() {
    if (!listening || typeof document === 'undefined') return
    document.removeEventListener('pointerdown', onPointerDown)
    document.removeEventListener('keydown', onKeyDown)
    listening = false
  }

  watch(open, (isOpen) => {
    if (isOpen) bindDoc()
    else unbindDoc()
  }, { flush: 'sync' })

  if (route) {
    watch(() => route.fullPath, () => { close() })
  }

  if (getCurrentInstance()) {
    onBeforeUnmount(unbindDoc)
  }

  return { open, panelId, toggle, close, onFocusOut, cleanup: unbindDoc }
}
