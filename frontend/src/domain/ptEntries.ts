// メンバーごとの pt の記録（2026-11-22）。datetime-local の値と ISO の行き来、pt の入力の読み方。
const pad = (n: number) => String(n).padStart(2, '0')

/** ISO（無ければ今）を datetime-local の値に。端末の時刻で表す */
export function localInput(iso?: string, now = new Date()): string {
  const d = iso ? new Date(iso) : now
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** datetime-local の値を ISO に。読めなければ null */
export function fromLocalInput(v: string): string | null {
  const d = new Date(v)
  return v && !Number.isNaN(d.getTime()) ? d.toISOString() : null
}

/** pt の入力: 0 以外の整数だけ。負は取り消し・調整 */
export function ptInput(v: string): number | null {
  const s = v.trim()
  if (!/^-?\d+$/.test(s)) return null
  const n = Number(s)
  return n !== 0 && Math.abs(n) <= 10_000_000 ? n : null
}
