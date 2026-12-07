import { test } from 'node:test'
import assert from 'node:assert/strict'
import { periodOf, planViewToday } from '../src/domain/siteUsage.ts'

const mem = () => {
  const m = new Map<string, string>()
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) }
}

test('/plan の表示は同じブラウザから 1 日 1 回だけ送る', () => {
  const store = mem()
  assert.equal(planViewToday(new Date('2026-12-07T09:00:00+09:00'), store), true)
  assert.equal(planViewToday(new Date('2026-12-07T23:59:00+09:00'), store), false)
  assert.equal(planViewToday(new Date('2026-12-08T00:01:00+09:00'), store), true)
  assert.equal(planViewToday(new Date('2026-12-08T12:00:00+09:00'), store), false)
})

test('期間は日本時間の今日までの n 日', () => {
  assert.deepEqual(periodOf(30, new Date('2026-12-07T10:00:00+09:00')), { from: '2026-11-08', to: '2026-12-07' })
  assert.deepEqual(periodOf(7, new Date('2026-01-03T10:00:00+09:00')), { from: '2025-12-28', to: '2026-01-03' })
  // UTC ではまだ前の日でも、日本時間の日付で数える
  assert.deepEqual(periodOf(7, new Date('2026-12-06T23:00:00Z')), { from: '2026-12-01', to: '2026-12-07' })
})
