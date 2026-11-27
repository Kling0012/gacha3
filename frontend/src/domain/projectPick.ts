// プロジェクトを選ぶ所（上の切り替え）の並び（#352）。数が多くても選びやすいように:
// ピン留め → 最近使った 5 件 → ほか（名前順で 40 件まで、あとは一覧で探す）。
// アーカイブは出さない（いま開いている物だけは、選べなくならないように出す）。
export interface Pickable { id: number; name: string; status: string; pinned?: boolean; last_used_at?: string | null }
export interface PickGroups<T> { pinned: T[]; recent: T[]; others: T[]; hidden: number }

export const RECENT_MAX = 5
export const OTHERS_MAX = 40

const t = (s?: string | null) => (s ? Date.parse(s) || 0 : 0)

export function pickGroups<T extends Pickable>(items: T[], current: number | null): PickGroups<T> {
  const shown = items.filter((p) => p.status !== 'archived' || p.id === current)
  const pinned = shown.filter((p) => p.pinned).sort((a, b) => a.name.localeCompare(b.name, 'ja'))
  const rest = shown.filter((p) => !p.pinned)
  const recent = rest.filter((p) => p.last_used_at).sort((a, b) => t(b.last_used_at) - t(a.last_used_at)).slice(0, RECENT_MAX)
  const used = new Set(recent.map((p) => p.id))
  const left = rest.filter((p) => !used.has(p.id)).sort((a, b) => a.name.localeCompare(b.name, 'ja'))
  let others = left.slice(0, OTHERS_MAX)
  // いま開いている物が 40 件の外なら足す（選んだ状態を表示できるように）
  const cur = left.find((p) => p.id === current)
  if (cur && !others.includes(cur)) others = [...others, cur]
  return { pinned, recent, others, hidden: left.length - others.length }
}
