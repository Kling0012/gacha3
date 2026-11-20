// レアリティの並び。サーバーの既定（N=0, R=1, SR=2, SSR=3, UR=4, LR=5）と同じく「sort_order が大きいほど上」。
// ハズレのタグはローカルだけの物（サーバーでは tag 無し＋is_lose）。並びでは常に一番下。
import type { Tag, Workspace } from './types.ts'

export const LOSE_TAG_ID = 't-lose'
export const isLoseTag = (t: Pick<Tag, 'local_id'>) => t.local_id === LOSE_TAG_ID

/** 上下の比べ用。大きいほど上。ハズレは -1。 */
export const rank = (t: Pick<Tag, 'local_id' | 'sort_order'> | undefined | null) => (!t ? -2 : isLoseTag(t) ? -1 : t.sort_order)

/** 上のレアリティから順に。 */
export function sortTags<T extends Pick<Tag, 'local_id' | 'sort_order'>>(tags: T[]): T[] {
  return [...tags].sort((a, b) => rank(b) - rank(a))
}

/** 新しいレアリティの sort_order（今の一番上の 1 つ上）。 */
export const nextTopOrder = (tags: Tag[]) => Math.max(-1, ...tags.filter((t) => !isLoseTag(t)).map((t) => t.sort_order)) + 1

/**
 * 旧い向き（SSR=0 が上、デモ ceb09fa までの書き出し）を今の向きに直す。
 * 見分け方: ハズレ以外のタグで、確率が一番低い物（＝一番上のはず）の sort_order が一番小さい。
 * 直したら true。
 */
export function normalizeTagOrder(ws: Pick<Workspace, 'tags'>): boolean {
  const ts = ws.tags.filter((t) => !isLoseTag(t))
  if (ts.length < 2) return false
  const byOrder = [...ts].sort((a, b) => a.sort_order - b.sort_order)
  const low = byOrder[0], high = byOrder[byOrder.length - 1]
  const legacy = ws.tags.some((t) => isLoseTag(t) && t.sort_order > high.sort_order) || low.probability < high.probability
  if (!legacy) return false
  const max = high.sort_order
  for (const t of ts) t.sort_order = max - t.sort_order
  for (const t of ws.tags) if (isLoseTag(t)) t.sort_order = 0
  return true
}

/** 取り込み（POST /api/projects/import-local）に送るタグ。ハズレは送らない（景品の is_lose で表す）。向きはそのまま。 */
export function tagsForServer(ws: Pick<Workspace, 'tags'>) {
  return ws.tags.filter((t) => !isLoseTag(t)).map((t) => ({ local_id: t.local_id, name: t.name, color: t.color, probability: t.probability, sort_order: t.sort_order }))
}

export const RARITY_PRESETS: { name: string; color: string }[] = [
  { name: 'LR', color: '#db2777' },
  { name: 'UR', color: '#dc2626' },
  { name: 'SSR', color: '#d97706' },
  { name: 'SR', color: '#7c3aed' },
  { name: 'R', color: '#2563eb' },
  { name: 'N', color: '#64748b' },
]
