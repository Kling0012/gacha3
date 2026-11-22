// プロジェクト一覧を探す・容量の使用量（設計案の引き継ぎ表で「戻す」の 2 つ）
import { searchNames } from './names.ts'
// 空なら全部、言葉があれば名前で探す（空白・全角半角・大文字小文字は無視）
export function filterProjects<T extends { name: string }>(items: T[], q: string): T[] {
  return q.trim() ? searchNames(items, q) : items
}
// 使った量と上限から帯の割合（上限が無ければ null）
export function usagePct(used: number | null, quota: number | null): number | null {
  if (!quota) return null
  return Math.min(100, Math.round(((used ?? 0) / quota) * 100))
}
