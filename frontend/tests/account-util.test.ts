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
  assert.deepEqual(nextPitiesServer(s, 12), [{ label: '回数天井', left: 18, unit: '連' }, { label: '残り全部確定', left: 38, unit: '連' }])
  assert.deepEqual(nextPitiesServer({ ...s, pity_enabled: false }, 40), [])
})

test('nextPitiesServer: pt 天井は累計 pt から（連数の天井の後ろ）', () => {
  const s = { pity_enabled: false, pity_count: null, pity_rules: [{ type: 'total_pt' as const, n: 3000, quantity: 1, reward: { kind: 'choice' as const } }, { type: 'every_n' as const, n: 10, quantity: 1, reward: { kind: 'choice' as const } }] }
  assert.deepEqual(nextPitiesServer(s, 3, 1100), [{ label: '10連ごと', left: 7, unit: '連' }, { label: 'pt 天井', left: 1900, unit: 'pt' }])
})
