import { test } from 'node:test'
import assert from 'node:assert/strict'
import { cardRows } from '../src/domain/card.ts'

test('cardRows: ハズレは 1 行にまとめて最後', () => {
  const r = cardRows([{ name: 'A', tag: 'SR', n: 1 }, { name: 'はずれ1', n: 3, lose: true }, { name: 'B', tag: 'N', n: 2 }, { name: 'はずれ2', n: 2, lose: true }])
  assert.deepEqual(r.map((x) => [x.name, x.n, x.muted]), [['A', 1, false], ['B', 2, false], ['ハズレ', 5, true]])
})

test('cardRows: 入りきらない分は「ほか n 種」で数を合わせる', () => {
  const rows = Array.from({ length: 20 }, (_, i) => ({ name: `P${i}`, n: 2 }))
  const r = cardRows([...rows, { name: 'x', n: 4, lose: true }], 14)
  assert.equal(r.length, 14)
  assert.equal(r[12].name, 'ほか 8 種')
  assert.equal(r.reduce((a, x) => a + x.n, 0), 44)
})
