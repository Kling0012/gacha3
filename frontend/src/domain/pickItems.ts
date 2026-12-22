import { nameKey } from './names.ts'

export interface PickTarget { id: number; name: string; listener_id?: number | null }
export interface PickPerson { id: number; name: string; project_ids: number[] }
export interface PickItem { id: number | string; name: string; sub?: string }

/** このイベントの参加者を先に、まだ参加していない人（配信者の他のイベントの人）を後ろに並べる。
 *  listener_id が null・未設定の行でも重複しないよう、ID と正規化名の両方で除く。 */
export function buildPickItems(
  targets: readonly PickTarget[],
  people: readonly PickPerson[],
  projectNames: ReadonlyMap<number, string>,
): PickItem[] {
  const hereIds = new Set(targets.map((t) => t.listener_id).filter((x): x is number => x != null))
  const hereNames = new Set(targets.map((t) => nameKey(t.name)).filter(Boolean))
  return [
    ...targets.map((t): PickItem => ({ id: t.id, name: t.name })),
    ...people
      .filter((p) => {
        if (hereIds.has(p.id)) return false
        const k = nameKey(p.name)
        return !k || !hereNames.has(k)
      })
      .map((p): PickItem => ({
        id: `l${p.id}`,
        name: p.name,
        sub: p.project_ids.map((x) => projectNames.get(x)).filter(Boolean).join('・') || 'ほかのイベント',
      })),
  ]
}
