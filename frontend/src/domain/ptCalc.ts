// 回す画面の『pt から』（利用者 2026-11-22 13:47 合意）: 持っている pt で引ける最大の連数を出す。計算だけで、記録は連数から。
// 値段は costForRolls と同じ決まり（1 回の値段とまとめ買いの一番安い組み合わせ）なので、出した連数を入れると記録の pt は spent と一致する。
import { MAX_ROLLS, type Bundle } from './types.ts'

export type PtCalc =
  | { kind: 'none' } // 値段なし・残り 0 など、出さない
  | { kind: 'short'; need: number } // 1 連に足りない（あと need pt）
  | { kind: 'ok'; rolls: number; spent: number; leftover: number; capped: 'max' | 'remaining' | null }

export function ptToRolls(pt: number, ptPerRoll: number | null, bundles: Bundle[] = [], remaining: number | null = null): PtCalc {
  if (!ptPerRoll || ptPerRoll < 1 || !Number.isInteger(pt) || pt < 0) return { kind: 'none' }
  const cap = Math.min(MAX_ROLLS, remaining ?? MAX_ROLLS)
  if (cap < 1) return { kind: 'none' }
  const cost = [0]
  for (let r = 1; r <= cap + 1; r++) {
    let c = cost[r - 1] + ptPerRoll
    for (const b of bundles) if (b.rolls >= 1 && b.rolls <= r && cost[r - b.rolls] + b.pt < c) c = cost[r - b.rolls] + b.pt
    cost[r] = c
  }
  let best = 0
  for (let r = cap; r >= 1; r--) if (cost[r] <= pt) { best = r; break }
  if (best === 0) return { kind: 'short', need: cost[1] - pt }
  const capped = best === cap && cost[cap + 1] <= pt ? (cap === MAX_ROLLS && (remaining == null || remaining > MAX_ROLLS) ? 'max' : 'remaining') : null
  return { kind: 'ok', rolls: best, spent: cost[best], leftover: pt - cost[best], capped }
}
