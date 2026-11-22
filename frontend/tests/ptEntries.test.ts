import { test } from 'node:test'
import assert from 'node:assert/strict'
import { balanceOn, drawHeads, fromLocalInput, localInput, ptInput, setBalanceOn, shortText } from '../src/domain/ptEntries.ts'

test('datetime-local と ISO を行き来できる', () => {
  const iso = '2026-11-20T12:34:00.000Z'
  assert.equal(fromLocalInput(localInput(iso)), iso)
  assert.match(localInput(undefined, new Date(2026, 0, 2, 3, 4)), /^2026-01-02T03:04$/)
  assert.equal(fromLocalInput(''), null)
  assert.equal(fromLocalInput('nope'), null)
})

test('pt は 1 以上の整数だけ（全角・カンマも読む）', () => {
  assert.equal(ptInput(' 300 '), 300)
  assert.equal(ptInput('１，２００'), 1200)
  for (const v of ['0', '', '1.5', 'abc', '-50', '10000001']) assert.equal(ptInput(v), null, v)
})

test('残高から使う: 既定はオン、外したメンバーだけ覚える', () => {
  const m = new Map<string, string>()
  const store = { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k) }
  assert.equal(balanceOn(7, store), true)
  setBalanceOn(7, false, store)
  assert.equal(balanceOn(7, store), false)
  assert.equal(balanceOn(8, store), true)
  setBalanceOn(7, true, store)
  assert.equal(balanceOn(7, store), true)
})

test('履歴の見出しは値段のある回の頭だけ', () => {
  const base = { target_name: 'ゆき', gacha_set_name: '通し' }
  const items = [
    { ...base, id: 'd2-1', draw_ref: 'd2', draw_pt: 1000, draw_rolls: 11, balance_used: 600 },
    { ...base, id: 'd2-0', draw_ref: 'd2', draw_pt: 1000, draw_rolls: 11, balance_used: 600 },
    { ...base, id: 'd1-0', draw_ref: 'd1', draw_pt: 100, draw_rolls: 1, balance_used: 0 },
    { ...base, id: 'd0-0', draw_ref: 'd0', draw_pt: 0, draw_rolls: 1, balance_used: 0 },
    { ...base, id: 5, draw_ref: 'r5' },
  ]
  assert.deepEqual([...drawHeads(items)], [['d2-1', 'ゆき · 通し · 11連 · 1,000 pt · 残高から 600'], ['d1-0', 'ゆき · 通し · 1連 · 100 pt']])
  assert.match(shortText(600), /600pt/)
})
