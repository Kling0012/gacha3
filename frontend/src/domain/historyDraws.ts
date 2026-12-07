// 履歴の見せ方（#274）: 既定は 1 回の引き 1 行。開くと景品ごとの個数、1 連ずつは開いた中で
import type { DrawRow, GlobalDrawPage, GlobalDrawRow, HistoryItem } from '../api/types.ts'
import type { Row } from './summary.ts'

export type HistoryView = 'draws' | 'list' | 'sum'
const KEY = 'gacha3-history-view'
type Store = { getItem(k: string): string | null; setItem(k: string, v: string): void }
export function loadView(s: Store): HistoryView {
  const v = s.getItem(KEY)
  return v === 'list' || v === 'sum' ? v : 'draws'
}
export function saveView(s: Store, v: HistoryView) { s.setItem(KEY, v) }

const n = (x: number) => x.toLocaleString('ja-JP')
/** 連数。絞り込みで引きの一部だけが当たった時は「個数/連数」 */
export function rollsText(d: Pick<DrawRow, 'rolls' | 'draw_rolls'>): string {
  return d.draw_rolls != null && d.draw_rolls !== d.rolls ? `${n(d.rolls)}/${n(d.draw_rolls)}連` : `${n(d.rolls)}連`
}

/** その回の景品をまとめて保存できるか（#387）。取り消した回とハズレだけの回は出さない */
export const canSaveDraw = (d: Pick<DrawRow, 'voided' | 'items'>) => !d.voided && d.items.some((x) => !x.is_lose)

/** 1 連 1 行を 1 回の引きにまとめる（デモの偽サーバー用）。サーバーの /gacha-history/draws と同じ形 */
export function groupDraws(rows: HistoryItem[]): DrawRow[] {
  const m = new Map<string, DrawRow>()
  for (const r of rows) {
    const g = r.draw_id != null ? `d${r.draw_id}` : `${r.gacha_set_id}:${r.target_id}:${r.rolled_at}`
    let d = m.get(g)
    if (!d) {
      d = { key: r.draw_id != null ? g : `r${r.id}`, draw_ref: r.draw_id != null ? g : null, at: r.rolled_at, target_id: r.target_id, target_name: r.target_name, target_archived: r.target_archived,
        gacha_set_id: r.gacha_set_id, gacha_set_name: r.gacha_set_name, rolls: 0, draw_rolls: r.draw_rolls ?? null, pt: r.draw_pt ?? 0, balance_used: r.balance_used ?? 0, voided: !!r.voided, items: [] }
      m.set(g, d)
    }
    d.rolls++
    let it = d.items.find((x) => x.prize_id === r.prize_id)
    if (!it) { it = { prize_id: r.prize_id, prize_name: r.prize_name, is_lose: r.is_lose, tag: null, count: 0, pity_count: 0 }; d.items.push(it) }
    it.count++
    if (r.is_pity) it.pity_count++
  }
  for (const d of m.values()) if (d.draw_ref == null && d.rolls === 1) d.draw_ref = d.key
  return [...m.values()]
}

/** 全部のイベントの引きを 1 つの一覧に（デモの偽サーバー用）。サーバーの /api/gacha-history/draws と同じ形:
 *  新しい順に並べて区切り、合計は区切る前の全部の行から数える */
export function mergeDraws(groups: { project: { id: number; name: string }; rows: DrawRow[] }[], page: number, size: number): GlobalDrawPage {
  const all: GlobalDrawRow[] = groups.flatMap(({ project, rows }) => rows.map((r) => ({ ...r, project_id: project.id, project_name: project.name })))
  all.sort((a, b) => b.at.localeCompare(a.at) || (b.project_id ?? 0) - (a.project_id ?? 0))
  const summary = { draw_count: all.length, roll_count: all.reduce((s, r) => s + r.rolls, 0), pt_total: all.reduce((s, r) => s + r.pt, 0) }
  return { items: all.slice((page - 1) * size, page * size), total: all.length, page, page_size: size, pages: all.length ? Math.ceil(all.length / size) : 0, summary }
}

