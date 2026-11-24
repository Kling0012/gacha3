import { test } from 'node:test'
import assert from 'node:assert/strict'
import { INVITE_RESULT, PLANS, bytesLabel, looksLikeCode, normalizeCode } from '../src/domain/plan.ts'

test('招待コードは大小・ハイフン・空白を区別しない', () => {
  assert.equal(normalizeCode(' k7pm-q4xa '), 'K7PMQ4XA')
  assert.equal(looksLikeCode('k7pm q4xa'), true)
  assert.equal(looksLikeCode('K7PM-Q4X0'), false) // 0 は使わない
  assert.equal(looksLikeCode('K7PM'), false)
})

test('プランは 3 つ、結果の文言は 6 種', () => {
  assert.deepEqual(PLANS.map((p) => p.tier), [0, 300, 500])
  assert.equal(Object.keys(INVITE_RESULT).length, 6)
  assert.ok(!Object.values(INVITE_RESULT).some((s) => /今月の上限/.test(s)))
})

test('容量の表示', () => {
  assert.equal(bytesLabel(null), '無制限')
  assert.equal(bytesLabel(100 * 1024 ** 2), '100MB')
  assert.equal(bytesLabel(100 * 1024 ** 2 + 1024 ** 3), '1.1GB')
})
