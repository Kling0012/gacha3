import type { Bundle } from './types.ts'

export class PtError extends Error {}

export interface Conversion {
  rolls: number
  spent: number
  leftover: number
}

// 連数に上限は無い（2026-11-22 利用者「1000 の上限を無くして」）。サーバーの services/pt.py と同じ作り:
// 一番割安な買い方（k 連 p pt）以外は合計 k 個未満で足りるので、(k-1)×最大の連数 までだけ表を作り、
// 残りは割安な買い方を足す。1 万連・何百万 pt でも表は小さい。
export interface Plan { k: number; p: number; dp: number[] }

export function ptPlan(ptPerRoll: number, bundles: Bundle[] = []): Plan {
  const opts = [{ rolls: 1, pt: ptPerRoll }, ...bundles.filter((b) => Number.isInteger(b.rolls) && b.rolls >= 1)]
  let best = opts[0]
  for (const o of opts) if (o.pt / o.rolls < best.pt / best.rolls || (o.pt / o.rolls === best.pt / best.rolls && o.rolls < best.rolls)) best = o
  const size = (best.rolls - 1) * Math.max(...opts.map((o) => o.rolls))
  const dp = [0]
  for (let r = 1; r <= size; r++) {
    let c = Infinity
    for (const o of opts) if (o.rolls <= r && dp[r - o.rolls] + o.pt < c) c = dp[r - o.rolls] + o.pt
    dp[r] = c
  }
  return { k: best.rolls, p: best.pt, dp }
}

/** ちょうど r 連の一番安い pt。 */
export function planCost(r: number, { k, p, dp }: Plan): number {
  let best = Infinity
  for (let s = r % k; s < dp.length && s <= r; s += k) best = Math.min(best, dp[s] + ((r - s) / k) * p)
  return best
}

/** pt で引ける一番多い連数（cap 連まで）。0 なら 1 連に足りない。 */
export function planMax(pt: number, plan: Plan, cap = Infinity): number {
  let best = 0
  plan.dp.forEach((c, s) => {
    if (c > pt || s > cap) return
    const j = Math.min(Math.floor((pt - c) / plan.p), Math.floor((cap - s) / plan.k))
    best = Math.max(best, s + j * plan.k)
  })
  return best
}

/**
 * pt → 連数（docs/spec-p0.md 3 章）。サーバーの convert_pt_to_rolls と同じ決まり:
 * 使う pt ≤ 持っている pt の中で連数が最大、同じ連数なら使う pt が少ない方。上限なし。
 */
export function convertPtToRolls(pt: number, ptPerRoll: number, bundles: Bundle[] = []): Conversion {
  if (!Number.isInteger(pt) || pt < 0) throw new PtError('pt は 0 以上の整数です')
  if (!Number.isInteger(ptPerRoll) || ptPerRoll < 1) throw new PtError('1 回の pt が正しくありません')
  const plan = ptPlan(ptPerRoll, bundles)
  const best = planMax(pt, plan)
  if (best === 0) throw new PtError('pt が 1 回分に足りません')
  const spent = planCost(best, plan)
  return { rolls: best, spent, leftover: pt - spent }
}

/** バンドルの検査（3 章）。問題があれば文を返す。 */
export function bundleProblem(b: Bundle, ptPerRoll: number | null): string | null {
  if (ptPerRoll == null) return '1 回の pt を先に決めてください'
  if (!Number.isInteger(b.rolls) || b.rolls < 2) return '2 連以上にしてください'
  if (!Number.isInteger(b.pt) || b.pt < 1) return 'pt は 1 以上です'
  if (b.pt >= b.rolls * ptPerRoll) return `単発 ${b.rolls} 回の ${(b.rolls * ptPerRoll).toLocaleString('ja-JP')}pt より安くしてください`
  return null
}

/**
 * ちょうど rolls 連を引くときに記録する pt（2026-11-21 利用者決定: 回す画面は連数を打つ）。
 * 1 回の値段とまとめ買い（任意）の一番安い組み合わせ。値段が無ければ 0。サーバーの cost_for_rolls と同じ。
 */
export function costForRolls(rolls: number, ptPerRoll: number | null, bundles: Bundle[] = []): number {
  if (!ptPerRoll || !Number.isInteger(rolls) || rolls <= 0) return 0
  return planCost(rolls, ptPlan(ptPerRoll, bundles))
}
