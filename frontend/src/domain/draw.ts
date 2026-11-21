import type { Draw, DrawKind, DrawResult, Gacha, PityReward, Prize, Tag, Workspace } from './types.ts'
import { MAX_ROLLS } from './types.ts'
import { convertPtToRolls, PtError, costForRolls } from './pt.ts'
import { rank } from './tags.ts'

export type Rng = () => number

export type RollRequest =
  | { mode: 'count'; count: number; haipos?: boolean }
  | { mode: 'pt'; pt: number; haipos?: boolean }
  | { mode: 'haipos' }
  | { mode: 'comp' }

export interface RollOutcome {
  kind: DrawKind
  pt_spent: number
  pt_leftover: number | null
  paid_rolls: number
  haipos_rolls: number
  results: DrawResult[]
  stock_out_prize_names: string[]
}

export class RollError extends Error {}

/** 引いた記録から、そのリスナーのそのガチャの状態を出す。 */
export function listenerState(ws: Workspace, gachaId: string, listenerId: string) {
  let rolls = 0
  let pt = 0
  let haiposUsed = false
  const owned = new Set<string>()
  for (const d of ws.draws) {
    if (d.gacha_local_id !== gachaId || d.listener_local_id !== listenerId) continue
    if (d.kind !== 'comp') { rolls += d.paid_rolls + d.haipos_rolls; pt += d.pt_spent }
    if (d.haipos_rolls > 0) haiposUsed = true
    for (const r of d.results) if (r.prize_local_id) owned.add(r.prize_local_id)
  }
  return { rolls, pt, haiposUsed, owned }
}

/** 景品ごとに出た数（在庫・引切型の判定用）。 */
function drawnCounts(ws: Workspace, gachaId: string, listenerId: string | null) {
  const m = new Map<string, number>()
  for (const d of ws.draws) {
    if (d.gacha_local_id !== gachaId) continue
    if (listenerId && d.listener_local_id !== listenerId) continue
    for (const r of d.results) if (r.prize_local_id) m.set(r.prize_local_id, (m.get(r.prize_local_id) ?? 0) + 1)
  }
  return m
}

/** 次の天井までの残り（回す画面の 1 行）。累計で数える形だけ。 */
export function nextPities(ws: Workspace, g: Gacha, listenerId: string | null): { label: string; left: number; unit: '連' | 'pt' }[] {
  const st = listenerId ? listenerState(ws, g.local_id, listenerId) : { rolls: 0, pt: 0 }
  const out: { label: string; left: number; unit: '連' | 'pt' }[] = []
  if (g.pity_count) { const left = g.pity_count - st.rolls; if (left > 0) out.push({ label: '残り全部確定', left, unit: '連' }) }
  for (const r of g.pity_rules) {
    if (r.n < 1) continue
    if (r.type === 'total_count' && st.rolls < r.n) out.push({ label: '回数天井', left: r.n - st.rolls, unit: '連' })
    else if (r.type === 'every_n') out.push({ label: `${r.n}連ごと`, left: r.n - (st.rolls % r.n), unit: '連' })
    else if (r.type === 'total_pt' && st.pt < r.n) out.push({ label: 'pt 天井', left: r.n - st.pt, unit: 'pt' })
  }
  return out.sort((a, b) => a.left - b.left)
}

/** 引切型の残りの回数（重複ありは null）。 */
export function exhaustibleLeft(ws: Workspace, g: Gacha, listenerId: string | null): number | null {
  if (g.draw_mode === 'repeatable') return null
  const counts = drawnCounts(ws, g.local_id, g.draw_mode === 'exhaustible_target' ? listenerId : null)
  return g.prizes.filter((p) => (counts.get(p.local_id) ?? 0) < 1 && (p.stock_quantity == null || p.stock_quantity > 0)).length
}

/** 確率（%）。weight の相対比。 */
export function prizeRates(g: Gacha): Map<string, number> {
  const total = g.prizes.reduce((s, p) => s + Math.max(0, p.weight), 0)
  const m = new Map<string, number>()
  for (const p of g.prizes) m.set(p.local_id, total > 0 ? (Math.max(0, p.weight) / total) * 100 : 0)
  return m
}

function pickWeighted(cands: Prize[], rng: Rng): Prize | null {
  const total = cands.reduce((s, p) => s + Math.max(0, p.weight), 0)
  if (cands.length === 0) return null
  if (total <= 0) return cands[Math.floor(rng() * cands.length)]
  let x = rng() * total
  for (const p of cands) {
    x -= Math.max(0, p.weight)
    if (x < 0) return p
  }
  return cands[cands.length - 1]
}

