import { test } from 'node:test'
import assert from 'node:assert/strict'
import { periodOf, planViewToday } from '../src/domain/siteUsage.ts'

const mem = () => {
  const m = new Map<string, string>()
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) }
}

test('/plan の表示は同じブラウザから 1 日 1 回だけ送る', () => {
  const store = mem()
  assert.equal(planViewToday(new Date(2026, 11, 7, 9, 0), store), true)
  assert.equal(planViewToday(new Date(2026, 11, 7, 23, 59), store), false)
  assert.equal(planViewToday(new Date(2026, 11, 8, 0, 1), store), true)
  assert.equal(planViewToday(new Date(2026, 11, 8, 12, 0), store), false)
})

test('期間は今日までの n 日', () => {
  assert.deepEqual(periodOf(30, new Date(2026, 11, 7, 10)), { from: '2026-11-08', to: '2026-12-07' })
  assert.deepEqual(periodOf(7, new Date(2026, 0, 3, 10)), { from: '2025-12-28', to: '2026-01-03' })
})
