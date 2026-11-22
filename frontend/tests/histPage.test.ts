import { test } from 'node:test'
import assert from 'node:assert/strict'
import { histView, matches, type HistKind } from '../src/domain/histPage.ts'
import type { DLHistorySet } from '../src/api/types.ts'

const roll = (n: number) => ({ roll_number: n, prize_name: n % 5 ? 'しおり' : 'ハズレ', is_lose: n % 5 === 0, is_pity: n % 7 === 0, rolled_at: '2026-11-22T05:00:00Z' })
const set = (n: number, next: number | null): DLHistorySet => ({ gacha_set_id: 1, gacha_set_name: 'g', total_rolls: n, wins: 0, loses: 0, pity_count: 0, rolls: Array.from({ length: Math.min(n, 200) }, (_, i) => roll(i + 1)), next_offset: next })
const kinds: HistKind[] = ['all', 'win', 'lose', 'pity']

test('200 行以下（続きなし）は今までどおり手元で絞る', () => {
  const s = set(120, null)
  for (const k of kinds) {
    const old = s.rolls.filter((r) => k === 'all' || (k === 'win' ? !r.is_lose : k === 'lose' ? r.is_lose : r.is_pity))
    assert.deepEqual(histView(s, k), { rows: old, next: null, need: false })
  }
  // 古い応答（next_offset が無い）も同じ
  const { next_offset: _, ...legacy } = s
  assert.deepEqual(histView(legacy as DLHistorySet, 'lose').rows, s.rolls.filter((r) => matches(r, 'lose')))
})

test('続きがあれば「全部」は受け取った行、ほかのタブは取りに行く、取ったらそれを出す', () => {
  const s = set(10_000, 200)
  assert.deepEqual(histView(s, 'all'), { rows: s.rolls, next: 200, need: false })
  assert.deepEqual(histView(s, 'win'), { rows: [], next: null, need: true })
  const slot = { rows: [roll(5), roll(10)], next: 400 }
  assert.deepEqual(histView(s, 'lose', slot), { rows: slot.rows, next: 400, need: false })
})
