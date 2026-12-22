// 排出率の目安（B-4）。設定は読むだけで変えない。
import type { GachaSet, PrizeTag } from '../api/types.ts'
import type { Gacha, PityRule, Prize, ProbabilityMode, Tag, Workspace } from './types.ts'
import { roll, type Rng } from './draw.ts'

export interface RatePrize { id: string; tag: string | null; weight: number; pickup?: boolean; lose?: boolean }

/** ピックアップ（#381）: 等級ごと（等級なしは 1 つの組、ハズレは別の組）に w·f·W/Σw·f で配り直す。組の合計は変わらない。
 * 組の全部が同じ倍率・合計 0 なら重みのまま。backend の probability_service.pickup_weights と同じ式。 */
export function pickupWeights(prizes: RatePrize[], pickupRate = 200): Map<string, number> {
  const out = new Map<string, number>()
  const groups = new Map<string, RatePrize[]>()
  for (const p of prizes) {
    const k = `${p.lose ? 'L' : 'H'}:${p.tag ?? ''}`
    groups.set(k, [...(groups.get(k) ?? []), p])
  }
  for (const g of groups.values()) {
    const f = (p: RatePrize) => (p.pickup && !p.lose ? pickupRate / 100 : 1)
    const w = g.reduce((s, p) => s + p.weight, 0), s = g.reduce((a, p) => a + p.weight * f(p), 0)
    const same = new Set(g.map(f)).size === 1
    for (const p of g) out.set(p.id, w <= 0 || same ? p.weight : (p.weight * f(p) * w) / s)
  }
  return out
}

/** 1 回の確率（0〜1）。backend の probability_service.calculate_prize_probabilities と同じ決まり。 */
export function baseRates(mode: ProbabilityMode, prizes: RatePrize[], tagProb: Map<string, number | null>, pickupRate = 200): Map<string, number> {
  const out = new Map<string, number>()
  if (mode === 'fixed') {
    // レアリティの確率を、そのレアリティの景品で倍率の比に分ける（ピックアップが無ければ等分）。確率の無いレアリティ・レアリティの無い景品は出ない
    const byTag = new Map<string, RatePrize[]>()
    for (const p of prizes) if (p.tag != null) byTag.set(p.tag, [...(byTag.get(p.tag) ?? []), p])
    for (const [t, ps] of byTag) {
      const tp = tagProb.get(t)
      if (tp == null) continue
      const f = (p: RatePrize) => (p.pickup ? pickupRate / 100 : 1)
      const sum = ps.reduce((s, p) => s + f(p), 0)
      for (const p of ps) out.set(p.id, (tp * f(p)) / sum)
    }
  } else {
    for (const [id, w] of pickupWeights(prizes, pickupRate)) out.set(id, w)
  }
  const total = [...out.values()].reduce((s, v) => s + v, 0)
  if (total <= 0) return new Map()
  for (const [k, v] of out) out.set(k, v / total)
  return out
}

/** 確率 rate の物が n 連で 1 個以上出る確率。 */
export const atLeastOne = (rate: number, n: number) => 1 - (1 - rate) ** n

export interface Sim {
  trials: number
  /** 1 個以上出た試行の数。景品は local_id、レアリティは `tag:<local_id>` */
  hit: Map<string, number>
  /** 出た個数の合計（天井で追加された分を含む） */
  got: Map<string, number>
}

/** 試算の結果に影響する入力だけを直列化する（名前や色などの見た目だけの変更では変わらない）。 */
export function simInputKey(g: Gacha, tags: Tag[], n: number): string {
  return JSON.stringify({
    n,
    draw_mode: g.draw_mode,
    pity_count: g.pity_count,
    pity_rules: g.pity_rules,
    pt_per_roll: g.pt.pt_per_roll,
    bundles: g.pt.bundles,
    prizes: g.prizes.map((p) => [p.local_id, p.tag_local_id, p.weight, p.is_lose, p.stock_quantity, p.stock_key ?? null]),
    tags: tags.map((t) => [t.local_id, t.sort_order]),
  })
}

const bump = (m: Map<string, number>, k: string, by = 1) => m.set(k, (m.get(k) ?? 0) + by)

