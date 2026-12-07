// 当たり一覧のカード画像（P1）。結果を 1 枚の PNG にして、共有か保存。
// cardRows は DOM に依存しない（tests から読む）。drawCard・shareCard はブラウザだけ。
// 字・ウォーターマークの帯などの部品は週間予定の画像（scheduleCard.ts、#392）でも使う。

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

export function fit(ctx: CanvasRenderingContext2D, s: string, w: number): string {
  if (ctx.measureText(s).width <= w) return s
  let t = s
  while (t.length > 1 && ctx.measureText(t + '…').width > w) t = t.slice(0, -1)
  return t + '…'
}
export function round(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath(); ctx.roundRect(x, y, w, h, r)
}

// ---- カードの設定（2026-11-24 段 8）。テンプレート × 縦横 × 品目が多い時の見せ方 × ウォーターマーク
export type CardTemplate = 'ribbon' | 'knight' | 'ticket'
export type CardRatio = 'wide' | 'tall' | 'square'
/** A 上位だけ＋ほか N 種（既定）・B 詰めて 2 列・C 複数枚・D レア度ごとの合計 */
export type CardDense = 'A' | 'B' | 'C' | 'D'
export interface CardOpts {
  template: CardTemplate; ratio: CardRatio; dense: CardDense
  watermark: { show: boolean; text: string | null }
  accent?: string | null
  image?: CanvasImageSource | null
}
export const DEFAULT_CARD: CardOpts = { template: 'ribbon', ratio: 'wide', dense: 'A', watermark: { show: true, text: null } }
export const CARD_SIZES: Record<CardRatio, [number, number]> = { wide: [1200, 630], tall: [1080, 1350], square: [1080, 1080] }
export const TEMPLATE_LABEL: Record<CardTemplate, string> = { ribbon: 'リボン', knight: 'ナイト', ticket: 'チケット' }
export const RATIO_LABEL: Record<CardRatio, string> = { wide: '横', tall: '縦', square: '正方形' }
export const DENSE_LABEL: Record<CardDense, string> = { A: '上位だけ', B: '詰めて表示', C: '複数枚', D: 'レア度ごと' }

/** 1 枚に並べる行の数（ハズレ・ほか N 種の行を含む） */
export function capacity(ratio: CardRatio, dense: CardDense): number {
  const base = { wide: 6, square: 8, tall: 11 }[ratio]
  return dense === 'B' ? base * 2 : base
}

/** 品目の並べ方。返すのは 1 枚ごとの行（C だけ複数枚） */
export function cardPages(rows: CardInput['rows'], ratio: CardRatio, dense: CardDense): CardRow[][] {
  const cap = capacity(ratio, dense)
  if (dense === 'D') {
    const by = new Map<string, CardRow>()
    for (const r of rows.filter((x) => !x.lose)) {
      const k = r.tag ?? 'その他'
      const cur = by.get(k) ?? { name: '', tag: r.tag ?? null, color: r.color ?? null, n: 0, pity: false, muted: false, kinds: 0 } as CardRow & { kinds: number }
      ;(cur as CardRow & { kinds: number }).kinds++
      cur.n += r.n; cur.pity = cur.pity || !!r.pity
      by.set(k, cur)
    }
    const agg = [...by.values()].map((r) => ({ name: `${r.tag ? '' : '景品 '}${(r as CardRow & { kinds: number }).kinds} 種`, tag: r.tag, color: r.color, n: r.n, pity: r.pity, muted: false }))
    const lose = rows.filter((r) => r.lose).reduce((a, r) => a + r.n, 0)
    return [cardRows([...agg, ...(lose ? [{ name: 'ハズレ', n: lose, lose: true }] : [])], cap)]
  }
  if (dense === 'C') {
    const all = cardRows(rows, Number.MAX_SAFE_INTEGER)
    const pages: CardRow[][] = []
    for (let i = 0; i < all.length; i += cap) pages.push(all.slice(i, i + cap))
    return pages.length ? pages : [[]]
  }
  return [cardRows(rows, cap)]
}

const hexOk = (h?: string | null) => !!h && /^#[0-9a-f]{6}$/i.test(h)
export function shade(hex: string, k: number): string {
  const v = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))
  return '#' + v.map((x) => Math.max(0, Math.min(255, Math.round(k < 0 ? x * (1 + k) : x + (255 - x) * k))).toString(16).padStart(2, '0')).join('')
}

