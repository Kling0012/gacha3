// ログインなしで出した受け取りリンク（#389）: 期限の言い方と、この端末にログイン前に出したリンクがある印
type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>
const KEY = 'gacha3-guest-until'
const DAY = 86_400_000

/** 期限までの日数。最初に出した直後は設定の日数（30 日）、1 日を切っても 1 日と言う */
export const daysLeft = (expiresAt: string, now = Date.now()) => Math.max(1, Math.ceil((Date.parse(expiresAt) - now) / DAY))
export const guestNote = (expiresAt: string, now = Date.now()) =>
  `この受け取りリンクは ${daysLeft(expiresAt, now)} 日で期限が切れます。ログインすると期限なしで残せます`
export const untilLine = (expiresAt: string) => {
  const d = new Date(expiresAt)
  return `${d.getMonth() + 1} 月 ${d.getDate()} 日まで受け取れます`
}

/** 出したリンクの中でいちばん遅い期限を覚える（アカウントに移す案内を出すかどうかに使う） */
export function rememberGuest(expiresAt: string, store: Store = localStorage) {
  const cur = store.getItem(KEY)
  if (!cur || Date.parse(cur) < Date.parse(expiresAt)) store.setItem(KEY, expiresAt)
}
export function guestPending(now = Date.now(), store: Store = localStorage): boolean {
  const v = store.getItem(KEY)
  return !!v && Date.parse(v) > now
}
export function forgetGuest(store: Store = localStorage) { store.removeItem(KEY) }
