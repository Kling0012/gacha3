// #276: 参加者の絞り込み「pt の残高がある人」「リアグが当たった人」
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { activeCount, filterTargets, loadFilters, saveFilters } from '../src/domain/targetFilters.ts'

const list = [
  { id: 1, listener_id: 11, stock_prize_count: 0 },
  { id: 2, listener_id: 12, stock_prize_count: 2 },
  { id: 3, listener_id: null, stock_prize_count: 1 },
  { id: 4, listener_id: 14 },
]
const bal = new Map([[11, 300], [12, 0], [14, 50]])
const balanceOf = (id: number) => bal.get(id) ?? 0

test('何も選ばない時は同じ並びのまま', () => {
  assert.deepEqual(filterTargets(list, { pt: false, real: false }, balanceOf).map((t) => t.id), [1, 2, 3, 4])
})
test('pt の残高がある人だけ・リアグが当たった人だけ・両方', () => {
  assert.deepEqual(filterTargets(list, { pt: true, real: false }, balanceOf).map((t) => t.id), [1, 4])
  assert.deepEqual(filterTargets(list, { pt: false, real: true }, balanceOf).map((t) => t.id), [2, 3])
  assert.deepEqual(filterTargets(list, { pt: true, real: true }, balanceOf).map((t) => t.id), [])
})
test('選んだ絞り込みを覚える', () => {
  const m = new Map<string, string>(); const s = { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) }
  assert.deepEqual(loadFilters(s), { pt: false, real: false })
  saveFilters(s, { pt: true, real: false }); assert.deepEqual(loadFilters(s), { pt: true, real: false }); assert.equal(activeCount(loadFilters(s)), 1)
  m.set('gacha3-targets-filter', '壊れた値'); assert.deepEqual(loadFilters(s), { pt: false, real: false })
})
test('参加者の画面: 絞り込みの札に 2 つの絞り込み（モック 2026-11-28 では畳まずに名簿のカードの上に並べる）', () => {
  const t = readFileSync(new URL('../src/components/account/TargetsTab.vue', import.meta.url), 'utf8')
  assert.match(t, /<fieldset class="pe-tbfit"><legend>絞り込み/)
  assert.ok(t.includes('pt の残高がある人') && t.includes('リアグが当たった人') && t.includes('filterTargets('))
})
