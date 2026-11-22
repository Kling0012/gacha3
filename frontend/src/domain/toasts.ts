// 積むトースト（8918 の skill 版、Sonner の作法）: 重ねて置き、マウスが乗ると広げる。下へ払うと消える
export type Place = { y: number; scale: number; opacity: number }
export function stackLayout(heights: number[], expanded: boolean): Place[] {
  let off = 0
  return heights.map((h, i) => {
    if (expanded) { const p = { y: off ? -off : 0, scale: 1, opacity: i < 4 ? 1 : 0 }; off += h + 8; return p }
    return { y: i ? -i * 10 : 0, scale: 1 - i * 0.05, opacity: i < 3 ? 1 : 0 }
  })
}
// 下へ 45px 以上、または短くても速く（0.11px/ms 超）払えば消す。上へは抵抗をかける
export const dismissBySwipe = (dy: number, ms: number) => dy > 45 || (dy > 4 && dy / Math.max(1, ms) > 0.11)
export const resist = (dy: number) => (dy >= 0 ? dy : -(Math.abs(dy) * 20) / (20 + Math.abs(dy)))
