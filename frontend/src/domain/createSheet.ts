// 作るシート（設計案 6 章）: コピー元の一覧。このプロジェクトのガチャを先に、他のプロジェクトは後ろに名前つきで
export type Src = { id: number; name: string; project_id: number; project: string | null; prizes: number; draw_mode: string }
export function copySources(pid: number, lists: { project_id: number; project: string; sets: { id: number; name: string; prizes: unknown[]; draw_mode: string }[] }[], q = ''): Src[] {
  const s = q.trim().toLowerCase()
  const all = lists.flatMap((l) => l.sets.map((x) => ({ id: x.id, name: x.name, project_id: l.project_id, project: l.project_id === pid ? null : l.project, prizes: x.prizes.length, draw_mode: x.draw_mode })))
  return all.filter((x) => !s || x.name.toLowerCase().includes(s) || (x.project ?? '').toLowerCase().includes(s))
    .sort((a, b) => (a.project === null ? 0 : 1) - (b.project === null ? 0 : 1))
}
