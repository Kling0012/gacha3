import type { Draw, DrawKind, DrawResult, Gacha, PityReward, Prize, Tag, Workspace } from './types.ts'
import { convertPtToRolls, PtError, costForRolls } from './pt.ts'
import { countOf, tallyOf } from './tally.ts'
import { rank } from './tags.ts'

export type Rng = () => number
type Rec = Record<string, unknown>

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
  undrawn: { paid: number; haipos: number } // 引切などで引けなかった連数（有料分・配ポス分）。#124-3
}

export class RollError extends Error {}

/**
 * 引いた記録から、そのリスナーのそのガチャの状態を出す。
 * 記録から消えた古い分の累計も入れる（#124-4。tally.ts）。
 * 天井の累計は paid（有料の連数。配ポスの無料分とコンプ・天井のおまけは入らない。#124）。「無料の回も含める」ガチャは rolls（pityRolls、#705）。
 */
export function listenerState(ws: Workspace, gachaId: string, listenerId: string) {
  const t = tallyOf(ws, gachaId, listenerId)
  const owned = new Set<string>()
  for (const k of Object.keys(t.prizes)) if (countOf(t.prizes, k) > 0) owned.add(k)
  return { rolls: t.rolls, paid: t.paid, pt: t.pt, haiposUsed: t.haipos > 0, owned }
}

/**
 * 天井の累計（残り全部確定・回数天井・n 連ごと）。既定は有料の連数、ガチャが「無料の回も含める」なら配ポスの無料分も（サーバーの count_paid と同じ、#705）
 */
export function pityRolls(g: Gacha, st: { rolls: number; paid: number }): number {
  return g.pity_counts_free ? st.rolls : st.paid
}

/**
 * 景品ごとに出た数（在庫・引切型の判定用）。listenerId を渡せばそのリスナーだけ、null なら全員。
 */
function drawnCounts(ws: Workspace, gachaId: string, listenerId: string | null) {
  return tallyOf(ws, gachaId, listenerId).prizes
}

/**
 * p が引けるか。引切型は「その人が引いたか」で 1 個まで（セットの引切と重複ありは全員の数で見る）。
 * 在庫は全員の合計で効く（#124-2: 1 人ごとの引き方でも、在庫は自分の分だけでは数えない）。
 * mine = その人（または全員）の出た数、everyone = 全員の出た数、pending = 今回の引きで出た数
 */
function canServe(g: Gacha, p: Prize, mine: Rec, everyone: Rec, pending: Rec): boolean {
  const id = p.local_id
  const now = countOf(pending, id)
  if (g.draw_mode !== 'repeatable' && countOf(mine, id) + now >= 1) return false
  if (p.stock_quantity != null && countOf(everyone, id) + pendingStock(g, p, pending) >= p.stock_quantity) return false
  return true
}

/** 今回の引きで p の在庫から出た数。stock_key が同じ景品は 1 つの在庫なので合わせて数える（サーバーのファイルごとの残り、#609） */
function pendingStock(g: Gacha, p: Prize, pending: Rec): number {
  if (p.stock_key == null) return countOf(pending, p.local_id)
  return g.prizes.reduce((a, q) => a + (q.stock_key === p.stock_key ? countOf(pending, q.local_id) : 0), 0)
}

/** 数える相手: 1 人ごとは「その人の出た数」と「全員の出た数」の 2 つ、ほかはどちらも全員 */
function usage(ws: Workspace, g: Gacha, listenerId: string | null) {
  const everyone = drawnCounts(ws, g.local_id, null)
  return { mine: g.draw_mode === 'exhaustible_target' ? drawnCounts(ws, g.local_id, listenerId) : everyone, everyone }
}

