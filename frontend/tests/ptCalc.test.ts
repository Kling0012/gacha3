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
test('上限なし（1000 を超える）・引切型の残りでだけ頭打ち', () => {
  assert.deepEqual(ptToRolls(10_000_000, 1), { kind: 'ok', rolls: 10_000_000, spent: 10_000_000, leftover: 0, capped: null })
  assert.deepEqual(ptToRolls(3_000_000, 300), { kind: 'ok', rolls: 10_000, spent: 3_000_000, leftover: 0, capped: null })
  const r = ptToRolls(5000, 100, [], 7)
  assert.equal(r.kind, 'ok'); assert.equal(r.kind === 'ok' && r.rolls, 7); assert.equal(r.kind === 'ok' && r.capped, 'remaining')
  assert.equal(ptToRolls(700, 100, [], 7).kind === 'ok' && (ptToRolls(700, 100, [], 7) as { capped: unknown }).capped, null)
  assert.deepEqual(ptToRolls(500, 100, [], 0), { kind: 'none' })
})
test('大きな連数でも素直な表と同じ（まとめ買い 2 つ）', () => {
  const b = [{ rolls: 11, pt: 3000 }, { rolls: 7, pt: 1950 }]
  const cost = [0]
  for (let r = 1; r <= 3000; r++) { let c = cost[r - 1] + 300; for (const x of b) if (x.rolls <= r) c = Math.min(c, cost[r - x.rolls] + x.pt); cost[r] = c }
  for (let r = 1; r <= 3000; r += 7) assert.equal(costForRolls(r, 300, b), cost[r], `cost ${r}`)
  for (const pt of [300, 1950, 3000, 123_456, 899_999]) {
    const x = ptToRolls(pt, 300, b)
    let best = 0; for (let r = 1; r <= 3000; r++) if (cost[r] <= pt) best = r
    if (pt < 900_000 && best < 3000) { assert.equal(x.kind === 'ok' && x.rolls, best, `max ${pt}`); assert.equal(x.kind === 'ok' && x.spent, cost[best]) }
  }
})
test('足りない・値段なし', () => {
  assert.deepEqual(ptToRolls(120, 300), { kind: 'short', need: 180 })
  assert.deepEqual(ptToRolls(5000, null), { kind: 'none' })
  assert.deepEqual(ptToRolls(5000, 0), { kind: 'none' })
})