export function coverImage(ctx: CanvasRenderingContext2D, img: CanvasImageSource, W: number, H: number) {
  const iw = (img as HTMLImageElement).naturalWidth || (img as ImageBitmap).width, ih = (img as HTMLImageElement).naturalHeight || (img as ImageBitmap).height
  const sc = Math.max(W / iw, H / ih), w = iw * sc, h = ih * sc
  ctx.drawImage(img, (W - w) / 2, (H - h) / 2, w, h)
}

/** ウォーターマークのしるし（カプセル）。x, y は左上 */
function mark(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, fg: string, bg: string) {
  ctx.fillStyle = fg; ctx.beginPath(); ctx.arc(x + r, y + r, r, 0, Math.PI * 2); ctx.fill()
  ctx.fillStyle = bg; ctx.beginPath(); ctx.arc(x + r, y + r, r * 0.62, 0, Math.PI); ctx.fill()
  ctx.fillStyle = fg; ctx.fillRect(x + r * 0.3, y + r - r * 0.08, r * 1.4, r * 0.16)
}

export const bandHeight = (u: number) => Math.round(70 * u)

/** ウォーターマークの帯を下の端に描く（高さは bandHeight）。text が無ければしるしと配布元。textAlign は left で呼ぶ */
export function drawWatermark(ctx: CanvasRenderingContext2D, W: number, H: number, o: { template: CardTemplate; custom: boolean; text: string | null; deep: string; sub: string }) {
  const u = W / 1080
  const band = bandHeight(u), P = Math.round(40 * u)
  const { custom, deep, sub } = o
  const by = H - band
  const dark = custom || o.template === 'knight'
  ctx.fillStyle = custom ? 'rgba(15,23,42,0.9)' : dark ? '#0f172a' : o.template === 'ticket' ? '#f7f6f2' : 'rgba(255,255,255,0.82)'
  ctx.fillRect(0, by, W, band)
  if (o.template === 'ticket' && !custom) { ctx.strokeStyle = '#1f2937'; ctx.lineWidth = 2 * u; ctx.setLineDash([8 * u, 6 * u]); ctx.beginPath(); ctx.moveTo(0, by); ctx.lineTo(W, by); ctx.stroke(); ctx.setLineDash([]) }
  const ink = dark ? '#ffffff' : deep
  const r = 14 * u, mx = P, my = by + band / 2 - r
  const txt = o.text ?? 'ガチャボックス'
  let tx = mx
  if (!o.text) { mark(ctx, mx, my, r, ink, dark ? '#0f172a' : '#ffffff'); tx = mx + r * 2 + 12 * u }
  ctx.fillStyle = ink; ctx.font = `800 ${Math.round(24 * u)}px ${FONT}`; ctx.fillText(txt, tx, by + band / 2 + 9 * u)
  if (!o.text) {
    const w = ctx.measureText(txt).width
    ctx.font = `600 ${Math.round(18 * u)}px ${FONT}`; ctx.fillStyle = dark ? '#cbd5e1' : sub
    ctx.fillText('pon.klinglab.app', tx + w + 14 * u, by + band / 2 + 8 * u)
  }
}

