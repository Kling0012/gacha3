// 週間予定の画像（#392）。公開の回だけを 1 週間分の 1 枚の PNG にする。字・帯などの部品は結果のカード（card.ts）と同じ。
// scheduleRows・scheduleCardOpts は DOM に依存しない（tests から読む）。drawScheduleCard はブラウザだけ。
import type { Occurrence } from '../api/types.ts'
import type { CardDesign } from '../api/paid.ts'
import { CARD_SIZES, FONT, bandHeight, coverImage, drawWatermark, fit, round, shade, toBlob, type CardRatio } from './card.ts'
import { dayLabel, timeRange, weekDates, weekLabel } from './schedule.ts'

/** gap は列の最後を空ける行 */
export interface ScheduleRow { kind: 'day' | 'item' | 'more' | 'gap'; text: string; time?: string }

/** 1 枚に並べる列と、1 列の行の数（日の見出し・「ほか N 件」を含む） */
export const SCHEDULE_LAYOUT: Record<CardRatio, { cols: number; perCol: number }> = { wide: { cols: 2, perCol: 8 }, square: { cols: 1, perCol: 14 }, tall: { cols: 1, perCol: 18 } }

/** 公開で休みでない回を、日の見出しつきの行に。入りきらない分は最後の 1 行にまとめる。occ は開始の順 */
export function scheduleRows(occ: Occurrence[], ratio: CardRatio): ScheduleRow[] {
  const { cols, perCol } = SCHEDULE_LAYOUT[ratio]
  const max = cols * perCol
  const shown = occ.filter((o) => o.is_public && !o.skipped)
  const rows: ScheduleRow[] = []
  let day = ''
  for (const o of shown) {
    if (o.date !== day) {
      day = o.date
      if (rows.length % perCol === perCol - 1) rows.push({ kind: 'gap', text: '' })
      rows.push({ kind: 'day', text: dayLabel(day) })
    }
    rows.push({ kind: 'item', text: o.title, time: timeRange(o) })
  }
  if (rows.length <= max) return rows
  const kept = rows.slice(0, max - 1)
  while (kept.length && kept[kept.length - 1].kind !== 'item') kept.pop()
  kept.push({ kind: 'more', text: `ほか ${shown.length - kept.filter((r) => r.kind === 'item').length} 件` })
  return kept
}

/** 描く時の設定。ロゴを消すのと自分の画像は 500 円のプランの人だけ（残っている値は使わない） */
export function scheduleCardOpts(d: Pick<CardDesign, 'sched_ratio' | 'sched_watermark_show' | 'sched_image_url'>, canUpload: boolean | undefined) {
  return { ratio: d.sched_ratio, watermark: canUpload ? d.sched_watermark_show : true, imageUrl: canUpload ? d.sched_image_url : null }
}

