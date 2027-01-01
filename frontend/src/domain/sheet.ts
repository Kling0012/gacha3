// シートを指で下げて閉じる（8918 の skill 版、Vaul の作法）: 高さの 4 割、または短くても速く（0.11px/ms 超）払えば閉じる。
// 上へは高さに応じた抵抗。暗い幕は下げた分だけ薄く（指の位置から決めるので途中で戻してもずれない）
export const sheetDismiss = (dy: number, ms: number, h: number) => dy > h * 0.4 || (dy > 8 && dy / Math.max(1, ms) > 0.11)
export const sheetResist = (dy: number, h: number) => (dy >= 0 ? dy : -(Math.abs(dy) * h * 0.55) / (h + 0.55 * Math.abs(dy)))
export const backdropFor = (dy: number, h: number) => Math.max(0, 1 - Math.max(0, dy) / Math.max(1, h))
// 規約の小窓: 続きがある側だけ薄く消す
export function moreSides(top: number, height: number, client: number): { top: boolean; bottom: boolean } {
  return { top: top > 2, bottom: top + client < height - 2 }
}
// <dialog> の暗い幕（枠の外）を押したか判定する。form 部品やキーボード由来の (0, 0) クリックを誤認しない
export function isBackdropClick(
  e: { target: unknown; clientX: number; clientY: number; detail: number },
  dialog: unknown,
  rect: { left: number; right: number; top: number; bottom: number },
): boolean {
  if (e.target !== dialog) return false
  if (e.detail === 0 && e.clientX === 0 && e.clientY === 0) return false
  return e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom
}