function drawPage(c: CardInput, rows: CardRow[], o: CardOpts, page: number, pages: number): HTMLCanvasElement {
  const [W, H] = CARD_SIZES[o.ratio]
  const u = W / 1080
  const cv = document.createElement('canvas'); cv.width = W; cv.height = H
  const ctx = cv.getContext('2d')!
  const accent = hexOk(o.accent) ? o.accent! : '#e11d48'
  const deep = shade(accent, -0.45)
  const custom = !!o.image
  const band = o.watermark.show ? bandHeight(u) : 0
  // 背景と中の板
  let fg = '#1f2937', sub = '#475569', line = shade(accent, 0.78), title = deep, panel: [number, number, number, number]
  const P = Math.round(40 * u)
  if (custom) {
    coverImage(ctx, o.image!, W, H)
    panel = [P, P, W - P * 2, H - P * 2 - band]
    ctx.fillStyle = 'rgba(15,23,42,0.84)'; round(ctx, ...panel, 28 * u); ctx.fill()
    fg = '#f8fafc'; sub = '#cbd5e1'; line = 'rgba(255,255,255,0.14)'; title = '#ffffff'
  } else if (o.template === 'ribbon') {
    const g = ctx.createLinearGradient(0, 0, 0, H); g.addColorStop(0, shade(accent, 0.88)); g.addColorStop(1, '#ffedd5')
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H)
    panel = [P, P, W - P * 2, H - P * 2 - band]
  } else if (o.template === 'knight') {
    ctx.fillStyle = '#eef1f6'; ctx.fillRect(0, 0, W, H)
    panel = [P, P, W - P * 2, H - P * 2 - band]
    ctx.fillStyle = '#ffffff'; round(ctx, ...panel, 24 * u); ctx.fill()
    ctx.strokeStyle = '#dbe2ea'; ctx.lineWidth = 2 * u; ctx.stroke()
    line = '#eef1f6'
  } else {
    ctx.fillStyle = '#f7f6f2'; ctx.fillRect(0, 0, W, H)
    panel = [P, P, W - P * 2, H - P * 2 - band]
    ctx.strokeStyle = '#1f2937'; ctx.lineWidth = 3 * u; round(ctx, ...panel, 18 * u); ctx.stroke()
    line = '#9ca3af'; title = '#111827'
  }
  const [px, py, pw, ph] = panel
  const pad = Math.round(36 * u)
  const wide = o.ratio === 'wide'
  // 見出し（横は左の列、縦・正方形は上）
  const headW = wide ? pw * 0.36 : pw - pad * 2
  const hx = px + pad
  let hy = py + pad + (o.ratio === 'wide' ? 52 : 64) * u
  ctx.textBaseline = 'alphabetic'; ctx.textAlign = 'left'
  // ガチャ名: 入りきらなければ小さくし、それでも長ければ 2 行に（切らない）
  const big = wide ? 52 : 64
  let ts = big * u
  ctx.font = `700 ${Math.round(ts)}px ${FONT}`
  while (ctx.measureText(c.gacha).width > headW && ts > big * u * 0.7) { ts -= 2 * u; ctx.font = `700 ${Math.round(ts)}px ${FONT}` }
  ctx.fillStyle = title
  if (ctx.measureText(c.gacha).width > headW) {
    let cut = c.gacha.length
    while (cut > 1 && ctx.measureText(c.gacha.slice(0, cut)).width > headW) cut--
    ctx.fillText(c.gacha.slice(0, cut), hx, hy)
    hy += ts * 1.15
    ctx.fillText(fit(ctx, c.gacha.slice(cut), headW), hx, hy)
  } else ctx.fillText(c.gacha, hx, hy)
  const d = new Date(c.at)
  const meta = `${c.listener} さん · ${c.rolls}連${c.pt ? ` · ${c.pt.toLocaleString('ja-JP')}pt` : ''} · ${d.getMonth() + 1}/${d.getDate()}`
  ctx.fillStyle = sub; ctx.font = `400 ${Math.round((wide ? 28 : 32) * u)}px ${FONT}`
  if (wide) {
    const words = meta.split(' · '); let yy = hy + 52 * u
    for (const w of words) { ctx.fillText(fit(ctx, w, headW), hx, yy); yy += 40 * u }
  } else ctx.fillText(fit(ctx, meta, headW), hx, hy + 54 * u)
  if (pages > 1) { ctx.font = `600 ${Math.round(24 * u)}px ${FONT}`; ctx.textAlign = 'right'; ctx.fillText(`${page + 1} / ${pages}`, px + pw - pad, py + pad + 30 * u); ctx.textAlign = 'left' }
  // 行
  const cols = o.dense === 'B' && rows.length > capacity(o.ratio, 'A') ? 2 : 1
  const lx = wide ? px + pad + headW + pad : px + pad
  const lw = (wide ? pw - headW - pad * 3 : pw - pad * 2)
  const top = wide ? py + pad : hy + 100 * u
  const avail = py + ph - pad - top
  const perCol = Math.ceil(rows.length / cols) || 1
  const rh = Math.min((wide ? 76 : 92) * u, avail / Math.max(perCol, 1))
  const fs = Math.round(Math.min((wide ? 34 : 40) * u, rh * 0.46))
  const colW = (lw - (cols - 1) * pad) / cols
  rows.forEach((r, i) => {
    const col = Math.floor(i / perCol), x0 = lx + col * (colW + pad), y = top + (i % perCol) * rh, x1 = x0 + colW
    if (i % perCol) {
      ctx.strokeStyle = line; ctx.lineWidth = 2 * u
      if (o.template === 'ticket' && !custom) ctx.setLineDash([6 * u, 6 * u])
      ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke(); ctx.setLineDash([])
    }
    const mid = y + rh / 2 + fs * 0.36
    let x = x0
    if (r.tag) {
      ctx.font = `800 ${Math.round(fs * 0.72)}px ${FONT}`
      const t = fit(ctx, r.tag, 110 * u), bw = ctx.measureText(t).width + 20 * u, bh = fs * 1.05
      ctx.fillStyle = r.color ?? '#64748b'; round(ctx, x, y + rh / 2 - bh / 2, bw, bh, 6 * u); ctx.fill()
      ctx.fillStyle = '#ffffff'; ctx.fillText(t, x + 10 * u, y + rh / 2 + fs * 0.26)
      x += bw + 14 * u
    }
    const right = (r.pity ? 150 : 90) * u
    ctx.font = `${r.muted ? 400 : 700} ${fs}px ${FONT}`; ctx.fillStyle = r.muted ? sub : fg
    ctx.fillText(fit(ctx, r.name, x1 - right - x), x, mid)
    ctx.font = `700 ${Math.round(fs * 0.92)}px ${FONT}`; ctx.fillStyle = r.muted ? sub : fg; ctx.textAlign = 'right'
    ctx.fillText(`×${r.n}`, x1, mid)
    if (r.pity) {
      ctx.font = `700 ${Math.round(fs * 0.66)}px ${FONT}`; const w = ctx.measureText('天井').width + 20 * u
      ctx.fillStyle = shade(accent, 0.85); round(ctx, x1 - 80 * u - w, y + rh / 2 - fs * 0.5, w, fs, fs / 2); ctx.fill()
      ctx.fillStyle = deep; ctx.textAlign = 'center'; ctx.fillText('天井', x1 - 80 * u - w / 2, y + rh / 2 + fs * 0.24)
    }
    ctx.textAlign = 'left'
  })
  // ウォーターマークの帯
  if (band) drawWatermark(ctx, W, H, { template: o.template, custom, text: o.watermark.text, deep, sub })
  return cv
}

