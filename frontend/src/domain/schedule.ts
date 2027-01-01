// 配信予定（#391）の画面の計算。DOM に依存しない（tests から読む）。
// 週の区切り（今週・来週）はブラウザの時刻、回の日付と時刻はサーバーが予定の timezone で出した物をそのまま見せる。
import type { Occurrence, Schedule, ScheduleIn, ScheduleKind } from '../api/types.ts'

/** 添字は月=0〜日=6（API の weekdays と同じ） */
export const WEEKDAYS: readonly string[] = ['月', '火', '水', '木', '金', '土', '日']

const p2 = (n: number) => String(n).padStart(2, '0')
/** 'YYYY-MM-DD'（ブラウザの時刻） */
export const dateKey = (d: Date) => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`
export const addDays = (date: string, n: number) => new Date(Date.parse(`${date}T00:00:00Z`) + n * 86_400_000).toISOString().slice(0, 10)
export const weekdayOf = (date: string) => (new Date(`${date}T00:00:00Z`).getUTCDay() + 6) % 7
/** now を含む週の月曜。offset は週の数（来週は 1） */
export function mondayOf(now: Date, offset = 0): string {
  const today = dateKey(now)
  return addDays(today, offset * 7 - weekdayOf(today))
}
export const weekDates = (monday: string) => WEEKDAYS.map((_, i) => addDays(monday, i))

/** その日の 0:00（ブラウザの時刻）を時差つきの ISO に */
function midnight(date: string): string {
  const [y, m, d] = date.split('-').map(Number)
  const off = -new Date(y, m - 1, d).getTimezoneOffset()
  return `${date}T00:00:00${off < 0 ? '-' : '+'}${p2(Math.floor(Math.abs(off) / 60))}:${p2(Math.abs(off) % 60)}`
}
// 予定の timezone とブラウザの時刻がずれていても週の端の回が落ちないよう、前後 2 日の余裕を持って読む（分けるのは回の日付）
export const queryRange = (monday: string) => ({ start: midnight(addDays(monday, -2)), end: midnight(addDays(monday, 9)) })

/** 週の日ごと（月〜日の 7 つ）。順番はサーバーの開始の順のまま */
export const byDay = (monday: string, occ: Occurrence[]) => weekDates(monday).map((d) => occ.filter((o) => o.date === d))

/** '21:00〜23:00'。翌日に終わる回は '23:00〜翌01:00' */
export const timeRange = (o: Pick<Occurrence, 'starts_at' | 'ends_at'>) =>
  `${o.starts_at.slice(11, 16)}〜${o.ends_at.slice(0, 10) > o.starts_at.slice(0, 10) ? '翌' : ''}${o.ends_at.slice(11, 16)}`

const md = (date: string) => ({ y: Number(date.slice(0, 4)), m: Number(date.slice(5, 7)), d: Number(date.slice(8, 10)) })
/** '12/8 火' */
export const dayLabel = (date: string) => `${md(date).m}/${md(date).d} ${WEEKDAYS[weekdayOf(date)]}`
/** '12月7日〜12月13日'。今年でない週は年も */
export function weekLabel(monday: string, now: Date): string {
  const a = md(monday), b = md(addDays(monday, 6))
  return `${a.y === now.getFullYear() ? '' : `${a.y}年`}${a.m}月${a.d}日〜${b.m}月${b.d}日`
}

// ---- 追加・編集の欄
export interface ScheduleForm { title: string; kind: ScheduleKind; date: string; weekdays: number[]; starts_on: string; ends_on: string; start_time: string; end_time: string; is_public: boolean }

export const emptyForm = (date: string): ScheduleForm =>
  ({ title: '', kind: 'once', date, weekdays: [weekdayOf(date)], starts_on: date, ends_on: '', start_time: '21:00', end_time: '22:00', is_public: true })

// 1 回だけと毎週を切り替えても入れ直さないで済むように、使っていない方の欄にも今の日付を入れておく
export function formOf(s: Schedule): ScheduleForm {
  const date = (s.kind === 'once' ? s.date : s.starts_on)!
  return { title: s.title, kind: s.kind, date, weekdays: s.kind === 'weekly' ? [...s.weekdays] : [weekdayOf(date)], starts_on: date, ends_on: s.ends_on ?? '',
    start_time: s.start_time, end_time: s.end_time, is_public: s.is_public }
}

/** 送る形。使わない方の欄は空にする */
export function scheduleInput(f: ScheduleForm): ScheduleIn {
  const weekly = f.kind === 'weekly'
  return {
    title: f.title.trim(), kind: f.kind, date: weekly ? null : f.date || null, weekdays: weekly ? [...f.weekdays].sort((a, b) => a - b) : [],
    starts_on: weekly ? f.starts_on || null : null, ends_on: weekly ? f.ends_on || null : null, start_time: f.start_time, end_time: f.end_time, is_public: f.is_public,
  }
}

export type ScheduleField = 'title' | 'date' | 'weekdays' | 'starts_on' | 'ends_on' | 'start_time' | 'end_time'
export type ScheduleFieldErrors = Partial<Record<ScheduleField, string>>

/** 送る前に画面で止める物。欄ごとの断る理由を返す */
export function validateScheduleFields(b: ScheduleIn): ScheduleFieldErrors {
  const errs: ScheduleFieldErrors = {}
  const title = [...b.title.trim()].length
  if (!title) errs.title = '題名を入力してください'
  else if (title > 100) errs.title = '題名は 100 文字以内にしてください'
  if (b.kind === 'once' && !b.date) errs.date = '日付を選んでください'
  if (b.kind === 'weekly') {
    if (!b.weekdays.length) errs.weekdays = '曜日を選んでください'
    if (!b.starts_on) errs.starts_on = '開始日を選んでください'
    if (b.ends_on && b.starts_on && b.ends_on < b.starts_on) {
      errs.ends_on = '終了日は開始日以降にしてください'
    } else if (
      b.ends_on &&
      b.starts_on &&
      b.starts_on.length === 10 &&
      b.weekdays.length > 0 &&
      // 回が 1 つも無い予定は画面に出ず、直すことも消すこともできない。開始日からの 7 日を見る（5 桁以上の年は日付にできないのでサーバーが断る）
      !weekDates(b.starts_on).some((d) => d <= b.ends_on! && b.weekdays.includes(weekdayOf(d)))
    ) {
      errs.ends_on = '終了日までに選んだ曜日がありません'
    }
  }
  const time = /^([01]\d|2[0-3]):[0-5]\d$/
  if (!time.test(b.start_time)) errs.start_time = '開始時刻を入力してください'
  if (!time.test(b.end_time)) errs.end_time = '終了時刻を入力してください'
  return errs
}

/** 送る前に画面で止める物。断る理由か null */
export function validateSchedule(b: ScheduleIn): string | null {
  const errs = validateScheduleFields(b)
  if (errs.title) return errs.title
  if (errs.date) return errs.date
  if (errs.weekdays) return errs.weekdays
  if (errs.starts_on) return errs.starts_on
  if (errs.ends_on) return errs.ends_on
  if (errs.start_time || errs.end_time) return '開始時刻と終了時刻を入力してください'
  return null
}
