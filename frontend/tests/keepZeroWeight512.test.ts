// レアリティの % や「おすすめの例」を入れても、重み 0（天井で名指しした時だけ出る）の景品は 0 のまま（#512）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { rescale } from '../src/components/account/util.ts'
import { weightsFor } from '../src/domain/rateExamples.ts'

test('rescale は重み 0 の景品を 0 のまま残す', () => {
  const out = rescale([{ weight: 100, mine: true }, { weight: 900, mine: false }, { weight: 0, mine: false }], 5)
  assert.deepEqual(out, [500, 9500, 0])
})

test('rescale は選んだレアリティの中の重み 0 も 0 のまま残す', () => {
  const out = rescale([{ weight: 100, mine: true }, { weight: 0, mine: true }, { weight: 900, mine: false }], 5)
  assert.deepEqual(out, [500, 0, 9500])
})

test('rescale はレアリティの全部が重み 0 なら今まで通り均等に分ける', () => {
  const out = rescale([{ weight: 0, mine: true }, { weight: 0, mine: true }, { weight: 900, mine: false }], 10)
  assert.deepEqual(out, [500, 500, 9000])
})

test('weightsFor（アカウントの整数の重み）も重み 0 を 0 のまま残す', () => {
  const out = weightsFor([{ weight: 100, row: 'a' }, { weight: 0, row: 'a' }, { weight: 900, row: 'b' }], new Map([['a', 5], ['b', 95]]), 100)
  assert.deepEqual(out, [500, 0, 9500])
})

test('weightsFor（端末の %）は今まで通り', () => {
  const out = weightsFor([{ weight: 1, row: 'a' }, { weight: 3, row: 'a' }], new Map([['a', 40]]), 1)
  assert.deepEqual(out, [10, 30])
})
