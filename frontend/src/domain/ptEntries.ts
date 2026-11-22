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

/** pt の入力: 1 以上の整数だけ（全角の数字・カンマも読む）。追加か消費かはボタンで決める（A-3） */
export function ptInput(v: string): number | null {
  const s = v.normalize('NFKC').replace(/,/g, '').trim()
  if (!/^\d+$/.test(s)) return null
  const n = Number(s)
  return n >= 1 && n <= 10_000_000 ? n : null
}

const n = (v: number) => v.toLocaleString('ja-JP')

/** 残高が足りなかった分の 1 行 */
export const shortText = (short: number) => `残高が ${n(short)}pt 足りないため、その分は消費していません`

// 回す画面の「残高から使う」: 既定はオン。外したメンバーだけ端末に覚える（キーは listener の id）
type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>
const offKey = (lid: number) => `gacha3-pt-use-off-${lid}`
export const balanceOn = (lid: number, store: Store = localStorage) => store.getItem(offKey(lid)) == null
export function setBalanceOn(lid: number, on: boolean, store: Store = localStorage) {
  if (on) store.removeItem(offKey(lid)); else store.setItem(offKey(lid), '1')
}

type Hist = { id: number | string; draw_ref?: string; target_name: string | null; gacha_set_name: string | null; draw_pt?: number; draw_rolls?: number; balance_used?: number }
/** 履歴の見出し: 値段のある新しい形の引きが始まる行の id → 1 行（メンバー・ガチャ・何連・pt・内訳）。それ以外の行は今のまま */
export function drawHeads(items: Hist[]): Map<number | string, string> {
  const out = new Map<number | string, string>()
  items.forEach((h, i) => {
    if (!h.draw_pt || (i > 0 && items[i - 1].draw_ref === h.draw_ref)) return
    const used = h.balance_used ? ` · 残高から ${n(h.balance_used)}` : ''
    out.set(h.id, `${h.target_name ?? ''} · ${h.gacha_set_name ?? ''} · ${n(h.draw_rolls ?? 0)}連 · ${n(h.draw_pt)} pt${used}`)
  })
  return out
}
