// 排出率に迷った時の「おすすめの例」（#277）。1 回の pt ごとに、珍しい段から順の確率の例。
// 決め打ちの正解ではない: 選んだ時だけそのガチャの段ごとの確率に入れる（配信者のガチャ設計に任せる）。
// 段が k 個なら、珍しい方から k-1 段に例の値を使い、一番ありふれた段（ハズレがあればハズレ）を残りにして合計 100%
export interface RateExample { pt: number; tiers: number[] }
export const EXAMPLES: RateExample[] = [
  { pt: 10, tiers: [0.5, 1.5, 3, 6, 10, 15, 20] },
  { pt: 100, tiers: [1, 3, 6, 10, 15, 20, 20] },
  { pt: 200, tiers: [2, 4, 8, 12, 16, 20, 20] },
  { pt: 300, tiers: [3, 5, 9, 13, 17, 20, 20] },
  { pt: 500, tiers: [4, 7, 11, 15, 18, 20, 20] },
  { pt: 1000, tiers: [5, 8, 12, 15, 18, 20, 20] },
]

/** k 段（珍しい順）の確率。合計 100 */
export function exampleRates(e: RateExample, k: number): number[] {
  if (k <= 0) return []
  const n = Math.min(k - 1, e.tiers.length)
  const head = e.tiers.slice(0, n)
  // 段が例より多い時は、残りを等分（最後の段の値まで）
  const extra = k - 1 - n
  const used = head.reduce((a, x) => a + x, 0)
  const each = extra > 0 ? Math.min(e.tiers[e.tiers.length - 1], (100 - used) / (extra + 1)) : 0
  const mid = Array(extra).fill(each) as number[]
  const rest = 100 - used - each * extra
  return [...head, ...mid, rest]
}

/** 段ごとの確率（%）を景品の重みに直す。段の中の重みの比は保つ。scale=100 は整数の重み（アカウント、最小 1）、1 は % のまま（端末） */
export function weightsFor(prizes: { weight: number; row: string }[], pct: Map<string, number>, scale: number): number[] {
  const sum = new Map<string, number>(), cnt = new Map<string, number>()
  for (const p of prizes) { sum.set(p.row, (sum.get(p.row) ?? 0) + p.weight); cnt.set(p.row, (cnt.get(p.row) ?? 0) + 1) }
  return prizes.map((p) => {
    const r = pct.get(p.row)
    if (r == null) return p.weight
    const s = sum.get(p.row) ?? 0
    if (p.weight <= 0 && s > 0) return 0 // 重み 0（天井で名指しした時だけ出る）は 0 のまま（#512）
    const v = (s > 0 ? p.weight / s : 1 / (cnt.get(p.row) ?? 1)) * r * scale
    return scale > 1 ? Math.max(1, Math.round(v)) : v
  })
}
