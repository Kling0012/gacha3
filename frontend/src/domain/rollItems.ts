// 引いた結果は景品ごとのまとめで受け取る（2026-11-22 軽量化。サーバーは 1 連 1 個の一覧を返さない）。
import type { RollItem, RollResult } from '../api/types.ts'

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
