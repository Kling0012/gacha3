// 表の見出しでの並べ替え（D15）。並びは "列:向き" の文字列で持つ（例 "created_at:desc"）。
export type Dir = 'asc' | 'desc'
export function parseSort(s: string): [string, Dir] { const [k, d] = s.split(':'); return [k, d === 'asc' ? 'asc' : 'desc'] }
/** 同じ列を押したら向きを逆に、違う列ならその列の最初の向きで */
export function nextSort(cur: string, key: string, first: Dir = 'asc'): string {
  const [k, d] = parseSort(cur)
  return k === key ? `${key}:${d === 'asc' ? 'desc' : 'asc'}` : `${key}:${first}`
}
export function ariaSort(cur: string, key: string): 'ascending' | 'descending' | 'none' {
  const [k, d] = parseSort(cur)
  return k !== key ? 'none' : d === 'asc' ? 'ascending' : 'descending'
}
/** 並べる（元の配列は変えない）。値は数値か文字列（文字列は日本語の順） */
export function sortBy<T>(list: T[], cur: string, val: (x: T, key: string) => number | string | null | undefined): T[] {
  const [k, d] = parseSort(cur), m = d === 'asc' ? 1 : -1
  return [...list].sort((a, b) => {
    const x = val(a, k), y = val(b, k)
    if (x == null && y == null) return 0
    if (x == null) return 1
    if (y == null) return -1
    return (typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), 'ja')) * m
  })
}
