// 景品管理のファイルをガチャへ取り込む時の決まり（2026-11-27、利用者 10:40 案 A）
import type { FileItem, GachaPrize, GachaSet, PrizeCreate, PrizePatch } from '../api/types.ts'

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

/** 消した景品を「元に戻す」時に送る中身（#496）。作る時に渡せない設定は、作った後に patch で戻す */
export function prizeUndo(p: GachaPrize): { create: PrizeCreate; patch: PrizePatch | null } {
  const create: PrizeCreate = {
    name: p.name, weight: p.weight, is_lose: p.is_lose, lose_message: p.lose_message, file_id: p.file_id, tag_id: p.tag_id,
    description: p.description,
    // 仮置き（ファイル未設定）は仮置きのまま作る。名前だけのテキストのファイルを作らない
    placeholder: !p.is_lose && !p.file_id && !!p.is_pending,
  }
  const patch: PrizePatch = {}
  if (p.is_pickup) patch.is_pickup = true
  if (p.comp_eligible === false) patch.comp_eligible = false
  return { create, patch: Object.keys(patch).length ? patch : null }
}
