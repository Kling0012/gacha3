// 景品管理のファイルをガチャへ取り込む時の決まり（2026-11-27、利用者 10:40 案 A）
import type { FileItem, GachaPrize, GachaSet } from '../api/types.ts'

/** そのガチャで既に景品に使っているファイル（取り込みの一覧から除く） */
export function usedFileIds(prizes: Pick<GachaPrize, 'file_id' | 'is_lose'>[]): number[] {
  return [...new Set(prizes.filter((p) => !p.is_lose && p.file_id != null).map((p) => p.file_id as number))]
}

/** 探す・除く・何件まで出すか。一覧は切り捨てず、出す件数だけを limit で決める */
export function pickerView(files: FileItem[], { q = '', exclude = [], limit = Infinity }: { q?: string; exclude?: number[]; limit?: number }) {
  const s = q.trim().toLowerCase()
  const ex = new Set(exclude)
  const hit = files.filter((f) => !ex.has(f.id) && (!s || f.original_name.toLowerCase().includes(s) || (f.text_content ?? '').toLowerCase().includes(s)))
  return { shown: hit.slice(0, limit), total: hit.length }
}

/** 景品を追加できるガチャか（一度回した・終えたガチャはサーバーが 400 を返す） */
export function canAddPrizes(g: Pick<GachaSet, 'status' | 'can_edit' | 'has_rolls'>): boolean {
  return g.status !== 'distributed' && g.can_edit !== false && !g.has_rolls
}
