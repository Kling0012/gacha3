// 回す画面の『pt から』（利用者 2026-11-22 13:47 合意）: 持っている pt で引ける最大の連数を出す。計算だけで、記録は連数から。
// 値段は costForRolls と同じ決まり（1 回の値段とまとめ買いの一番安い組み合わせ）なので、出した連数を入れると記録の pt は spent と一致する。
// 連数に上限は無い（11-22 13:55）。止まるのは引切型の残り回数だけ。
import type { Bundle } from './types.ts'
import { planCost, planMax, ptPlan } from './pt.ts'

export type PtCalc =
  | { kind: 'none' } // 値段なし・残り 0 など、出さない
  | { kind: 'short'; need: number } // 1 連に足りない（あと need pt）
  | { kind: 'ok'; rolls: number; spent: number; leftover: number; capped: 'remaining' | null }

export function ptToRolls(pt: number, ptPerRoll: number | null, bundles: Bundle[] = [], remaining: number | null = null): PtCalc {
  if (!ptPerRoll || ptPerRoll < 1 || !Number.isInteger(pt) || pt < 0) return { kind: 'none' }
  if (remaining != null && remaining < 1) return { kind: 'none' }
  const plan = ptPlan(ptPerRoll, bundles)
  const best = planMax(pt, plan, remaining ?? Infinity)
  if (best === 0) return { kind: 'short', need: planCost(1, plan) - pt }
  const spent = planCost(best, plan)
  const capped = remaining != null && best === remaining && planMax(pt, plan) > remaining ? 'remaining' : null
  return { kind: 'ok', rolls: best, spent, leftover: pt - spent, capped }
}