/** まだ何も引いていない 1 人が n 連を 1 回引くのを trials 回。抽選は回す画面と同じ roll()。 */
export function simulateChunk(g: Gacha, tags: Tag[], n: number, trials: number, rng: Rng, acc: Sim = { trials: 0, hit: new Map(), got: new Map() }): Sim {
  const ws: Workspace = { format: 'gacha3-local', version: 1, exported_at: '', name: '', tags, gachas: [g], listeners: [{ local_id: 'sim', name: '' }], draws: [] }
  const tagOf = new Map(g.prizes.map((p) => [p.local_id, p.tag_local_id]))
  for (let i = 0; i < trials; i++) {
    const seen = new Set<string>()
    for (const r of roll(ws, g, 'sim', { mode: 'count', count: n }, rng).results) {
      if (!r.prize_local_id) continue // 好きな物と交換は景品が決まらない
      bump(acc.got, r.prize_local_id)
      seen.add(r.prize_local_id)
      const t = tagOf.get(r.prize_local_id)
      if (t) seen.add(`tag:${t}`)
    }
    for (const k of seen) bump(acc.hit, k)
  }
  acc.trials += trials
  return acc
}

/** 画面を止めないよう chunk 回ずつ区切って回す。stop() が true になったら途中で null を返す。 */
export async function simulate(g: Gacha, tags: Tag[], n: number, trials: number, opt: { rng?: Rng; chunk?: number; stop?: () => boolean } = {}): Promise<Sim | null> {
  const chunk = opt.chunk ?? 500
  let acc: Sim | undefined
  for (let done = 0; done < trials; done += chunk) {
    if (opt.stop?.()) return null
    acc = simulateChunk(g, tags, n, Math.min(chunk, trials - done), opt.rng ?? Math.random, acc)
    await new Promise((r) => setTimeout(r))
  }
  return opt.stop?.() ? null : acc ?? { trials: 0, hit: new Map(), got: new Map() }
}

/** サーバーのガチャを試算用のローカルの形に。重みはサーバーの 1 回の確率にして、固定確率もそのまま回せるようにする。 */
export function fromServerSet(s: GachaSet, tags: PrizeTag[], stock: (fileId: number | null) => number | null): { gacha: Gacha; tags: Tag[] } {
  const tl = (id: number) => `t${id}`, pl = (id: number) => `p${id}`
  const rates = baseRates(s.probability_mode, s.prizes.map((p) => ({ id: pl(p.id), tag: p.tag_id == null ? null : tl(p.tag_id), weight: p.weight, pickup: !!p.is_pickup && !p.is_lose, lose: p.is_lose })),
    new Map(tags.map((t) => [tl(t.id), t.probability])), s.pickup_rate)
  // shortcut: 天井で出す景品の選び方はサーバーでは重みのまま。固定確率で重みと確率の比が違うと天井の分だけずれる、気になったら天井用の重みも渡す
  const prizes: Prize[] = s.prizes.map((p) => ({ local_id: pl(p.id), name: p.name, tag_local_id: p.tag_id == null ? null : tl(p.tag_id), weight: rates.get(pl(p.id)) ?? 0,
    is_lose: p.is_lose, lose_message: p.lose_message, stock_quantity: stock(p.file_id) }))
  const pity_rules: PityRule[] = s.pity_rules.map((r) => ({ type: r.type, n: r.n, quantity: r.quantity, include_haipos: !!r.include_haipos,
    reward: r.reward.kind === 'tag_at_least' ? { kind: 'tag_at_least', tag_local_id: tl(r.reward.tag_id) } : r.reward.kind === 'prize' ? { kind: 'prize', prize_local_id: pl(r.reward.prize_id) } : { kind: 'choice' } }))
  return {
    gacha: { local_id: `g${s.id}`, name: s.name, draw_mode: s.draw_mode, probability_mode: s.probability_mode, pity_count: s.pity_enabled ? s.pity_count : null, pity_rules,
      pt: { pt_per_roll: s.pt_per_roll, bundles: s.bundles, comp_pt: s.comp_pt, haipos_free_rolls: s.haipos_free_rolls }, prizes },
    tags: tags.map((t) => ({ local_id: tl(t.id), name: t.name, color: t.color ?? '#64748b', probability: t.probability ?? 0, sort_order: t.sort_order })),
  }
}
