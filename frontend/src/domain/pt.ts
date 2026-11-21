import { MAX_ROLLS, type Bundle } from './types.ts'

export class PtError extends Error {}

export interface Conversion {
  rolls: number
  spent: number
  leftover: number
}

/**
 * pt → 連数（docs/spec-p0.md 3 章）。サーバーの convert_pt_to_rolls と同じ決まり:
 * 使う pt ≤ 持っている pt の中で連数が最大、同じ連数なら使う pt が少ない方。
 */
export function convertPtToRolls(pt: number, ptPerRoll: number, bundles: Bundle[] = []): Conversion {
  if (!Number.isInteger(pt) || pt < 0) throw new PtError('pt は 0 以上の整数です')
  if (!Number.isInteger(ptPerRoll) || ptPerRoll < 1) throw new PtError('1 回の pt が正しくありません')
  const cost = new Array<number>(MAX_ROLLS + 2).fill(Infinity)
  cost[0] = 0
  for (let r = 1; r <= MAX_ROLLS + 1; r++) {
    let c = cost[r - 1] + ptPerRoll
    for (const b of bundles) {
      if (b.rolls <= r && cost[r - b.rolls] + b.pt < c) c = cost[r - b.rolls] + b.pt
    }
    cost[r] = c
  }
  if (cost[MAX_ROLLS + 1] <= pt) throw new PtError(`${MAX_ROLLS} 連を超えます`)
  let best = 0
  for (let r = MAX_ROLLS; r >= 1; r--) {
    if (cost[r] <= pt) { best = r; break }
  }
  if (best === 0) throw new PtError('pt が 1 回分に足りません')
  return { rolls: best, spent: cost[best], leftover: pt - cost[best] }
}

/** バンドルの検査（3 章）。問題があれば文を返す。 */
export function bundleProblem(b: Bundle, ptPerRoll: number | null): string | null {
  if (ptPerRoll == null) return '1 回の pt を先に決めてください'
  if (!Number.isInteger(b.rolls) || b.rolls < 2) return '2 連以上にしてください'
  if (!Number.isInteger(b.pt) || b.pt < 1) return 'pt は 1 以上です'
  if (b.pt >= b.rolls * ptPerRoll) return `単発 ${b.rolls} 回（${(b.rolls * ptPerRoll).toLocaleString('ja-JP')}pt）より安くしてください`
  return null
}

/**
 * ちょうど rolls 連を引くときに記録する pt（2026-11-21 利用者決定: 回す画面は連数を打つ）。
 * 1 回の値段とまとめ買い（任意）の一番安い組み合わせ。値段が無ければ 0。サーバーの cost_for_rolls と同じ。
 */
export function costForRolls(rolls: number, ptPerRoll: number | null, bundles: Bundle[] = []): number {
  if (!ptPerRoll || !Number.isInteger(rolls) || rolls <= 0) return 0
  const cost = [0]
  for (let r = 1; r <= rolls; r++) {
    let c = cost[r - 1] + ptPerRoll
    for (const b of bundles) if (b.rolls >= 1 && b.rolls <= r && cost[r - b.rolls] + b.pt < c) c = cost[r - b.rolls] + b.pt
    cost[r] = c
  }
  return cost[rolls]
}
