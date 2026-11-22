import { test } from 'node:test'
import assert from 'node:assert/strict'
import { summarize, toCsv, historyCsv, type Row } from '../src/domain/summary.ts'

const r = (listener: string, prize: string, tag: string | null, lose = false): Row => ({ at: '2026-11-18T12:00:00Z', listener, gacha: 'G', prize, tag, is_lose: lose, is_pity: false })
const rank = (t: string | null) => ({ SSR: 3, SR: 2, R: 1, N: 0 } as Record<string, number>)[t ?? ''] ?? -1

test('集計: 景品別の総数と当選者数、リスナー別の個数。ハズレは除く', () => {
  const rows = [r('A', '壁紙', 'R'), r('A', '壁紙', 'R'), r('B', '壁紙', 'R'), r('A', 'ボイス', 'SSR'), r('B', 'ハズレ', null, true)]
  const s = summarize(rows, rank)
  assert.equal(s.rolls, 5); assert.equal(s.wins, 4); assert.equal(s.loses, 1)
  assert.deepEqual(s.prizes.map((p) => [p.prize, p.total, p.winners]), [['ボイス', 1, 1], ['壁紙', 3, 2]])
  assert.deepEqual(s.listeners.map((l) => [l.listener, l.total]), [['A', 3], ['B', 1]])
})

test('CSV: 見出し・BOM・カンマと引用符の逃がし', () => {
  const csv = toCsv([r('A, "x"', '壁紙', 'R')], rank)
  assert.ok(csv.startsWith('\uFEFFメンバー,レアリティ,景品,個数\r\n'))
  assert.ok(csv.includes('"A, ""x""",R,壁紙,1'))
  assert.equal(historyCsv([r('A', 'ハズレ', null, true)]).split('\r\n')[1], '2026-11-18T12:00:00Z,A,G,,ハズレ,1,')
})