/** monday の週の画像。occ は週の外の回を含んでいてよい */
export function drawScheduleCard(monday: string, occ: Occurrence[], o: { ratio: CardRatio; watermark: boolean; image?: CanvasImageSource | null }): Promise<Blob> {
  const [W, H] = CARD_SIZES[o.ratio]
  const u = W / 1080
  const cv = document.createElement('canvas'); cv.width = W; cv.height = H
  const ctx = cv.getContext('2d')!
  // 標準の色は結果のカードの既定と同じ
  const accent = '#e11d48'
  const deep = shade(accent, -0.45)
  const custom = !!o.image
  const band = o.watermark ? bandHeight(u) : 0
  const P = Math.round(40 * u), pad = Math.round(36 * u)
  const panel: [number, number, number, number] = [P, P, W - P * 2, H - P * 2 - band]
  let fg = '#1f2937', sub = '#475569', line = shade(accent, 0.78), title = deep
  if (custom) {
    coverImage(ctx, o.image!, W, H)
    ctx.fillStyle = 'rgba(15,23,42,0.84)'; round(ctx, ...panel, 28 * u); ctx.fill()
    fg = '#f8fafc'; sub = '#cbd5e1'; line = 'rgba(255,255,255,0.14)'; title = '#ffffff'
  } else {
    const g = ctx.createLinearGradient(0, 0, 0, H); g.addColorStop(0, shade(accent, 0.88)); g.addColorStop(1, '#ffedd5')
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H)
  }
  const [px, py, pw, ph] = panel
  const wide = o.ratio === 'wide'
  const x0 = px + pad, width = pw - pad * 2
  ctx.textBaseline = 'alphabetic'; ctx.textAlign = 'left'
  // 見出し。横は期間を右に並べ、縦・正方形は下の行に
  const hy = py + pad + (wide ? 36 : 56) * u
  ctx.fillStyle = title; ctx.font = `700 ${Math.round((wide ? 46 : 60) * u)}px ${FONT}`
  ctx.fillText('配信予定', x0, hy)
  const after = ctx.measureText('配信予定').width + 24 * u
  ctx.fillStyle = sub; ctx.font = `600 ${Math.round((wide ? 28 : 34) * u)}px ${FONT}`
  ctx.fillText(weekLabel(monday, new Date()), wide ? x0 + after : x0, wide ? hy : hy + 52 * u)
  // 行
  const days = new Set(weekDates(monday))
  const rows = scheduleRows(occ.filter((x) => days.has(x.date)), o.ratio)
  const { cols, perCol } = SCHEDULE_LAYOUT[o.ratio]
  const top = wide ? hy + 22 * u : hy + 88 * u
  // 1 列に収まる少ない週は幅いっぱいの 1 列で、行を大きく
  const used = rows.length > perCol ? cols : 1
  const rh = Math.min(64 * u, (py + ph - (wide ? 18 * u : pad) - top) / (used > 1 ? perCol : Math.max(1, rows.length)))
  const fs = Math.round(Math.min(32 * u, rh * 0.58))
  const colW = (width - (used - 1) * pad) / used
  const indent = 12 * u, gap = 18 * u
  ctx.font = `700 ${fs}px ${FONT}`
  const timeW = Math.max(0, ...rows.map((r) => (r.time ? ctx.measureText(r.time).width : 0)))
  rows.forEach((r, i) => {
    const x = x0 + Math.floor(i / perCol) * (colW + pad), y = top + (i % perCol) * rh, mid = y + rh / 2 + fs * 0.36
    if (r.kind === 'day') {
      ctx.fillStyle = title; ctx.font = `800 ${fs}px ${FONT}`; ctx.fillText(r.text, x, mid)
      ctx.strokeStyle = line; ctx.lineWidth = 2 * u; ctx.beginPath(); ctx.moveTo(x, y + rh - 2 * u); ctx.lineTo(x + colW, y + rh - 2 * u); ctx.stroke()
    } else if (r.kind === 'item') {
      ctx.fillStyle = fg; ctx.font = `700 ${fs}px ${FONT}`; ctx.fillText(r.time!, x + indent, mid)
      // fit は 1 文字ずつ縮めるので、絵文字の片割れが残ったら落とす
      ctx.font = `400 ${fs}px ${FONT}`; ctx.fillText(fit(ctx, r.text, colW - indent - timeW - gap).replace(/\p{Surrogate}(?=…$)/u, ''), x + indent + timeW + gap, mid)
    } else if (r.kind === 'more') {
      ctx.fillStyle = sub; ctx.font = `400 ${fs}px ${FONT}`; ctx.fillText(r.text, x + indent, mid)
    }
  })
  if (band) drawWatermark(ctx, W, H, { template: 'ribbon', custom, text: null, deep, sub })
  return toBlob(cv)
}

// ---- 覚える時に送る形。サーバーは sched_* だけの保存ではカードの設定に触れず、カードの保存では送らない sched_* を残す
/** 予定の画像で選んだ形: sched_* だけを送る。500 円だけの 2 つは選べる人の分だけ */
export function schedulePut(chosen: CardDesign): Partial<CardDesign> {
  const own = chosen.can_upload_design ? { sched_watermark_show: chosen.sched_watermark_show, sched_image_id: chosen.sched_image_id } : {}
  return { sched_ratio: chosen.sched_ratio, ...own }
}
/** 結果のカードの設定の保存: 予定の画像の分は送らない */
export function withoutSchedule(d: CardDesign): Partial<CardDesign> {
  const { sched_ratio: _r, sched_watermark_show: _w, sched_image_id: _i, sched_image_url: _u, ...card } = d
  return card
}
