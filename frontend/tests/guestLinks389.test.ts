// ログインなしの受け取りリンク（#389）: 期限の言い方と、アカウントに移す案内を出す印
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { daysLeft, forgetGuest, guestNote, guestPending, rememberGuest, untilLine } from '../src/domain/guestLinks.ts'

function memory() {
  const m = new Map<string, string>()
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k) }
}
const NOW = Date.parse('2026-12-08T03:00:00Z')
const in30 = new Date(NOW + 30 * 86_400_000).toISOString()

test('出した直後は 30 日、残りが 1 日を切っても 1 日と言う', () => {
  assert.equal(guestNote(in30, NOW), 'この受け取りリンクは 30 日で期限が切れます。ログインすると期限なしで残せます')
  assert.equal(daysLeft(new Date(NOW + 3_600_000).toISOString(), NOW), 1)
})

test('受け取りページの期限は月と日で言う', () => {
  assert.equal(untilLine(new Date(2026, 11, 31, 12).toISOString()), '12 月 31 日まで受け取れます') // 見る人の時刻の日付
})

test('案内の印: いちばん遅い期限を覚え、期限が過ぎたら出さない', () => {
  const s = memory()
  assert.equal(guestPending(NOW, s), false)
  rememberGuest(in30, s)
  rememberGuest(new Date(NOW + 86_400_000).toISOString(), s)
  assert.equal(guestPending(NOW + 29 * 86_400_000, s), true)
  assert.equal(guestPending(NOW + 31 * 86_400_000, s), false)
  forgetGuest(s)
  assert.equal(guestPending(NOW, s), false)
})