export const toBlob = (cv: HTMLCanvasElement) => new Promise<Blob>((ok, ng) => cv.toBlob((b) => (b ? ok(b) : ng(new Error('画像を作れませんでした'))), 'image/png'))

/** カードを作る（C の時だけ複数枚） */
export async function drawCards(c: CardInput, opts: Partial<CardOpts> = {}): Promise<Blob[]> {
  const o: CardOpts = { ...DEFAULT_CARD, ...opts, watermark: { ...DEFAULT_CARD.watermark, ...(opts.watermark ?? {}) } }
  const pages = cardPages(c.rows, o.ratio, o.dense)
  return Promise.all(pages.map((rows, i) => toBlob(drawPage(c, rows, o, i, pages.length))))
}

/** 1 枚目だけ（前の呼び方） */
export async function drawCard(c: CardInput, opts: Partial<CardOpts> = {}): Promise<Blob> {
  return (await drawCards(c, opts))[0]
}

/** スマホは共有シート（X・LINE へそのまま）、出来なければ保存。 */
export async function shareCard(blob: Blob | Blob[], name: string): Promise<'shared' | 'saved' | 'cancel'> {
  const blobs = Array.isArray(blob) ? blob : [blob]
  const names = blobs.map((_, i) => (blobs.length > 1 ? name.replace(/\.png$/, `-${i + 1}.png`) : name))
  const files = blobs.map((b, i) => new File([b], names[i], { type: 'image/png' }))
  const nav = navigator as Navigator & { canShare?: (d: ShareData) => boolean }
  if (nav.canShare?.({ files }) && matchMedia('(pointer: coarse)').matches) {
    try { await nav.share({ files }); return 'shared' } catch (e) { if ((e as Error).name === 'AbortError') return 'cancel' }
  }
  blobs.forEach((b, i) => {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(b); a.download = names[i]
    document.body.append(a); a.click(); a.remove()
    setTimeout(() => URL.revokeObjectURL(a.href), 4000)
  })
  return 'saved'
}

/** X の投稿画面の URL（文とタグは本人が投稿画面で自由に変えられる） */
export function xIntent(text: string, url: string, tags: string[]): string {
  const q = new URLSearchParams({ text, url })
  if (tags.length) q.set('hashtags', tags.join(','))
  return `https://x.com/intent/post?${q}`
}
