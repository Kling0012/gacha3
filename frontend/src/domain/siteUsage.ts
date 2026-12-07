// サイト管理の利用状況（#379）: 期間の日付と、/plan の表示を 1 日 1 回だけ数える目印
type Store = Pick<Storage, 'getItem' | 'setItem'>
const KEY = 'gacha3-plan-view'
const pad = (n: number) => String(n).padStart(2, '0')
const day = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

export const USAGE_DAYS = [7, 30, 90] as const

/** 今日までの days 日（端末の日付）。 */
export function periodOf(days: number, now = new Date()): { from: string; to: string } {
  const from = new Date(now.getFullYear(), now.getMonth(), now.getDate() - (days - 1))
  return { from: day(from), to: day(now) }
}

/** 今日まだ送っていなければ今日の日付を覚えて true（このブラウザから 1 日 1 回だけ送る）。 */
export function planViewToday(now = new Date(), store: Store = localStorage): boolean {
  if (store.getItem(KEY) === day(now)) return false
  store.setItem(KEY, day(now))
  return true
}
