// 回す画面の名前の候補に混ぜる Discord のメンバー（2026-11-22 A-2）。選ぶと名前が入るだけで結び付けない
import { nameKey, sameName, searchNames } from './names.ts'

/** 打った名前に当たる Discord の名前。もういるメンバーと同じ名前・打った名前そのものは除く */
export function discordCandidates(names: string[], items: { name: string }[], q: string): string[] {
  const k = nameKey(q)
  return searchNames(names.map((name) => ({ name })), q).map((x) => x.name).filter((n) => nameKey(n) !== k && !sameName(items, n))
}
