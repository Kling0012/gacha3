// 作るシート（設計案 6 章）: コピー元の一覧。このイベントのガチャを先に、他のイベントは後ろに名前つきで
import type { CopySource } from '../api/types.ts'

export type Src = { id: number; name: string; project_id: number; project: string | null; prizes: number; draw_mode: string }
export function copySources(pid: number, items: Pick<CopySource, 'id' | 'name' | 'project_id' | 'project_name' | 'draw_mode' | 'prize_count'>[], q = ''): Src[] {
  const s = q.trim().toLowerCase()
  const all = items.map((x) => ({ id: x.id, name: x.name, project_id: x.project_id, project: x.project_id === pid ? null : x.project_name, prizes: x.prize_count, draw_mode: x.draw_mode }))
  return all.filter((x) => !s || x.name.toLowerCase().includes(s) || (x.project ?? '').toLowerCase().includes(s))
    .sort((a, b) => (a.project === null ? 0 : 1) - (b.project === null ? 0 : 1))
}
