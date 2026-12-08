// 配信予定（#391）の画面の計算。時刻の決め方（週の始まりはブラウザの時刻、回は予定の timezone）を固定する
process.env.TZ = 'Asia/Tokyo'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import type { Occurrence, Schedule } from '../src/api/types.ts'
import { WEEKDAYS, addDays, byDay, dayLabel, emptyForm, formOf, mondayOf, queryRange, scheduleInput, timeRange, validateSchedule, weekDates, weekdayOf, weekLabel, type ScheduleForm } from '../src/domain/schedule.ts'

const occ = (date: string, starts: string, ends: string, over: Partial<Occurrence> = {}): Occurrence =>
  ({ schedule_id: 1, title: '雑談', kind: 'weekly', date, starts_at: `${date}T${starts}:00+09:00`, ends_at: `${ends}:00+09:00`, is_public: true, skipped: false, ...over })

test('週の始まりは月曜。日曜は前の月曜の週、来週は 7 日後、年をまたいでもよい', () => {
  assert.equal(mondayOf(new Date(2026, 11, 8, 12)), '2026-12-07')
  assert.equal(mondayOf(new Date(2026, 11, 13, 23, 59)), '2026-12-07')
  assert.equal(mondayOf(new Date(2026, 11, 7, 0, 0)), '2026-12-07')
  assert.equal(mondayOf(new Date(2026, 11, 8), 1), '2026-12-14')
  assert.equal(mondayOf(new Date(2027, 0, 1)), '2026-12-28')
  assert.equal(addDays('2026-12-31', 1), '2027-01-01')
})

test('曜日は月=0〜日=6、週は月曜から 7 日', () => {
  assert.deepEqual([...WEEKDAYS], ['月', '火', '水', '木', '金', '土', '日'])
  assert.equal(weekdayOf('2026-12-07'), 0)
  assert.equal(weekdayOf('2026-12-13'), 6)
  assert.deepEqual(weekDates('2026-12-28'), ['2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02', '2027-01-03'])
  assert.equal(dayLabel('2026-12-08'), '12/8 火')
  assert.equal(weekLabel('2026-12-07', new Date(2026, 11, 8)), '12月7日〜12月13日')
  assert.equal(weekLabel('2027-01-04', new Date(2026, 11, 8)), '2027年1月4日〜1月10日')
})

test('回を読む期間は時差つきで、週の前後に 2 日の余裕を持つ', () => {
  assert.deepEqual(queryRange('2026-12-07'), { start: '2026-12-05T00:00:00+09:00', end: '2026-12-16T00:00:00+09:00' })
})

test('回を週の日ごとに分ける。週の外の回は入れない', () => {
  const days = byDay('2026-12-07', [
    occ('2026-12-06', '23:00', '2026-12-07T01:00'), occ('2026-12-07', '20:00', '2026-12-07T21:00'),
    occ('2026-12-07', '22:00', '2026-12-07T23:00', { title: '歌' }), occ('2026-12-13', '21:00', '2026-12-13T22:00'), occ('2026-12-14', '21:00', '2026-12-14T22:00'),
  ])
  assert.equal(days.length, 7)
  assert.deepEqual(days.map((d) => d.length), [2, 0, 0, 0, 0, 0, 1])
  assert.deepEqual(days[0].map((o) => o.title), ['雑談', '歌'])
})

test('時刻の見せ方: 同じ日・翌日に終わる・24 時間', () => {
  assert.equal(timeRange(occ('2026-12-08', '21:00', '2026-12-08T23:00')), '21:00〜23:00')
  assert.equal(timeRange(occ('2026-12-08', '23:00', '2026-12-09T01:00')), '23:00〜翌01:00')
  assert.equal(timeRange(occ('2026-12-08', '21:00', '2026-12-09T21:00')), '21:00〜翌21:00')
})

const form = (o: Partial<ScheduleForm> = {}): ScheduleForm => ({ ...emptyForm('2026-12-08'), title: '雑談', ...o })

test('新しい予定は 1 回だけ・公開・その日。毎週にしてもその曜日と開始日が入っている', () => {
  const f = emptyForm('2026-12-08')
  assert.deepEqual([f.kind, f.date, f.starts_on, f.ends_on, f.weekdays, f.is_public, f.start_time, f.end_time], ['once', '2026-12-08', '2026-12-08', '', [1], true, '21:00', '22:00'])
})