export function rewardCandidates(g: Gacha, tags: Tag[], reward: PityReward, available: (p: Prize) => boolean): Prize[] {
  if (reward.kind === 'choice') return []
  if (reward.kind === 'prize') return g.prizes.filter((p) => p.local_id === reward.prize_local_id && !p.is_lose && available(p))
  const byId = new Map(tags.map((t) => [t.local_id, t]))
  const minTag = byId.get(reward.tag_local_id)
  if (!minTag) return []
  // sort_order が大きいほど上（サーバーの既定 N=0…LR=5）。指定以上 = rank ≥ 指定。
  const min = rank(minTag)
  return g.prizes.filter((p) => !p.is_lose && p.tag_local_id != null && rank(byId.get(p.tag_local_id)) >= min && available(p))
}

/**
 * 1 回の「引く」。docs/spec-p0.md 3 章・3.1 の決まり。ws は読むだけで書き換えない。
 */
export function roll(ws: Workspace, g: Gacha, listenerId: string, req: RollRequest, rng: Rng = Math.random): RollOutcome {
  const st = listenerState(ws, g.local_id, listenerId)
  const ptSet = g.pt
  let paid = 0
  let haipos = 0
  let spent = 0
  let leftover: number | null = null
  let kind: DrawKind = 'count'

  const wantHaipos = req.mode === 'haipos' || ((req.mode === 'count' || req.mode === 'pt') && req.haipos)
  if (wantHaipos) {
    if (ptSet.haipos_free_rolls == null) throw new RollError('配ポス特典が設定されていません')
    if (st.haiposUsed) throw new RollError('配ポス特典は使用済みです')
    haipos = ptSet.haipos_free_rolls
  }
  if (req.mode === 'pt') {
    if (ptSet.pt_per_roll == null) throw new RollError('このガチャは pt を使いません')
    try {
      const c = convertPtToRolls(req.pt, ptSet.pt_per_roll, ptSet.bundles)
      paid = c.rolls; spent = c.spent; leftover = c.leftover
    } catch (e) {
      if (e instanceof PtError) throw new RollError(e.message)
      throw e
    }
    kind = 'pt'
  } else if (req.mode === 'count') {
    if (!Number.isInteger(req.count) || req.count < 1) throw new RollError('1 回以上にしてください')
    paid = req.count
    spent = costForRolls(paid, ptSet.pt_per_roll, ptSet.bundles) // 連数から記録する pt（値段が無ければ 0）
  } else if (req.mode === 'haipos') {
    kind = 'pt'
  }
  if (paid + haipos > MAX_ROLLS) throw new RollError(`${MAX_ROLLS} 連を超えます`)

  const counts = drawnCounts(ws, g.local_id, g.draw_mode === 'exhaustible_target' ? listenerId : null)
  const pending = new Map<string, number>()
  const available = (p: Prize) => {
    const used = (counts.get(p.local_id) ?? 0) + (pending.get(p.local_id) ?? 0)
    if (g.draw_mode !== 'repeatable' && used >= 1) return false
    if (p.stock_quantity != null && used >= p.stock_quantity) return false
    return true
  }
  const take = (p: Prize) => pending.set(p.local_id, (pending.get(p.local_id) ?? 0) + 1)

  if (req.mode === 'comp') {
    if (ptSet.comp_pt == null) throw new RollError('コンプが設定されていません')
    const results: DrawResult[] = []
    const out: string[] = []
    for (const p of g.prizes) {
      if (p.is_lose) continue
      const used = counts.get(p.local_id) ?? 0
      if (g.draw_mode !== 'repeatable' && used >= 1) continue // 引切型は、まだ出ていない物だけ
      if (p.stock_quantity != null && used >= p.stock_quantity) { out.push(p.name); continue }
      take(p)
      results.push({ prize_local_id: p.local_id, is_pity: false })
    }
    return { kind: 'comp', pt_spent: ptSet.comp_pt, pt_leftover: null, paid_rolls: 0, haipos_rolls: 0, results, stock_out_prize_names: out }
  }

  const results: DrawResult[] = []
  for (let i = 0; i < paid + haipos; i++) {
    const p = pickWeighted(g.prizes.filter(available), rng)
    if (!p) break
    take(p)
    results.push({ prize_local_id: p.local_id, is_pity: false })
  }

  const rollsNow = paid + haipos
  const before = st.rolls
  const after = before + rollsNow
  const ptBefore = st.pt
  const ptAfter = ptBefore + spent
  const added: DrawResult[] = []
  const grant = (idx: number, reward: PityReward, qty: number) => {
    for (let k = 0; k < qty; k++) {
      const p = pickWeighted(rewardCandidates(g, ws.tags, reward, available), rng)
      if (p) { take(p); added.push({ prize_local_id: p.local_id, is_pity: true, pity_rule_index: idx }) }
      else added.push({ prize_local_id: null, is_pity: true, pity_rule_index: idx }) // 交換・持ち越し
    }
  }
  g.pity_rules.forEach((rule, idx) => {
    if (rule.n < 1) return
    if (rule.type === 'per_draw') {
      // 配ポスの無料分を連数に入れるかはルールごと（既定は入れない＝サーバーと同じ）。有料分は前、無料分は後ろに並ぶ
      const drawn = Math.min(results.length, paid + (rule.include_haipos ? haipos : 0))
      if (drawn < rule.n || rule.reward.kind === 'choice') return
      const ok = new Set(rewardCandidates(g, ws.tags, rule.reward, () => true).map((p) => p.local_id))
      let have = results.slice(0, drawn).filter((r) => r.prize_local_id && ok.has(r.prize_local_id)).length
      for (let j = drawn - 1; j >= 0 && have < rule.quantity; j--) {
        const r = results[j]
        if (r.prize_local_id && ok.has(r.prize_local_id)) continue
        const p = pickWeighted(rewardCandidates(g, ws.tags, rule.reward, available), rng)
        if (!p) break
        if (r.prize_local_id) pending.set(r.prize_local_id, (pending.get(r.prize_local_id) ?? 1) - 1)
        take(p)
        results[j] = { prize_local_id: p.local_id, is_pity: true, pity_rule_index: idx }
        have++
      }
    } else if (rule.type === 'every_n') {
      const times = Math.floor(after / rule.n) - Math.floor(before / rule.n)
      if (times > 0) grant(idx, rule.reward, rule.quantity * times)
    } else if (rule.type === 'total_count') {
      if (before < rule.n && after >= rule.n) grant(idx, rule.reward, rule.quantity)
    } else if (rule.type === 'total_pt') {
      if (ptBefore < rule.n && ptAfter >= rule.n) grant(idx, rule.reward, rule.quantity)
    }
  })

  // 既存の天井（サーバーの pity_count）: 累計が初めて n 連に届いた回に、まだ持っていない当たりを全部 1 個ずつ。
  if (g.pity_count != null && g.pity_count >= 1 && before < g.pity_count && after >= g.pity_count) {
    const have = new Set([...st.owned, ...results.map((r) => r.prize_local_id), ...added.map((r) => r.prize_local_id)])
    for (const p of g.prizes) {
      if (p.is_lose || have.has(p.local_id) || !available(p)) continue
      take(p)
      added.push({ prize_local_id: p.local_id, is_pity: true, pity_rule_index: -1 })
    }
  }

  return { kind, pt_spent: spent, pt_leftover: leftover, paid_rolls: paid, haipos_rolls: haipos, results: [...results, ...added], stock_out_prize_names: [] }
}

