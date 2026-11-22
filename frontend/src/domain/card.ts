// 当たり一覧のカード画像（P1）。結果を 1 枚の PNG にして、共有か保存。
// cardRows は DOM に依存しない（tests から読む）。drawCard・shareCard はブラウザだけ。

export interface CardInput {
  gacha: string
  listener: string
  rolls: number
  pt?: number | null
  at: string
  rows: { name: string; tag?: string | null; color?: string | null; n: number; pity?: boolean; lose?: boolean }[]
}
export interface CardRow { name: string; tag: string | null; color: string | null; n: number; pity: boolean; muted: boolean }

export const CARD_MAX_ROWS = 14

/** 並びは渡された順（上のレアリティから）。ハズレは 1 行にまとめて最後、入りきらない分は「ほか n 件」。 */
export function cardRows(rows: CardInput['rows'], max = CARD_MAX_ROWS): CardRow[] {
  const wins = rows.filter((r) => !r.lose).map((r) => ({ name: r.name, tag: r.tag ?? null, color: r.color ?? null, n: r.n, pity: !!r.pity, muted: false }))
  const lose = rows.filter((r) => r.lose).reduce((a, r) => a + r.n, 0)
  const slots = max - (lose ? 1 : 0)
  const out: CardRow[] = wins.length > slots ? wins.slice(0, slots - 1) : wins
  if (wins.length > slots) {
    const rest = wins.slice(slots - 1)
    out.push({ name: `ほか ${rest.length} 種`, tag: null, color: null, n: rest.reduce((a, r) => a + r.n, 0), pity: false, muted: true })
  }
  if (lose) out.push({ name: 'ハズレ', tag: null, color: null, n: lose, pity: false, muted: true })
  return out
}

export const FONT = '"Hiragino Sans","Hiragino Kaku Gothic ProN","Noto Sans JP","Yu Gothic UI",system-ui,sans-serif'
const W = 1080, PAD = 64, ROW = 84

export function fit(ctx: CanvasRenderingContext2D, s: string, w: number): string {
  if (ctx.measureText(s).width <= w) return s
  let t = s
  while (t.length > 1 && ctx.measureText(t + '…').width > w) t = t.slice(0, -1)
  return t + '…'
}
export function round(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath(); ctx.roundRect(x, y, w, h, r)
}

export async function drawCard(c: CardInput): Promise<Blob> {
  const rows = cardRows(c.rows)
  const H = PAD + 210 + rows.length * ROW + 120 + PAD
  const cv = document.createElement('canvas')
  cv.width = W; cv.height = H
  const ctx = cv.getContext('2d')!
  ctx.fillStyle = '#fff1f2'; ctx.fillRect(0, 0, W, H)
  round(ctx, PAD / 2, PAD / 2, W - PAD, H - PAD, 40); ctx.fillStyle = '#ffffff'; ctx.fill()
  const x0 = PAD + 24, x1 = W - PAD - 24
  ctx.textBaseline = 'alphabetic'
  ctx.fillStyle = '#881337'; ctx.font = `700 56px ${FONT}`
  ctx.fillText(fit(ctx, c.gacha, x1 - x0), x0, PAD + 96)
  const d = new Date(c.at)
  const sub = `${c.listener} さん · ${c.rolls}連${c.pt ? ` · ${c.pt.toLocaleString('ja-JP')}pt` : ''} · ${d.getMonth() + 1}/${d.getDate()}`
  ctx.fillStyle = '#475569'; ctx.font = `400 34px ${FONT}`
  ctx.fillText(fit(ctx, sub, x1 - x0), x0, PAD + 156)
  let y = PAD + 210
  ctx.strokeStyle = '#fecdd3'; ctx.lineWidth = 2
  for (const r of rows) {
    ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke()
    const mid = y + ROW / 2 + 12
    let x = x0
    if (r.tag) {
      ctx.fillStyle = r.color ?? '#64748b'; round(ctx, x, y + ROW / 2 - 10, 20, 20, 5); ctx.fill()
      ctx.font = `700 32px ${FONT}`; ctx.fillStyle = '#1f2937'; ctx.fillText(fit(ctx, r.tag, 110), x + 32, mid)
      x += 160
    }
    ctx.font = `${r.muted ? 400 : 600} 38px ${FONT}`
    const cnt = `×${r.n}`
    const right = r.pity ? 210 : 110
    ctx.fillStyle = r.muted ? '#64748b' : '#881337'
    ctx.fillText(fit(ctx, r.name, x1 - right - x), x, mid)
    ctx.font = `600 34px ${FONT}`; ctx.fillStyle = '#475569'; ctx.textAlign = 'right'
    ctx.fillText(cnt, x1, mid)
    if (r.pity) {
      ctx.font = `700 26px ${FONT}`; const w = ctx.measureText('天井').width + 24
      ctx.fillStyle = '#ffe4e6'; round(ctx, x1 - 110 - w, y + ROW / 2 - 20, w, 40, 20); ctx.fill()
      ctx.fillStyle = '#be123c'; ctx.textAlign = 'center'; ctx.fillText('天井', x1 - 110 - w / 2, y + ROW / 2 + 9)
    }
    ctx.textAlign = 'left'
    y += ROW
  }
  ctx.fillStyle = '#be123c'; ctx.font = `700 30px ${FONT}`; ctx.textAlign = 'right'
  ctx.fillText('ガチャボックス', x1, H - PAD - 24)
  return await new Promise<Blob>((ok, ng) => cv.toBlob((b) => (b ? ok(b) : ng(new Error('画像を作れませんでした'))), 'image/png'))
}

/** スマホは共有シート（X・LINE へそのまま）、出来なければ保存。 */
export async function shareCard(blob: Blob, name: string): Promise<'shared' | 'saved' | 'cancel'> {
  const file = new File([blob], name, { type: 'image/png' })
  const nav = navigator as Navigator & { canShare?: (d: ShareData) => boolean }
  if (nav.canShare?.({ files: [file] }) && matchMedia('(pointer: coarse)').matches) {
    try { await nav.share({ files: [file] }); return 'shared' } catch (e) { if ((e as Error).name === 'AbortError') return 'cancel' }
  }
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob); a.download = name
  document.body.append(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 4000)
  return 'saved'
}
