// 結果の出方（8918 の skill 版、choreograph）: 一番レアな行が先で一番大きく動き、間は 35→25→20→15ms と縮める。
// 5 行目以降は 5 行目と一緒（合計 180ms＋95ms で 300ms 以内）。ハズレは動かさず薄く出るだけ（CSS 側）
const DELAYS = [0, 35, 60, 80, 95]
export function revealVars(i: number): Record<string, string> {
  return { '--d': `${DELAYS[Math.min(i, DELAYS.length - 1)]}ms`, '--y': `${i === 0 ? 10 : 6}px` }
}
// 1 回だけ光らせる行の並びの値（一番上のレアリティ）。レアリティが 1 段しか無いガチャでは光らせない
export function topSort(prizeSorts: number[]): number | null {
  const s = [...new Set(prizeSorts)]
  return s.length >= 2 ? Math.min(...s) : null
}

// 結果の演出の選び方（端末に保存）。normal が今までの出し方、rich はレアリティで強さを変える、off は動かさない
export type RevealStyle = 'normal' | 'rich' | 'off'
const KEY = 'gacha3-reveal'
export function loadReveal(s: Pick<Storage, 'getItem'>): RevealStyle {
  const v = s.getItem(KEY)
  return v === 'rich' || v === 'off' ? v : 'normal'
}
export const saveReveal = (s: Pick<Storage, 'setItem'>, v: RevealStyle) => s.setItem(KEY, v)

// rich で動かす強さ: 上から 5 行だけ。一番上のレアリティは 2、次のレアリティは 1、残りとハズレは 0（薄く出るだけ）。
// 1 万連でも行はまとめた景品の数だけで、動くのは 5 行まで
export function revealTier(i: number, sort: number, lose: boolean, winSorts: number[]): 0 | 1 | 2 {
  if (lose || i >= DELAYS.length) return 0
  const s = [...new Set(winSorts)].sort((a, b) => a - b)
  if (s.length < 2) return 0
  return sort === s[0] ? 2 : sort === s[1] ? 1 : 0
}
