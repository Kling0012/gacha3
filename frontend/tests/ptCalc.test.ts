import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ptToRolls } from '../src/domain/ptCalc.ts'
import { costForRolls } from '../src/domain/pt.ts'

test('まとめ買いなし: 割り算と余り', () => {
  assert.deepEqual(ptToRolls(2550, 300), { kind: 'ok', rolls: 8, spent: 2400, leftover: 150, capped: null })
})
test('まとめ買いあり: 一番安い組み合わせで最大の連数、costForRolls と一致', () => {
  const b = [{ rolls: 11, pt: 3000 }]
  const r = ptToRolls(3000, 300, b)
  assert.deepEqual(r, { kind: 'ok', rolls: 11, spent: 3000, leftover: 0, capped: null })
  for (const pt of [0, 299, 300, 2999, 3000, 3299, 6600, 9999]) {
    const x = ptToRolls(pt, 300, b)
    if (x.kind === 'ok') assert.equal(x.spent, costForRolls(x.rolls, 300, b))
  }
})
test('1000 連と引切型の残りで頭打ち', () => {
  assert.deepEqual(ptToRolls(10_000_000, 1), { kind: 'ok', rolls: 1000, spent: 1000, leftover: 9_999_000, capped: 'max' })
  const r = ptToRolls(5000, 100, [], 7)
  assert.equal(r.kind, 'ok'); assert.equal(r.kind === 'ok' && r.rolls, 7); assert.equal(r.kind === 'ok' && r.capped, 'remaining')
  assert.equal(ptToRolls(700, 100, [], 7).kind === 'ok' && (ptToRolls(700, 100, [], 7) as { capped: unknown }).capped, null)
  assert.deepEqual(ptToRolls(500, 100, [], 0), { kind: 'none' })
})
test('足りない・値段なし', () => {
  assert.deepEqual(ptToRolls(120, 300), { kind: 'short', need: 180 })
  assert.deepEqual(ptToRolls(5000, null), { kind: 'none' })
  assert.deepEqual(ptToRolls(5000, 0), { kind: 'none' })
})
