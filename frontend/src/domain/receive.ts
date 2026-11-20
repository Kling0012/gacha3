// 受け取りページの並べ方（ガチャごとの組・広告の位置）。画面に依らない計算だけ。
import type { DLFile, DLPage, DLText } from '../api/types.ts'

export interface RecvRow { key: string; id: number; name: string; tag: string | null; size: number | null; mime: string | null; text: string | null }
export interface RecvGroup { key: string; set_id: number | null; name: string; at: string | null; rows: RecvRow[] }

const fileRow = (g: string, f: DLFile): RecvRow => ({ key: `${g}:f${f.id}`, id: f.id, name: f.original_name, tag: f.tag_name, size: f.file_size, mime: f.mime_type, text: null })
const textRow = (g: string, t: DLText): RecvRow => ({ key: `${g}:t${t.id}`, id: t.id, name: t.original_name, tag: t.tag_name, size: null, mime: null, text: t.text_content })

/** 個別にもらった物を先頭に、あとはガチャごと（最後に当てた日が新しい順）。 */
export function groupItems(p: DLPage): RecvGroup[] {
  const out: RecvGroup[] = []
  const common = [...p.common_files.map((f) => fileRow('c', f)), ...p.common_text_entries.map((t) => textRow('c', t))]
  if (common.length) out.push({ key: 'c', set_id: null, name: '個別にもらった物', at: null, rows: common })
  const sets = new Map<number, RecvGroup>()
  const put = (x: DLFile | DLText, row: (g: string) => RecvRow) => {
    const id = x.gacha_set_id ?? 0
    const g = sets.get(id) ?? { key: `s${id}`, set_id: x.gacha_set_id, name: x.gacha_set_name ?? 'ガチャ', at: null, rows: [] }
    g.rows.push(row(g.key))
    if (x.won_at && (!g.at || x.won_at > g.at)) g.at = x.won_at
    sets.set(id, g)
  }
  for (const f of p.files) put(f, (k) => fileRow(k, f))
  for (const t of p.text_entries) put(t, (k) => textRow(k, t))
  return out.concat([...sets.values()].sort((a, b) => (b.at ?? '').localeCompare(a.at ?? '')))
}

export interface Block { rows: RecvRow[]; first: boolean; ad: number | null; spaced: boolean }

/**
 * 組の中を、広告の位置で区切る。全体を通して 12 行ごとに 1 枠（行の数え方は組をまたぐ）。
 * 末尾の短い残りの後ろには出さない（前の枠と 1 画面に並ぶので）。spaced = 前の枠と 1 画面ぶん空ける区切り。
 */
export function layout(groups: RecvGroup[], per = 12): Block[][] {
  const total = groups.reduce((s, g) => s + g.rows.length, 0)
  const chunks = Math.ceil(total / per)
  const adAfter = (k: number) => k < chunks - 1 || chunks === 1 || (k + 1) * per <= total
  let i = 0
  return groups.map((g) => {
    const blocks: Block[] = []
    for (const r of g.rows) {
      const k = Math.floor(i / per)
      if (!blocks.length || i % per === 0) blocks.push({ rows: [], first: !blocks.length, ad: null, spaced: i % per === 0 && k > 0 && adAfter(k) })
      blocks[blocks.length - 1].rows.push(r)
      if ((i % per === per - 1 || i === total - 1) && adAfter(k)) blocks[blocks.length - 1].ad = k + 1
      i++
    }
    return blocks
  })
}

export const isUrl = (s: string) => /^https?:\/\/\S+$/.test(s.trim())

export function kindIcon(mime: string | null): 'image' | 'music' | 'video' | 'file' {
  if (mime?.startsWith('image/')) return 'image'
  if (mime?.startsWith('audio/')) return 'music'
  if (mime?.startsWith('video/')) return 'video'
  return 'file'
}

export function fmtSize(n: number): string {
  if (n >= 1024 * 1024) return `${(n / 1024 / 1024).toLocaleString('ja-JP', { maximumFractionDigits: 1 })} MB`
  return `${Math.max(1, Math.round(n / 1024)).toLocaleString('ja-JP')} KB`
}

export function saveBlob({ blob, filename }: { blob: Blob; filename: string }) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
