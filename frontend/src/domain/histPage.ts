// 受け取りページの「引いた記録」（#167、2026-11-22）。サーバーは 1 ガチャ 200 行まで返し、続きは offset で取る。
import type { DLHistorySet } from '../api/types.ts'

export type HistKind = 'all' | 'win' | 'lose' | 'pity'
export type HistRoll = DLHistorySet['rolls'][number]
export interface HistSlot { rows: HistRoll[]; next: number | null }

export const matches = (r: HistRoll, k: HistKind) => k === 'all' || (k === 'win' ? !r.is_lose : k === 'lose' ? r.is_lose : r.is_pity)
export const slotKey = (sid: number, k: HistKind) => `${sid}:${k}`

/**
 * 見せる行。続きが無い（全部来ている）ガチャは今までどおり手元で絞る。
 * 続きがあれば「全部」は受け取った行（＋もっと見るで足した行）、ほかのタブはサーバーで絞った行（need なら取りに行く）。
 */
export function histView(s: DLHistorySet, k: HistKind, slot?: HistSlot): { rows: HistRoll[]; next: number | null; need: boolean } {
  if (s.next_offset == null) return { rows: s.rolls.filter((r) => matches(r, k)), next: null, need: false }
  if (slot) return { rows: slot.rows, next: slot.next, need: false }
  if (k === 'all') return { rows: s.rolls, next: s.next_offset, need: false }
  return { rows: [], next: null, need: true }
}
