// 履歴の集計と CSV（ローカルの引いた記録・アカウントの GET …/gacha-history のどちらからも使う）。
// 今のフロント（AdminGachaHistoryView の「集計」タブ）と同じ: 景品別の総数・当選者数、リスナー別に誰が何を何個。ハズレは除く。

export interface Row {
  at: string
  listener: string
  gacha: string
  prize: string
  tag: string | null
  is_lose: boolean
  is_pity: boolean
}

export interface PrizeSum { prize: string; tag: string | null; total: number; winners: number }
export interface ListenerSum { listener: string; total: number; items: { prize: string; tag: string | null; n: number }[] }

export function summarize(rows: Row[], tagRank: (tag: string | null) => number = () => 0) {
  const wins = rows.filter((r) => !r.is_lose)
  const byPrize = new Map<string, { prize: string; tag: string | null; total: number; who: Set<string> }>()
  const byListener = new Map<string, Map<string, { prize: string; tag: string | null; n: number }>>()
  for (const r of wins) {
    const k = `${r.tag ?? ''}\u0000${r.prize}`
    const p = byPrize.get(k) ?? { prize: r.prize, tag: r.tag, total: 0, who: new Set() }
    p.total++; p.who.add(r.listener); byPrize.set(k, p)
    const m = byListener.get(r.listener) ?? new Map()
    const it = m.get(k) ?? { prize: r.prize, tag: r.tag, n: 0 }
    it.n++; m.set(k, it); byListener.set(r.listener, m)
  }
  const order = (a: { tag: string | null; prize: string }, b: { tag: string | null; prize: string }) => tagRank(b.tag) - tagRank(a.tag) || a.prize.localeCompare(b.prize, 'ja')
  const prizes: PrizeSum[] = [...byPrize.values()].map((p) => ({ prize: p.prize, tag: p.tag, total: p.total, winners: p.who.size })).sort(order)
  const listeners: ListenerSum[] = [...byListener].map(([listener, m]) => {
    const items = [...m.values()].sort(order)
    return { listener, total: items.reduce((a, x) => a + x.n, 0), items }
  }).sort((a, b) => b.total - a.total || a.listener.localeCompare(b.listener, 'ja'))
  return { rolls: rows.length, wins: wins.length, loses: rows.length - wins.length, prizes, listeners }
}

const cell = (v: string | number) => {
  const s = String(v)
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

/** リスナー別×景品の CSV（発送・配り漏れの確認用）。Excel で文字化けしないよう BOM を付ける。 */
export function toCsv(rows: Row[], tagRank?: (tag: string | null) => number): string {
  const s = summarize(rows, tagRank)
  const lines = [['メンバー', 'レアリティ', '景品', '個数'].map(cell).join(',')]
  for (const l of s.listeners) for (const it of l.items) lines.push([l.listener, it.tag ?? '', it.prize, it.n].map(cell).join(','))
  return '\uFEFF' + lines.join('\r\n') + '\r\n'
}

/** 1 行ずつの履歴の CSV。 */
export function historyCsv(rows: Row[]): string {
  const lines = [['日時', 'メンバー', 'ガチャ', 'レアリティ', '景品', 'ハズレ', '天井'].map(cell).join(',')]
  for (const r of rows) lines.push([r.at, r.listener, r.gacha, r.tag ?? '', r.prize, r.is_lose ? '1' : '', r.is_pity ? '1' : ''].map(cell).join(','))
  return '\uFEFF' + lines.join('\r\n') + '\r\n'
}

export function downloadText(name: string, body: string, type = 'text/csv') {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([body], { type: `${type};charset=utf-8` }))
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