test('送る形: 1 回だけは曜日・開始日を持たず、毎週は日付を持たず曜日が昇順。題名は前後の空白を除く', () => {
  assert.deepEqual(scheduleInput(form({ title: '  歌枠  ' })),
    { title: '歌枠', kind: 'once', date: '2026-12-08', weekdays: [], starts_on: null, ends_on: null, start_time: '21:00', end_time: '22:00', is_public: true })
  const w = scheduleInput(form({ kind: 'weekly', weekdays: [4, 0], ends_on: '' }))
  assert.deepEqual([w.date, w.weekdays, w.starts_on, w.ends_on], [null, [0, 4], '2026-12-08', null])
})

test('入力の検査: 通る形', () => {
  assert.equal(validateSchedule(scheduleInput(form())), null)
  assert.equal(validateSchedule(scheduleInput(form({ kind: 'weekly', ends_on: '2026-12-08' }))), null)
  // 選んだ曜日が開始から 7 日目の終了日だけでもよい
  assert.equal(validateSchedule(scheduleInput(form({ kind: 'weekly', weekdays: [0], ends_on: '2026-12-14' }))), null)
  // 日付にできない年は画面で例外にせず、サーバーに断らせる
  assert.equal(validateSchedule(scheduleInput(form({ kind: 'weekly', starts_on: '20266-12-08', ends_on: '20266-12-09' }))), null)
  // 終了が開始より前でも翌日に終わる回なのでよい
  assert.equal(validateSchedule(scheduleInput(form({ start_time: '23:00', end_time: '01:00' }))), null)
  assert.equal(validateSchedule(scheduleInput(form({ title: '𠮷'.repeat(100) }))), null)
})

test('入力の検査: 断る形はその欄の言葉で返す', () => {
  const ng = (o: Partial<ScheduleForm>) => validateSchedule(scheduleInput(form(o)))
  assert.equal(ng({ title: '   ' }), '題名を入力してください')
  assert.equal(ng({ title: 'あ'.repeat(101) }), '題名は 100 文字以内にしてください')
  assert.equal(ng({ date: '' }), '日付を選んでください')
  assert.equal(ng({ kind: 'weekly', weekdays: [] }), '曜日を選んでください')
  assert.equal(ng({ kind: 'weekly', starts_on: '' }), '開始日を選んでください')
  assert.equal(ng({ kind: 'weekly', starts_on: '2026-12-08', ends_on: '2026-12-07' }), '終了日は開始日以降にしてください')
  assert.equal(ng({ kind: 'weekly', weekdays: [0], ends_on: '2026-12-12' }), '終了日までに選んだ曜日がありません')
  assert.equal(ng({ start_time: '' }), '開始時刻と終了時刻を入力してください')
  assert.equal(ng({ end_time: '' }), '開始時刻と終了時刻を入力してください')
})

test('編集の欄は今の値から。1 回だけの予定は毎週にしてもその日と曜日が入る', () => {
  const s: Schedule = { id: 1, title: '雑談', kind: 'once', date: '2026-12-11', weekdays: [], starts_on: null, ends_on: null, start_time: '20:00', end_time: '21:30',
    timezone: 'Asia/Tokyo', skip_dates: [], is_public: false, created_at: '2026-12-01T00:00:00+00:00', updated_at: null }
  assert.deepEqual(formOf(s), { title: '雑談', kind: 'once', date: '2026-12-11', weekdays: [4], starts_on: '2026-12-11', ends_on: '', start_time: '20:00', end_time: '21:30', is_public: false })
  const w = formOf({ ...s, kind: 'weekly', date: null, weekdays: [0, 2], starts_on: '2026-12-01', ends_on: '2026-12-31' })
  assert.deepEqual([w.date, w.weekdays, w.starts_on, w.ends_on], ['2026-12-01', [0, 2], '2026-12-01', '2026-12-31'])
})

test('参加者に切り替えている時に /schedule を開いても予定の編集は出さず、参加者の画面へ移す', () => {
  const src = readFileSync(new URL('../src/router.ts', import.meta.url), 'utf8')
  const route = src.slice(src.indexOf("{ path: '/schedule'")).split(/\n(?=\s*(?:\/\/|\{ path: '))/)[0]
  assert.match(route, /beforeEnter:.*features\.value\.billing && modeOf\(user\.value\) === 'viewer' \? homeOf\('viewer'\) : true/s)
})
