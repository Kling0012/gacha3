// お品書きの画像（B-5）: ガチャの景品の一覧を 1 枚に。PNG と、レイヤーを分けた PSD をブラウザの中で作る。
// menuOrder・menuLayout は DOM に依存しない（tests から読む）。drawMenu 以降はブラウザだけ。
import { FONT, fit, round } from './card.ts'
import { writePsd, type PsdLayer } from './psd.ts'

export type MenuSort = 'asis' | 'rarity' | 'name' | 'manual'
export type MenuTheme = 'light' | 'dark' | 'plain'
export interface MenuItem { key: string; name: string; tag: string | null; color: string | null; rank: number } // rank は大きいほど上

export const MENU_THEMES: Record<MenuTheme, { label: string; bg: string; panel: string; title: string; text: string; sub: string; box: string; brand: string }> = {
  light: { label: '明るい', bg: '#fff1f2', panel: '#ffffff', title: '#881337', text: '#1f2937', sub: '#475569', box: '#ffe4e6', brand: '#be123c' },
  dark: { label: '暗い', bg: '#020617', panel: '#0f172a', title: '#fda4af', text: '#f1f5f9', sub: '#94a3b8', box: '#1e293b', brand: '#fb7185' },
  plain: { label: 'シンプル', bg: '#f1f5f9', panel: '#ffffff', title: '#0f172a', text: '#0f172a', sub: '#475569', box: '#f1f5f9', brand: '#334155' },
}

/** manual は key の並び。並びに無い物（あとで追加した景品）は今の並びで後ろへ。 */
export function menuOrder<T extends MenuItem>(items: T[], sort: MenuSort, manual: string[] = []): T[] {
  const at = new Map(items.map((x, i) => [x.key, i]))
  if (sort === 'rarity') return [...items].sort((a, b) => b.rank - a.rank || at.get(a.key)! - at.get(b.key)!)
  if (sort === 'name') return [...items].sort((a, b) => a.name.localeCompare(b.name, 'ja'))
  if (sort === 'manual') {
    const m = new Map(manual.map((k, i) => [k, i]))
    const pos = (x: T) => m.get(x.key) ?? manual.length + at.get(x.key)!
    return [...items].sort((a, b) => pos(a) - pos(b))
  }
  return items
}

export const MENU_W = 1080
const PAD = 64, HEAD = 200, GAP = 28, TEXT_H = 112, FOOT = 96

/** 列の数と、景品ごとの画像・文字の枠。 */
export function menuLayout(n: number) {
  const cols = n <= 1 ? 1 : n <= 4 ? 2 : 3
  const inner = MENU_W - PAD * 2 - 48
  const cw = Math.floor((inner - GAP * (cols - 1)) / cols)
  const x0 = PAD + 24, y0 = PAD + HEAD
  const cells = Array.from({ length: n }, (_, i) => {
    const x = x0 + (i % cols) * (cw + GAP), y = y0 + Math.floor(i / cols) * (cw + TEXT_H + GAP)
    return { img: { x, y, w: cw, h: cw }, text: { x, y: y + cw, w: cw, h: TEXT_H } }
  })
  const rows = Math.ceil(n / cols)
  const height = y0 + rows * (cw + TEXT_H) + Math.max(0, rows - 1) * GAP + FOOT + PAD
  return { cols, width: MENU_W, height, cells }
}

interface Layer { name: string; x: number; y: number; cv: HTMLCanvasElement }
export interface Menu { width: number; height: number; layers: Layer[] }

function layer(name: string, x: number, y: number, w: number, h: number): [Layer, CanvasRenderingContext2D] {
  const cv = document.createElement('canvas')
  cv.width = Math.max(1, w); cv.height = Math.max(1, h)
  const ctx = cv.getContext('2d')!
  ctx.textBaseline = 'alphabetic'
  return [{ name, x, y, cv }, ctx]
}

