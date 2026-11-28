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

// 2026-11-28 利用者「無料プランのストレージを 1GB、300 で 3GB、500 で 5GB」: 合計の容量で表示し、backend の設定と同じにする
test('プランの容量は合計で 1GB・3GB・5GB、config.py と同じ', async () => {
  const { readFileSync } = await import('node:fs')
  const { PLAN_QUOTA_BYTES } = await import('../src/domain/plan.ts')
  const cfg = readFileSync(new URL('../../backend/app/config.py', import.meta.url), 'utf8')
  const bytes = (name: string) => {
    const m = cfg.match(new RegExp(`${name}: int = ([\\d\\s*]+)`))
    assert.ok(m, `${name} が config.py に無い`)
    return m[1].split('*').reduce((a, b) => a * Number(b.trim()), 1)
  }
  assert.equal(PLAN_QUOTA_BYTES[0], bytes('DEFAULT_STORAGE_QUOTA_BYTES'))
  assert.equal(PLAN_QUOTA_BYTES[300], bytes('PLAN_QUOTA_BYTES_300'))
  assert.equal(PLAN_QUOTA_BYTES[500], bytes('PLAN_QUOTA_BYTES_500'))
  const quota = PLANS.map((p) => p.items.find((t) => t.startsWith('容量')))
  assert.deepEqual(quota, ['容量 1GB', '容量 3GB', '容量 5GB'])
  assert.ok(!PLANS.some((p) => p.items.some((t) => /追加$/.test(t) && t.startsWith('容量'))))
})
