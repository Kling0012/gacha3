// 引いた結果は景品ごとのまとめで受け取る（2026-11-22 軽量化。サーバーは 1 連 1 個の一覧を返さない）。
import type { DrawDetail, RollItem, RollResult } from '../api/types.ts'

/** 1 連 1 個の結果を景品ごとにまとめる（最初に出た順）。サーバーの summarize_roll_results と同じ。 */
export function itemsOf(results: RollResult[]): RollItem[] {
  const m = new Map<number | null, RollItem>()
  for (const r of results) {
    let it = m.get(r.prize_id)
    if (!it) {
      it = { prize_id: r.prize_id, prize_name: r.prize_name, is_lose: r.is_lose, lose_message: r.lose_message, file_id: r.file_id, tag: r.tag, count: 0, pity_count: 0 }
      m.set(r.prize_id, it)
    }
    it.count++
    if (r.is_pity) it.pity_count++
  }
  return [...m.values()]
}

export interface ResultRow { key: string; name: string; tag: { name: string; color: string | null } | null; n: number; pity: boolean; isNew: boolean; sort: number; lose: boolean; msg: string | null }

/** 結果の表の行（回す画面・カード画像・共有の文）。owned は引く前に持っていた景品、tagOrder はレアリティの並び。 */
export function resultRows(items: RollItem[], owned: Set<number>, tagOrder: Map<number, number>): ResultRow[] {
  const m = new Map<string, ResultRow>()
  for (const r of items) {
    const key = r.prize_id != null ? String(r.prize_id) : 'choice'
    const cur = m.get(key) ?? { key, name: r.prize_name, tag: r.tag, n: 0, pity: false, isNew: r.prize_id != null && !r.is_lose && !owned.has(r.prize_id),
      sort: r.is_lose ? 999 : r.prize_id == null ? -999 : -(r.tag ? tagOrder.get(r.tag.id) ?? 0 : -1), lose: r.is_lose, msg: r.lose_message }
    cur.n += r.count
    cur.pity ||= r.pity_count > 0
    m.set(key, cur)
  }
  return [...m.values()].sort((a, b) => a.sort - b.sort)
}

export const rollCount = (items: RollItem[]) => items.reduce((a, x) => a + x.count, 0)

type PrizeRef = { id: number; tag_id: number | null; file_id: number | null; lose_message: string | null }
type TagRef = { id: number; name: string; color: string | null }
/** 直した後の 1 回の引き（DrawDetail）を、回す画面の結果の形に戻す（#273）。タグ・ファイル・ハズレの文は景品から。
 *  「好きな物と交換」（景品が決まっていない天井）は引きの中身に無いので、前の結果から残す。取り消した回は空。 */
export function itemsFromDetail(d: DrawDetail, prev: RollItem[], prizes: PrizeRef[], tags: TagRef[]): RollItem[] {
  if (d.voided) return []
  const P = new Map(prizes.map((p) => [p.id, p]))
  const T = new Map(tags.map((t) => [t.id, t]))
  const out: RollItem[] = d.items.map((it) => {
    const p = P.get(it.prize_id)
    const t = p?.tag_id != null ? T.get(p.tag_id) : undefined
    return { prize_id: it.prize_id, prize_name: it.prize_name ?? '景品', is_lose: it.is_lose, file_id: p?.file_id ?? null,
      lose_message: it.is_lose ? p?.lose_message ?? null : null, tag: t ? { id: t.id, name: t.name, color: t.color } : null, count: it.count, pity_count: it.pity_count }
  })
  return [...out, ...prev.filter((x) => x.prize_id == null)]
}
