// リスナー名の比べ方（2026-11-21 利用者決定）。保存する名前は打ったまま、比べるときだけ揃える。
// NFKC（全角半角）→ 空白を全部除く → 小文字。サーバーの app/services/names.py と同じ。
export const nameKey = (s: string) => (s ?? '').normalize('NFKC').replace(/\s+/g, '').toLowerCase()

/** キーワードで探す（部分一致、上限なし）。前から一致する人を先に。 */
export function searchNames<T extends { name: string }>(items: T[], q: string): T[] {
  const k = nameKey(q)
  if (!k) return []
  const hit = items.filter((x) => nameKey(x.name).includes(k))
  return hit.sort((a, b) => Number(!nameKey(a.name).startsWith(k)) - Number(!nameKey(b.name).startsWith(k)))
}

/** 比べると同じ名前の人（同名で作らせない）。 */
export const sameName = <T extends { name: string }>(items: T[], name: string): T | undefined => {
  const k = nameKey(name)
  return k ? items.find((x) => nameKey(x.name) === k) : undefined
}
