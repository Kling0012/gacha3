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