export function toDraw(o: RollOutcome, gachaId: string, listenerId: string, id: string, at = new Date()): Draw {
  return {
    local_id: id,
    gacha_local_id: gachaId,
    listener_local_id: listenerId,
    kind: o.kind,
    pt_spent: o.pt_spent,
    paid_rolls: o.paid_rolls,
    haipos_rolls: o.haipos_rolls,
    at: at.toISOString(),
    results: o.results,
  }
}

/** X 用の文（4 章）。140 字を超えたら景品名を「ほか n 件」に畳む。 */
export function shareText(listener: string, gacha: string, rolls: number, names: string[], link: string | null): string {
  const head = `${listener}さん ${gacha} ${rolls}連 の結果: `
  const tail = link ? ` ${link}` : ''
  const grouped = groupNames(names)
  for (let k = grouped.length; k >= 0; k--) {
    const rest = grouped.length - k
    const body = grouped.slice(0, k).join('、') + (rest > 0 ? `${k > 0 ? '、' : ''}ほか ${rest} 件` : '')
    const text = head + body + tail
    if ([...text].length <= 140 || k === 0) return text
  }
  return head + tail
}

function groupNames(names: string[]): string[] {
  const m = new Map<string, number>()
  for (const n of names) m.set(n, (m.get(n) ?? 0) + 1)
  return [...m].map(([n, c]) => (c > 1 ? `${n}×${c}` : n))
}
