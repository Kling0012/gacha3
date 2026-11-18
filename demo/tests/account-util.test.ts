import { test } from 'node:test'
import assert from 'node:assert/strict'
import { nextPitiesServer, rescale } from '../src/components/account/util.ts'

test('rescale: このレアリティを指定の % にして、他は比のまま', () => {
  const w = rescale([{ weight: 3, mine: true }, { weight: 6, mine: false }, { weight: 91, mine: false }], 5)
  const total = w.reduce((a, x) => a + x, 0)
  assert.equal(Math.round((w[0] / total) * 1000) / 10, 5)
  assert.ok(Math.abs(w[1] / w[2] - 6 / 91) < 0.01)
  assert.ok(w.every((x) => Number.isInteger(x) && x >= 1))
})

test('nextPitiesServer: 残り全部確定と回数天井を近い順に', () => {
  const s = { pity_enabled: true, pity_count: 50, pity_rules: [{ type: 'total_count' as const, n: 30, quantity: 1, reward: { kind: 'choice' as const } }] }
  assert.deepEqual(nextPitiesServer(s, 12), [{ label: '回数天井', left: 18 }, { label: '残り全部確定', left: 38 }])
  assert.deepEqual(nextPitiesServer({ ...s, pity_enabled: false }, 40), [])
})
