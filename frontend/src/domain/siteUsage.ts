// サイト管理の利用状況（#379）: 期間の日付と、/plan の表示を 1 日 1 回だけ数える目印
type Store = Pick<Storage, 'getItem' | 'setItem'>
const KEY = 'gacha3-plan-view'
// 日付は日本時間（backend の日の区切りと同じ）。sv-SE は YYYY-MM-DD で出る
const day = (d: Date) => d.toLocaleDateString('sv-SE', { timeZone: 'Asia/Tokyo' })

export const USAGE_DAYS = [7, 30, 90] as const

/** 日本時間の今日までの days 日。 */
export function periodOf(days: number, now = new Date()): { from: string; to: string } {
  const to = day(now)
  const from = new Date(Date.parse(`${to}T00:00:00Z`) - (days - 1) * 86_400_000).toISOString().slice(0, 10)
  return { from, to }
}

/** 今日まだ送っていなければ今日の日付を覚えて true（このブラウザから 1 日 1 回だけ送る）。 */
export function planViewToday(now = new Date(), store: Store = localStorage): boolean {
  if (store.getItem(KEY) === day(now)) return false
  store.setItem(KEY, day(now))
  return true
}