// ---- 抽選の記録の一覧（全部のイベント・イベントの中・参加者の詳細で共通、モック 2026-11-28 の履歴の形）
const dkey = (d: Date) => `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`
/** 日ごとのまとまりの見出し: 今日・昨日を前に付け、年が違えば年も出す。例「今日 · 11/28 土曜」。モックの括弧は使わない（noParens） */
export function dayLabel(iso: string, now = new Date()): string {
  const d = new Date(iso); const y = new Date(now); y.setDate(y.getDate() - 1)
  const pre = dkey(d) === dkey(now) ? '今日 · ' : dkey(d) === dkey(y) ? '昨日 · ' : ''
  return `${pre}${d.getFullYear() !== now.getFullYear() ? `${d.getFullYear()}/` : ''}${d.getMonth() + 1}/${d.getDate()} ${'日月火水木金土'[d.getDay()]}曜`
}
/** 並びを変えずに、続く同じ日の行を 1 つにまとめる */
export function byDay<T>(rows: T[], atOf: (x: T) => string): { key: string; at: string; rows: T[] }[] {
  const out: { key: string; at: string; rows: T[] }[] = []
  for (const x of rows) { const k = dkey(new Date(atOf(x))); const last = out[out.length - 1]; if (last?.key === k) last.rows.push(x); else out.push({ key: k, at: atOf(x), rows: [x] }) }
  return out
}
/** 期間の札（今日・7 日・30 日）の始まり。端末の日付の 0 時から数える */
export function rangeStart(v: 'today' | '7' | '30', now = new Date()): string {
  const d = new Date(now); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - (v === 'today' ? 0 : Number(v) - 1)); return d.toISOString()
}
/** 集計と CSV の 1 連 1 行（summary.ts の Row）に広げる。取り消した回は数えない */
export function drawsToRows(draws: DrawRow[], at: (iso: string) => string): Row[] {
  return draws.filter((d) => !d.voided).flatMap((d) => d.items.flatMap((it) => Array.from({ length: it.count }, (_, i) => ({
    at: at(d.at), listener: d.target_name ?? '', gacha: d.gacha_set_name ?? '', prize: it.prize_name ?? '', tag: it.is_lose ? null : it.tag?.name ?? null, is_lose: it.is_lose, is_pity: i < it.pity_count,
  }))))
}
/** 当たった景品（ハズレと取り消しを除く）を ガチャ×景品 で数え、等級の高い順に */
export function prizeTally(draws: GlobalDrawRow[]) {
  const m = new Map<string, { key: string; name: string; gacha: string; event: string; tag: DrawRow['items'][number]['tag']; n: number }>()
  for (const d of draws) if (!d.voided) for (const it of d.items) {
    if (it.is_lose) continue
    const key = `${d.project_id}:${d.gacha_set_id}:${it.prize_id ?? it.prize_name}`
    const e = m.get(key) ?? { key, name: it.prize_name ?? '', gacha: d.gacha_set_name ?? '', event: d.project_name ?? '', tag: it.tag, n: 0 }
    e.n += it.count; m.set(key, e)
  }
  return [...m.values()].sort((a, b) => (b.tag?.sort_order ?? -1) - (a.tag?.sort_order ?? -1) || (a.tag?.name ?? '').localeCompare(b.tag?.name ?? '', 'ja') || b.n - a.n)
}
/** 全部のページを読む（集計・当たった景品の一覧用）。1 ページは 100 件まで */
export async function allPages<T>(get: (page: number) => Promise<{ items: T[]; pages: number }>): Promise<T[]> {
  const out: T[] = []
  for (let p = 1; ; p++) { const r = await get(p); out.push(...r.items); if (p >= r.pages) return out }
}