/** 見出し・景品の画像・文字を別々のレイヤーに描く（下から上の順）。 */
export function drawMenu(title: string, items: (MenuItem & { img: ImageBitmap | null })[], theme: MenuTheme): Menu {
  const t = MENU_THEMES[theme]
  const L = menuLayout(items.length)
  const out: Layer[] = []
  const [bg, b] = layer('背景', 0, 0, L.width, L.height)
  b.fillStyle = t.bg; b.fillRect(0, 0, L.width, L.height)
  round(b, PAD / 2, PAD / 2, L.width - PAD, L.height - PAD, 40); b.fillStyle = t.panel; b.fill()
  out.push(bg)
  const hw = L.width - PAD * 2 - 48
  const [hd, h] = layer('見出し', PAD + 24, PAD, hw, HEAD)
  h.fillStyle = t.title; h.font = `700 64px ${FONT}`; h.fillText(fit(h, title, hw), 0, 96)
  h.fillStyle = t.sub; h.font = `400 34px ${FONT}`; h.fillText(`景品 ${items.length} 種`, 0, 152)
  out.push(hd)
  items.forEach((it, i) => {
    const c = L.cells[i]
    const [im, g] = layer(`${it.name} 画像`, c.img.x, c.img.y, c.img.w, c.img.h)
    round(g, 0, 0, c.img.w, c.img.h, 24); g.fillStyle = t.box; g.fill()
    if (it.img) {
      const s = Math.min(c.img.w / it.img.width, c.img.h / it.img.height)
      const w = it.img.width * s, hh = it.img.height * s
      g.save(); round(g, 0, 0, c.img.w, c.img.h, 24); g.clip()
      g.drawImage(it.img, (c.img.w - w) / 2, (c.img.h - hh) / 2, w, hh); g.restore()
    } else {
      g.fillStyle = t.sub; g.font = `700 ${Math.round(c.img.w / 3)}px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle'
      g.fillText([...it.name][0] ?? '', c.img.w / 2, c.img.h / 2)
    }
    out.push(im)
    const [tx, x] = layer(`${it.name} 文字`, c.text.x, c.text.y, c.text.w, c.text.h)
    if (it.tag) {
      x.fillStyle = it.color ?? '#64748b'; round(x, 0, 24, 18, 18, 5); x.fill()
      x.fillStyle = t.sub; x.font = `700 26px ${FONT}`; x.fillText(fit(x, it.tag, c.text.w - 28), 28, 42)
    }
    x.fillStyle = t.text; x.font = `600 32px ${FONT}`; x.fillText(fit(x, it.name, c.text.w), 0, it.tag ? 88 : 52)
    out.push(tx)
  })
  const [ft, f] = layer('署名', PAD + 24, L.height - PAD - FOOT, hw, FOOT)
  f.fillStyle = t.brand; f.font = `700 30px ${FONT}`; f.textAlign = 'right'; f.fillText('ガチャボックス', hw, FOOT - 36)
  out.push(ft)
  return { width: L.width, height: L.height, layers: out }
}

function flatten(m: Menu): HTMLCanvasElement {
  const cv = document.createElement('canvas')
  cv.width = m.width; cv.height = m.height
  const ctx = cv.getContext('2d')!
  for (const l of m.layers) ctx.drawImage(l.cv, l.x, l.y)
  return cv
}

export function menuPng(m: Menu): Promise<Blob> {
  return new Promise((ok, ng) => flatten(m).toBlob((b) => (b ? ok(b) : ng(new Error('画像を作れませんでした'))), 'image/png'))
}

export function menuPsd(m: Menu): Blob {
  const layers: PsdLayer[] = m.layers.map((l) => ({ name: l.name, left: l.x, top: l.y, width: l.cv.width, height: l.cv.height,
    rgba: l.cv.getContext('2d')!.getImageData(0, 0, l.cv.width, l.cv.height).data }))
  const all = flatten(m).getContext('2d')!.getImageData(0, 0, m.width, m.height).data
  return new Blob([writePsd(m.width, m.height, layers, all) as BlobPart], { type: 'image/vnd.adobe.photoshop' })
}
