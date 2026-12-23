// 受け取りページの並べ方（ガチャごとの組）。画面に依らない計算だけ。
import type { DLFile, DLPage, DLPending, DLText } from '../api/types.ts'

import type { ItemKind } from './prizeKind.ts'

export interface RecvRow { key: string; id: number; name: string; tag: string | null; size: number | null; mime: string | null; kind?: ItemKind | null; text: string | null; pending?: boolean }
export interface RecvGroup { key: string; set_id: number | null; name: string; at: string | null; rows: RecvRow[] }

// キーに等級も入れる。同じファイルを別の等級で当てた行が、再生や保存の状態を共有しないように
const fileRow = (g: string, f: DLFile): RecvRow => ({ key: `${g}:f${f.id}:${f.tag_id ?? ''}`, id: f.id, name: f.original_name, tag: f.tag_name, size: f.file_size, mime: f.mime_type, kind: f.item_kind, text: null })
const textRow = (g: string, t: DLText): RecvRow => ({ key: `${g}:t${t.id}`, id: t.id, name: t.original_name, tag: t.tag_name, size: null, mime: null, text: t.text_content })
const pendingRow = (g: string, t: DLPending): RecvRow => ({ key: `${g}:p${t.id}`, id: t.id, name: t.original_name, tag: t.tag_name, size: null, mime: null, text: null, pending: true })

/** 個別にもらった物を先頭に、あとはガチャごと（最後に当てた日が新しい順）。 */
export function groupItems(p: DLPage): RecvGroup[] {
  const out: RecvGroup[] = []
  const common = [...p.common_files.map((f) => fileRow('c', f)), ...p.common_text_entries.map((t) => textRow('c', t))]
  if (common.length) out.push({ key: 'c', set_id: null, name: '個別にもらった物', at: null, rows: common })
  const sets = new Map<number, RecvGroup>()
  const put = (x: DLFile | DLText | DLPending, row: (g: string) => RecvRow) => {
    const id = x.gacha_set_id ?? 0
    const g = sets.get(id) ?? { key: `s${id}`, set_id: x.gacha_set_id, name: x.gacha_set_name ?? 'ガチャ', at: null, rows: [] }
    g.rows.push(row(g.key))
    if (x.won_at && (!g.at || x.won_at > g.at)) g.at = x.won_at
    sets.set(id, g)
  }
  for (const f of p.files) put(f, (k) => fileRow(k, f))
  for (const t of p.text_entries) put(t, (k) => textRow(k, t))
  for (const t of p.pending_entries ?? []) put(t, (k) => pendingRow(k, t))
  return out.concat([...sets.values()].sort((a, b) => (b.at ?? '').localeCompare(a.at ?? '')))
}

export const isUrl = (s: string) => /^https?:\/\/\S+$/.test(s.trim())

const PREVIEWABLE_IMAGE_MIMES = new Set([
  'image/png',
  'image/jpeg',
  'image/webp',
  'image/gif',
  'image/avif',
  'image/bmp',
])

export type MediaKind = 'voice' | 'video' | 'image'

/** 再生・表示の部品を出す行（音声・動画・画像）。mime が先、種類は mime で分からない時の目安 */
export function mediaOf(kind: RecvRow['kind'], mime: string | null): MediaKind | null {
  const m = mime?.split(';', 1)[0]?.trim().toLowerCase() ?? ''
  if (m.startsWith('audio/')) return 'voice'
  if (m.startsWith('video/')) return 'video'
  if (PREVIEWABLE_IMAGE_MIMES.has(m)) return 'image'
  return kind === 'voice' || kind === 'video' ? kind : null
}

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

/** メンバー分の保存（#387）の範囲: ZIP に入るファイルを当てたガチャと、何か保存できる物（個別の景品を含む）があるか。テキストは ZIP に入らない */
export function saveRanges(p: Pick<DLPage, 'files' | 'common_files'> | null) {
  const m = new Map<number, string>()
  for (const f of p?.files ?? []) if (f.gacha_set_id != null) m.set(f.gacha_set_id, f.gacha_set_name ?? 'ガチャ')
  const sets = [...m].map(([id, name]) => ({ id, name }))
  return { sets, any: sets.length > 0 || (p?.common_files.length ?? 0) > 0 }
}

export function saveBlob({ blob, filename }: { blob: Blob; filename: string }) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
