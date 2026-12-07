// デモ（mock.ts）の配信予定（#391）: 本物の API と同じ形・同じ断り方。時刻は予定の timezone
import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { ScheduleIn } from '../src/api/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')
await api.login({ email: 'demo@example.com', password: 'password1234' })

const weekly: ScheduleIn = { title: '夜の雑談', kind: 'weekly', date: null, weekdays: [0, 2], starts_on: '2026-12-07', ends_on: '2026-12-16', start_time: '23:00', end_time: '01:00', is_public: false }
const mine = async (id: number, start = '2026-12-07T00:00:00+09:00', end = '2026-12-28T00:00:00+09:00') => (await api.occurrences(start, end)).filter((o) => o.schedule_id === id)
const status = (code: number) => (e: { status?: number }) => e.status === code
let id = 0

test('見本の予定は id 順で、API の取り決めの形', async () => {
  const items = await api.listSchedules()
  assert.ok(items.length >= 2 && items.length <= 3)
  assert.deepEqual(items.map((s) => s.id), items.map((s) => s.id).sort((a, b) => a - b))
  assert.deepEqual(Object.keys(items[0]).sort(), ['created_at', 'date', 'end_time', 'ends_on', 'id', 'is_public', 'kind', 'skip_dates', 'start_time', 'starts_on', 'timezone', 'title', 'updated_at', 'weekdays'])
})

test('毎週は選んだ曜日で開始日から終了日まで。翌日に終わる回の終わりは翌日。非公開も本人には入る', async () => {
  const s = await api.createSchedule(weekly)
  id = s.id
  assert.equal(s.timezone, 'Asia/Tokyo')
  const occ = await mine(id)
  assert.deepEqual(occ.map((o) => o.date), ['2026-12-07', '2026-12-09', '2026-12-14', '2026-12-16'])
  assert.deepEqual([occ[0].starts_at, occ[0].ends_at, occ[0].is_public, occ[0].skipped], ['2026-12-07T23:00:00+09:00', '2026-12-08T01:00:00+09:00', false, false])
})

test('期間と重なる回が入る（前の日に始まった回も、終わりと同じ時刻に始まる回は入らない）', async () => {
  const occ = await mine(id, '2026-12-08T00:30:00+09:00', '2026-12-09T23:00:00+09:00')
  assert.deepEqual(occ.map((o) => o.date), ['2026-12-07'])
})

test('休む日の回は skipped で残り、2 回足しても 1 つ。更新で skip_dates を省いても消えず、外すと戻る', async () => {
  await api.skipDate(id, '2026-12-09')
  assert.deepEqual((await api.skipDate(id, '2026-12-09')).skip_dates, ['2026-12-09'])
  assert.deepEqual((await mine(id)).map((o) => o.skipped), [false, true, false, false])
  assert.deepEqual((await api.updateSchedule(id, { ...weekly, title: '朝の雑談' })).skip_dates, ['2026-12-09'])
  assert.deepEqual((await api.unskipDate(id, '2026-12-09')).skip_dates, [])
})

test('不正な入力・不正な期間は 422', async () => {
  await assert.rejects(api.createSchedule({ ...weekly, title: ' ' }), status(422))
  await assert.rejects(api.createSchedule({ ...weekly, timezone: 'Mars/Base' }), status(422))
  await assert.rejects(api.occurrences('2026-12-07T00:00:00', '2026-12-08T00:00:00'), status(422))
  await assert.rejects(api.occurrences('2026-12-08T00:00:00+09:00', '2026-12-08T00:00:00+09:00'), status(422))
  await assert.rejects(api.occurrences('2026-01-01T00:00:00+09:00', '2026-03-05T00:00:00+09:00'), status(422))
})

test('他人の予定は 404。削除すると回も無くなる', async () => {
  await api.logout()
  await api.register({ email: 'other@example.com', password: 'example-password' })
  assert.deepEqual(await api.listSchedules(), [])
  assert.deepEqual(await mine(id), [])
  await assert.rejects(api.updateSchedule(id, weekly), status(404))
  await assert.rejects(api.skipDate(id, '2026-12-09'), status(404))
  await assert.rejects(api.unskipDate(id, '2026-12-09'), status(404))
  await assert.rejects(api.deleteSchedule(id), status(404))
  await api.logout()
  await api.login({ email: 'demo@example.com', password: 'password1234' })
  await api.deleteSchedule(id)
  assert.deepEqual(await mine(id), [])
})
