import type { Person, Project, Target } from '../api/types.ts'

export function parseListenerParam(raw: unknown): number | null {
  const v = Array.isArray(raw) ? raw[0] : raw
  if (typeof v !== 'string') return null
  const s = v.trim()
  if (!/^\d+$/.test(s)) return null
  const n = Number(s)
  return Number.isSafeInteger(n) && n > 0 ? n : null
}

export function pickFallbackProjectId(
  projects: readonly Pick<Project, 'id' | 'status'>[],
  lastProjectId: number | null,
): number | null {
  const active = projects.filter((p) => p.status !== 'archived')
  if (!active.length) return null
  if (lastProjectId != null && active.some((p) => p.id === lastProjectId)) return lastProjectId
  return active[0].id
}

export function resolveInitialListener(
  lid: number,
  targets: readonly Pick<Target, 'id' | 'name' | 'listener_id'>[],
  people: readonly Pick<Person, 'id' | 'name'>[],
): { id: number | string; name: string } | null {
  const t = targets.find((x) => x.listener_id === lid)
  if (t) return { id: t.id, name: t.name }
  const p = people.find((x) => x.id === lid)
  if (p) return { id: `l${p.id}`, name: p.name }
  return null
}

export function buildSetSwitchQuery(
  currentQuery: Record<string, unknown>,
  selectedLid: number | null,
  preserveExistingListener: boolean,
): Record<string, string | string[] | null | undefined> {
  const next: Record<string, string | string[] | null | undefined> = {}
  for (const [k, v] of Object.entries(currentQuery)) {
    if (k === 'listener') continue
    next[k] = v as string | string[] | null | undefined
  }
  if (selectedLid != null) {
    next.listener = String(selectedLid)
  } else if (preserveExistingListener && currentQuery.listener != null) {
    next.listener = currentQuery.listener as string | string[]
  }
  return next
}
