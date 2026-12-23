// <dialog class="sheet"> の開け閉め（skill 版）: スマホは下から 500ms の iOS の曲線、PC は右から 300ms（CSS）。
// 閉じるときは同じ辺へ戻す。Esc は動きつきで閉じる。スマホは上の帯を指で下げて閉じられる（× と Esc も残す）
import { getCurrentScope, onScopeDispose, watch, type Ref } from 'vue'
import { backdropFor, isBackdropClick, sheetDismiss, sheetResist } from '../domain/sheet.ts'

export function useSheet(dlg: Ref<HTMLDialogElement | undefined>) {
  const reduce = () => matchMedia('(prefers-reduced-motion: reduce)').matches
  const wide = () => matchMedia('(min-width: 1024px)').matches
  let timer: ReturnType<typeof setTimeout> | undefined
  function clearTimer() { clearTimeout(timer); timer = undefined }
  function reset(d: HTMLDialogElement) { d.classList.remove('closing'); d.style.transform = ''; d.style.transition = ''; d.style.removeProperty('--bd') }
  function open() { const d = dlg.value; if (!d) return; clearTimer(); reset(d); if (!d.open) d.showModal() }
  function close(opts?: { immediate?: boolean }) {
    const d = dlg.value
    if (opts?.immediate) {
      clearTimer()
      if (!d || !d.open) return
      reset(d); d.close()
      return
    }
    if (!d || !d.open || d.classList.contains('closing')) return
    d.style.transition = ''; d.style.transform = ''; d.classList.add('closing')
    timer = setTimeout(() => { timer = undefined; reset(d); if (d.open) d.close() }, reduce() ? 170 : 320)
  }
  function onCancel(e: Event) { e.preventDefault(); close() }
  function onBackdropClick(e: MouseEvent) {
    const d = dlg.value
    if (!d || !d.open) return
    if (isBackdropClick(e, d, d.getBoundingClientRect())) close()
  }
  watch(dlg, (el, _, onCleanup) => {
    if (!el) return
    el.addEventListener('click', onBackdropClick)
    onCleanup(() => el.removeEventListener('click', onBackdropClick))
  }, { immediate: true })
  if (getCurrentScope()) onScopeDispose(clearTimer)
  let drag: { y0: number; t0: number; id: number; h: number; dy: number } | null = null
  function down(e: PointerEvent) {
    const d = dlg.value
    if (!d || wide() || drag || (e.target as HTMLElement).closest('button, select, input, a')) return
    ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
    drag = { y0: e.clientY, t0: Date.now(), id: e.pointerId, h: d.offsetHeight, dy: 0 }
    d.style.transition = 'none'
  }
  function move(e: PointerEvent) {
    const d = dlg.value; if (!d || !drag || e.pointerId !== drag.id) return
    drag.dy = sheetResist(e.clientY - drag.y0, drag.h)
    d.style.transform = `translateY(${drag.dy}px)`
    d.style.setProperty('--bd', String(backdropFor(drag.dy, drag.h)))
  }
  function up(e: PointerEvent) {
    const d = dlg.value; const g = drag; if (!d || !g || e.pointerId !== g.id) return
    drag = null
    if (sheetDismiss(g.dy, Date.now() - g.t0, g.h)) { close(); return }
    d.style.transition = 'transform 250ms var(--ease-out)'; d.style.transform = ''; d.style.removeProperty('--bd')
  }
  return { open, close, onCancel, grab: { pointerdown: down, pointermove: move, pointerup: up, pointercancel: up } }
}
