// ログインして使うガチャのプリセット。中身は端末のガチャの雛形（templates.ts）と同じ物を、サーバーの形に直して使う。
// レアリティはプロジェクトにある同じ名前の物を使い、無い物だけを作る。景品はファイル無しの仮置き（役職ガチャだけは肩書きのテキスト）。
import type { PrizeTag, ServerPityRule } from '../api/types.ts'
import { DEFAULT_TAGS, fromTemplate, TEMPLATES, type TemplateId } from './templates.ts'
import { LOSE_TAG_ID } from './tags.ts'

export type PresetId = Exclude<TemplateId, 'blank'>
/** 一覧に出す値は雛形の中身から作る（名前はガチャの名前、値段は実際の pt） */
export const PRESETS = TEMPLATES.filter((t): t is (typeof TEMPLATES)[number] & { id: PresetId } => t.id !== 'blank').map((t) => {
  const g = fromTemplate(t.id)
  const b = g.pt.bundles[0]
  const price = g.pt.pt_per_roll == null ? '' : `1回 ${g.pt.pt_per_roll.toLocaleString('ja-JP')}pt${b ? `・${b.rolls}連 ${b.pt.toLocaleString('ja-JP')}pt` : ''}`
  return { id: t.id, label: t.name, name: g.name, price, prizes: g.prizes.length }
})

/** サーバーの重みは整数。端末の雛形の重み（17.5 など）を 10 倍して丸める。比率は変わらない */
export const WEIGHT_SCALE = 10

export type PresetTag = { name: string; color: string; sort_order: number }
export type PresetPrize = { name: string; tag: string | null; weight: number; is_lose: boolean; lose_message: string | null; text: boolean }
export type PresetPlan = {
  name: string
  /** プロジェクトに無いので作るレアリティ（上から順） */
  createTags: PresetTag[]
  pt_per_roll: number | null
  bundles: { pt: number; rolls: number }[]
  comp_pt: number | null
  haipos_free_rolls: number | null
  /** reward.tag は レアリティの名前。作った後に id へ直す（ruleFor） */
  pity: { type: ServerPityRule['type']; n: number; quantity: number; tag: string }[]
  prizes: PresetPrize[]
}

const norm = (s: string) => s.trim().normalize('NFKC').toLowerCase()
export const findTag = (tags: Pick<PrizeTag, 'name'>[], name: string) => tags.find((t) => norm(t.name) === norm(name))

/** 足りないレアリティの sort_order。プロジェクトにある同じ系列（SSR・SR・R・N）の間に入れ、上下の向きを保つ */
function placeMissing(need: string[], tags: Pick<PrizeTag, 'name' | 'sort_order'>[]): PresetTag[] {
  const def = DEFAULT_TAGS.filter((t) => t.local_id !== LOSE_TAG_ID)
  const order = def.map((t) => t.name) // 上から順
  const have = new Map(order.map((n) => [n, findTag(tags, n) as Pick<PrizeTag, 'sort_order'> | undefined]))
  const out: PresetTag[] = []
  for (const n of order) {
    if (!need.includes(n) || have.get(n)) continue
    const i = order.indexOf(n)
    let so: number | null = null
    for (let j = i - 1; j >= 0 && so == null; j--) { const a = have.get(order[j]); if (a) so = a.sort_order - (i - j) }
    for (let k = i + 1; k < order.length && so == null; k++) { const b = have.get(order[k]); if (b) so = b.sort_order + (k - i) }
    const d = def[i]
    out.push({ name: n, color: d.color, sort_order: Math.max(0, so ?? d.sort_order) })
  }
  return out
}

export function presetPlan(id: PresetId, tags: Pick<PrizeTag, 'name' | 'sort_order'>[]): PresetPlan {
  const g = fromTemplate(id)
  const nameOf = new Map(DEFAULT_TAGS.map((t) => [t.local_id, t.name]))
  const prizes: PresetPrize[] = g.prizes.map((p) => ({
    name: p.name,
    tag: p.is_lose || !p.tag_local_id ? null : nameOf.get(p.tag_local_id) ?? null,
    weight: Math.max(1, Math.round(p.weight * WEIGHT_SCALE)),
    is_lose: p.is_lose,
    lose_message: p.is_lose ? '残念…また来てね' : null,
    text: id === 'role' && !p.is_lose,
  }))
  const pity = g.pity_rules.flatMap((r) => (r.reward.kind === 'tag_at_least' ? [{ type: r.type, n: r.n, quantity: r.quantity, tag: nameOf.get(r.reward.tag_local_id) ?? '' }] : []))
  const need = [...new Set([...prizes.flatMap((p) => (p.tag ? [p.tag] : [])), ...pity.map((r) => r.tag)])]
  return {
    name: g.name,
    createTags: placeMissing(need, tags),
    pt_per_roll: g.pt.pt_per_roll,
    bundles: g.pt.bundles.map((b) => ({ pt: b.pt, rolls: b.rolls })),
    comp_pt: g.pt.comp_pt,
    haipos_free_rolls: g.pt.haipos_free_rolls,
    pity,
    prizes,
  }
}

/** 作った後のレアリティで天井の決まりを直す。見つからない物は外す */
export function rulesFor(plan: PresetPlan, tags: Pick<PrizeTag, 'id' | 'name'>[]): ServerPityRule[] {
  return plan.pity.flatMap((r) => {
    const t = findTag(tags, r.tag) as Pick<PrizeTag, 'id'> | undefined
    return t ? [{ type: r.type, n: r.n, quantity: r.quantity, reward: { kind: 'tag_at_least' as const, tag_id: t.id } }] : []
  })
}

type PresetApi = Pick<import('../api/types.ts').Api, 'listTags' | 'createTag' | 'createSet' | 'addPrize' | 'deleteSet' | 'getSet'>

/** プリセットからガチャを作る。景品の途中で失敗したら作りかけのガチャを消す（レアリティは残す） */
export async function createFromPreset(api: PresetApi, pid: number, id: PresetId, opt: { name?: string; draw_mode?: import('../api/types.ts').GachaSet['draw_mode'] } = {}) {
  const before = await api.listTags(pid)
  const plan = presetPlan(id, before)
  for (const t of plan.createTags) await api.createTag(pid, t)
  const tags = plan.createTags.length ? await api.listTags(pid) : before
  const s = await api.createSet(pid, {
    name: opt.name?.trim() || plan.name, draw_mode: opt.draw_mode ?? 'repeatable',
    pt_per_roll: plan.pt_per_roll, bundles: plan.bundles, comp_pt: plan.comp_pt, haipos_free_rolls: plan.haipos_free_rolls,
    ...(plan.pity.length ? { pity_rules: rulesFor(plan, tags) } : {}),
  })
  try {
    for (const p of plan.prizes) {
      const t = p.tag ? (findTag(tags, p.tag) as Pick<PrizeTag, 'id'> | undefined) : undefined
      await api.addPrize(pid, s.id, { name: p.name, weight: p.weight, is_lose: p.is_lose, lose_message: p.lose_message, tag_id: t?.id ?? null, file_id: null, placeholder: !p.text })
    }
  } catch (e) {
    await api.deleteSet(pid, s.id).catch(() => undefined)
    throw e
  }
  return api.getSet(pid, s.id)
}
