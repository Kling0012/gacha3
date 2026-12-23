// 抽選の記録（DrawLog.vue）の絞り込みチップ・件数・参加者名の表示を作る純粋な関数（Vue に依存しない）。
import type { HistoryView } from './historyDraws.ts'

export type FilterRange = 'all' | 'today' | '7' | '30' | 'custom'
export type FilterState = 'all' | 'live' | 'voided'
export type FilterScope = 'all' | 'event' | 'person'

export interface ActiveFilterChip {
  key: string
  label: string
  kind: 'q' | 'ev' | 'who' | 'mode' | 'range' | 'set' | 'tagMin' | 'st' | 'noLose'
  setId?: number
}

export interface FilterChipInput {
  scope: FilterScope
  view: HistoryView
  q: string
  ev: string
  evLabel: string
  who: string
  whoLabel: string
  mode: string
  modeLabel: string
  range: FilterRange
  from: string
  to: string
  selectedSets: { id: number; name: string }[]
  tagMin: string
  st: FilterState
  noLose: boolean
}

/** 参加者の選択肢ラベル。アーカイブ済みの人にも名前と「アーカイブ」を出す */
export function personOptionLabel(p: { name: string; is_archived?: boolean }): string {
  return p.is_archived ? `${p.name} さん · アーカイブ` : `${p.name} さん`
}

const RANGE_LABELS: Record<Exclude<FilterRange, 'all' | 'custom'>, string> = {
  today: '今日',
  '7': '7 日',
  '30': '30 日',
}

const STATE_LABELS: Record<Exclude<FilterState, 'all'>, string> = {
  live: '有効だけ',
  voided: '取り消しだけ',
}

/** 検索バーの下に出す解除可能なチップ一覧。集計モードでは状態（st）を含めない */
export function buildActiveFilterChips(f: FilterChipInput): ActiveFilterChip[] {
  const chips: ActiveFilterChip[] = []
  const q = f.q.trim()
  if (q) chips.push({ key: 'q', kind: 'q', label: `検索: ${q}` })
  if (f.scope !== 'event' && f.ev) chips.push({ key: 'ev', kind: 'ev', label: `イベント: ${f.evLabel || f.ev}` })
  if (f.scope !== 'person' && f.who) chips.push({ key: 'who', kind: 'who', label: `参加者: ${f.whoLabel || f.who}` })
  if (f.scope === 'event' && f.mode) chips.push({ key: 'mode', kind: 'mode', label: `引き方: ${f.modeLabel || f.mode}` })
  if (f.range !== 'all') {
    const r = f.range === 'custom' ? `${f.from || ''}〜${f.to || ''}` : RANGE_LABELS[f.range]
    chips.push({ key: 'range', kind: 'range', label: `期間: ${r}` })
  }
  for (const g of f.selectedSets) chips.push({ key: `set-${g.id}`, kind: 'set', setId: g.id, label: `ガチャ: ${g.name}` })
  if (f.tagMin) chips.push({ key: 'tagMin', kind: 'tagMin', label: `等級: ${f.tagMin} 以上` })
  if (f.view !== 'sum' && f.st !== 'all') chips.push({ key: 'st', kind: 'st', label: `状態: ${STATE_LABELS[f.st]}` })
  if (f.noLose) chips.push({ key: 'noLose', kind: 'noLose', label: 'ハズレを除く' })
  return chips
}
