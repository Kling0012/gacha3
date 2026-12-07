// ガチャの並び（#356）: 一覧の並べ方、手で動かす順、取り込む物の検索と追加される等級
import { sortBy } from './sort.ts'

/** own は手動（サーバーの順 = 配信者が決めた順）、last は最近実行した順、new は作成順、name は名前順 */
export type SetSort = 'own' | 'last' | 'new' | 'name'
const KEY: Record<Exclude<SetSort, 'own'>, string> = { last: 'last_rolled_at:desc', new: 'created_at:desc', name: 'name:asc' }
type Sortable = { name: string; created_at: string; last_rolled_at: string | null }

/** 並べた写しを返す。手動はサーバーの順のまま。回していないガチャは最近実行した順の最後 */
export function sortSets<T extends Sortable>(sets: T[], key: SetSort): T[] {
  return key === 'own' ? [...sets] : sortBy(sets, KEY[key], (s, k) => s[k as keyof Sortable])
}

/** from 番目を to 番目へ動かした写し */
export function moveTo<T>(list: T[], from: number, to: number): T[] {
  const a = [...list]
  a.splice(to, 0, ...a.splice(from, 1))
  return a
}

/** 取っ手で動かす先: 指が相手のカード（top・height）の真ん中を越えた時だけ to、越えなければ from のまま。
 *  高さの違うカードで、入れ替えた直後に指の下へ来た相手と行ったり来たりしないため */
export function dragTo(from: number, to: number, y: number, top: number, height: number): number {
  const mid = top + height / 2
  return (to > from && y > mid) || (to < from && y < mid) ? to : from
}

/** 保存する順:動かした順の後ろに、並べ替えに出ていない物（終了したガチャ）をサーバーの順で。全部がちょうど 1 回ずつになる */
export function fullOrder(moved: number[], all: number[]): number[] {
  const seen = new Set(moved)
  return [...moved, ...all.filter((id) => !seen.has(id))]
}

/** 取り込む候補をガチャ名かイベント名で探す（単体のガチャはイベント名が無い） */
export function searchSources<T extends { name: string; project_name: string | null }>(items: T[], q: string): T[] {
  const k = q.trim().toLowerCase()
  return k ? items.filter((x) => x.name.toLowerCase().includes(k) || (x.project_name ?? '').toLowerCase().includes(k)) : items
}

/** 選んだ物を取り込むと、このイベントに追加される等級の名前（重ねない・最初に出た順） */
export function addedTagNames(picked: { new_tag_names: string[] }[]): string[] {
  return [...new Set(picked.flatMap((x) => x.new_tag_names))]
}
