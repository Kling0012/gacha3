// ウォッチパーティー（2026-11-22 C-9）: 見る人のページに届いた引きの扱い
import type { WatchDraw } from '../api/types.ts'
import { resultRows, type ResultRow } from './rollItems.ts'

export const KEEP = 20

/** 届いた引きを新しい順に。同じ番号は 1 回だけ（繋ぎ直しで重ねない）、KEEP 件まで */
export function addDraw(list: WatchDraw[], d: WatchDraw): WatchDraw[] {
  return list.some((x) => x.id === d.id) ? list : [d, ...list].slice(0, KEEP)
}

/** 表の行: レアリティの高い順、ハズレは最後 */
export function watchRows(d: WatchDraw): ResultRow[] {
  const order = new Map(d.items.flatMap((i) => (i.tag ? [[i.tag.id, i.tag.sort_order] as [number, number]] : [])))
  return resultRows(d.items.map((i) => ({ ...i, file_id: null, lose_message: null })), new Set(), order)
}
