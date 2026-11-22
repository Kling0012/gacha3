import { test } from 'node:test'
import assert from 'node:assert/strict'
import { convertPtToRolls, bundleProblem, PtError } from '../src/domain/pt.ts'

// docs/spec-p0.md 3 章「試験の値」（サーバーの試験と同じ値）
const cases: [number, [number, number][], number, number, number, number][] = [
  [300, [[3000, 11]], 300, 1, 300, 0],
  [300, [[3000, 11]], 3000, 11, 3000, 0],
  [300, [[3000, 11]], 3299, 11, 3000, 299],
  [300, [[3000, 11]], 3300, 12, 3300, 0],
  [300, [[3000, 11]], 6500, 23, 6300, 200],
  [300, [[3000, 11], [5000, 20]], 5000, 20, 5000, 0],
  [300, [[3000, 11], [5000, 20]], 8000, 31, 8000, 0],
  [10, [], 95, 9, 90, 5],
]

for (const [ppr, b, pt, rolls, spent, leftover] of cases) {
  test(`${ppr}pt ${JSON.stringify(b)} ${pt}pt → ${rolls}連`, () => {
    const bundles = b.map(([p, r]) => ({ pt: p, rolls: r }))
    assert.deepEqual(convertPtToRolls(pt, ppr, bundles), { rolls, spent, leftover })
  })
}

test('1 回分に足りない', () => {
  assert.throws(() => convertPtToRolls(299, 300, [{ pt: 3000, rolls: 11 }]), PtError)
})

test('連数に上限は無い（1000 を超えても出す）', () => {
  assert.deepEqual(convertPtToRolls(100_010, 10, []), { rolls: 10_001, spent: 100_010, leftover: 0 })
  assert.equal(convertPtToRolls(10_000_000, 1, []).rolls, 10_000_000)
})

test('損になるまとめ買いは弾く', () => {
  assert.ok(bundleProblem({ pt: 3300, rolls: 11 }, 300))
  assert.equal(bundleProblem({ pt: 3000, rolls: 11 }, 300), null)
  assert.ok(bundleProblem({ pt: 100, rolls: 1 }, 300))
  assert.ok(bundleProblem({ pt: 100, rolls: 2 }, null))
})