/** 次の天井までの残り（回す画面の 1 行）。累計で数える形だけ。 */
export function nextPities(ws: Workspace, g: Gacha, listenerId: string | null): { label: string; left: number; unit: '連' | 'pt' }[] {
  const st = listenerId ? listenerState(ws, g.local_id, listenerId) : { rolls: 0, paid: 0, pt: 0 }
  const n = pityRolls(g, st)
  const out: { label: string; left: number; unit: '連' | 'pt' }[] = []
  if (g.pity_count) { const left = g.pity_count - n; if (left > 0) out.push({ label: '残り全部確定', left, unit: '連' }) }
  for (const r of g.pity_rules) {
    if (r.n < 1) continue
    if (r.type === 'total_count' && n < r.n) out.push({ label: '回数天井', left: r.n - n, unit: '連' })
    else if (r.type === 'every_n') out.push({ label: `${r.n}連ごと`, left: r.n - (n % r.n), unit: '連' })
    else if (r.type === 'total_pt' && st.pt < r.n) out.push({ label: 'pt 天井', left: r.n - st.pt, unit: 'pt' })
  }
  return out.sort((a, b) => a.left - b.left)
}

/** 引切型の残りの回数（重複ありは null）。引ける物と同じ決まりで数える */
export function exhaustibleLeft(ws: Workspace, g: Gacha, listenerId: string | null): number | null {
  if (g.draw_mode === 'repeatable') return null
  const { mine, everyone } = usage(ws, g, listenerId)
  // 重み 0 の景品は通常の抽選に出ないので数えない（サーバーと同じ、#514）
  return g.prizes.filter((p) => p.weight > 0 && canServe(g, p, mine, everyone, {})).length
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

  const { mine, everyone } = usage(ws, g, listenerId)
  const pending: Rec = {}
  const available = (p: Prize) => canServe(g, p, mine, everyone, pending)
  const take = (p: Prize) => { pending[p.local_id] = countOf(pending, p.local_id) + 1 }

  if (req.mode === 'comp') {
    if (ptSet.comp_pt == null) throw new RollError('コンプが設定されていません')
    const results: DrawResult[] = []
    const out: string[] = []
    for (const p of g.prizes) {
      if (p.is_lose || p.comp_eligible === false) continue // コンプの対象だけ（サーバーと同じ、#515）
      if (g.draw_mode !== 'repeatable' && countOf(mine, p.local_id) + countOf(pending, p.local_id) >= 1) continue // 引切型は、まだ出ていない物だけ
      if (p.stock_quantity != null && countOf(everyone, p.local_id) + pendingStock(g, p, pending) >= p.stock_quantity) { out.push(p.name); continue }
      take(p)
      results.push({ prize_local_id: p.local_id, is_pity: false })
    }
    // 渡す物が 0 個のコンプは断らないが、pt も使わない（サーバーと同じ、#612）
    return { kind: 'comp', pt_spent: results.length ? ptSet.comp_pt : 0, pt_leftover: null, paid_rolls: 0, haipos_rolls: 0, results, stock_out_prize_names: out, undrawn: { paid: 0, haipos: 0 } }
  }

  const results: DrawResult[] = []
  for (let i = 0; i < paid + haipos; i++) {
    // 重み 0 の景品は天井の景品にだけ使い、通常の抽選には出さない（#514）
    const p = pickWeighted(g.prizes.filter((x) => x.weight > 0 && available(x)), rng)
    if (!p) break
    take(p)
    results.push({ prize_local_id: p.local_id, is_pity: false })
  }
  if (results.length === 0) throw new RollError('引ける景品がもうありません')
  // 引切などで頼んだ分を引けなかったときは、引けた分だけ引く（#124-3）。
  // 有料分が前、配ポスは後ろに並ぶので、引けた数から有料分を先に切り詰める。pt と余りは引き直した分で計算し直す
  const undrawn = { paid: 0, haipos: 0 }
  if (results.length < paid + haipos) {
    const drawnPaid = Math.min(paid, results.length)
    undrawn.paid = paid - drawnPaid
    undrawn.haipos = haipos - (results.length - drawnPaid)
    paid = drawnPaid
    haipos = results.length - drawnPaid
    if (req.mode === 'pt') { spent = costForRolls(paid, ptSet.pt_per_roll, ptSet.bundles); leftover = req.pt - spent }
    else if (req.mode === 'count') spent = costForRolls(paid, ptSet.pt_per_roll, ptSet.bundles)
  }

  // 天井の累計は有料の 1 回だけ（配ポスの無料分は入れない。確定枠で置き換えた有料の行は入る。#124）。
  // ガチャが「無料の回も含める」なら、今回引けた配ポスの無料分も足す（サーバーの drawn_for_pity と同じ、#705）
  const before = pityRolls(g, st)
  const after = before + paid + (g.pity_counts_free ? haipos : 0)
  const ptBefore = st.pt
  const ptAfter = ptBefore + spent
  const added: DrawResult[] = []
  const grant = (idx: number, reward: PityReward, qty: number) => {
    for (let k = 0; k < qty; k++) {
      // 好きな物と交換: 景品は配信者があとで選ぶ（サーバーの pending の権利と同じ）
      if (reward.kind === 'choice') { added.push({ prize_local_id: null, is_pity: true, pity_rule_index: idx }); continue }
      const p = pickWeighted(rewardCandidates(g, ws.tags, reward, available), rng)
      // 渡せる景品が残っていない時は、サーバーと同じく何も足さない（#583）
      if (!p) break
      take(p)
      added.push({ prize_local_id: p.local_id, is_pity: true, pity_rule_index: idx })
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
        if (r.is_pity) continue // 前の確定枠で入れた景品は置き換えない（サーバーと同じ、#603）
        const p = pickWeighted(rewardCandidates(g, ws.tags, rule.reward, available), rng)
        if (!p) break
        if (r.prize_local_id) pending[r.prize_local_id] = Math.max(0, countOf(pending, r.prize_local_id) - 1)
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
  // 持っているかは景品とファイル（stock_key）の両方で見る。持っているファイル・この回に渡したファイルの景品は渡さない
  // （サーバーの _collect_pity_prizes と同じ、#707。端末の景品は stock_key が無いので景品だけで見る）
  if (g.pity_count != null && g.pity_count >= 1 && before < g.pity_count && after >= g.pity_count) {
    const have = new Set([...st.owned, ...results.map((r) => r.prize_local_id), ...added.map((r) => r.prize_local_id)])
    const keyOf = new Map(g.prizes.map((p) => [p.local_id, p.stock_key ?? null]))
    const haveKeys = new Set([...have].map((id) => (id == null ? null : keyOf.get(id) ?? null)).filter((k) => k != null))
    for (const p of g.prizes) {
      if (p.is_lose || have.has(p.local_id) || (p.stock_key != null && haveKeys.has(p.stock_key)) || !available(p)) continue
      take(p)
      added.push({ prize_local_id: p.local_id, is_pity: true, pity_rule_index: -1 })
      if (p.stock_key != null) haveKeys.add(p.stock_key)
    }
  }

  return { kind, pt_spent: spent, pt_leftover: leftover, paid_rolls: paid, haipos_rolls: haipos, results: [...results, ...added], stock_out_prize_names: [], undrawn }
}

/** 引けなかった分があるときの 1 行（#124-3）。無ければ空文字 */
export function shortLine(o: RollOutcome): string {
  const left = o.undrawn.paid + o.undrawn.haipos
  if (left <= 0) return ''
  const drawn = o.paid_rolls + o.haipos_rolls
  const haipos = o.undrawn.haipos > 0 ? (o.haipos_rolls > 0 ? `。配ポス特典は ${o.undrawn.haipos} 回残しました` : '。配ポス特典は使っていません') : ''
  return `残りが ${drawn} 回までのため、${drawn} 連だけ引きました${haipos}`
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
