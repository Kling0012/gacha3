// <dialog class="sheet"> の開け閉め（skill 版）: スマホは下から 500ms の iOS の曲線、PC は右から 300ms（CSS）。
// 閉じるときは同じ辺へ戻す（CSS の discrete transition）。dialog.close() は同期で呼び、<main> の inert をすぐ解く。
// スマホは上の帯を指で下げて閉じられる（× と Esc も残す）
import type { Ref } from 'vue'
import { backdropFor, sheetDismiss, sheetResist } from '../domain/sheet.ts'

export function useSheet(dlg: Ref<HTMLDialogElement | undefined>) {
  const wide = () => matchMedia('(min-width: 1024px)').matches
  let drag: { y0: number; t0: number; id: number; h: number; dy: number } | null = null
  function reset(d: HTMLDialogElement) { d.style.transform = ''; d.style.transition = ''; d.style.removeProperty('--bd') }
  function open() { const d = dlg.value; if (!d) return; drag = null; reset(d); if (!d.open) d.showModal() }
  function close() { const d = dlg.value; if (!d || !d.open) return; drag = null; reset(d); d.close() }
  function onCancel() { const d = dlg.value; drag = null; if (d) reset(d) }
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
