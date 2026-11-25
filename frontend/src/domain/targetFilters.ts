// 参加者の絞り込み（#276）: pt の残高がある人・リアグ（在庫を数える景品）が当たった人。選んだ物は覚える
export interface TargetFilters { pt: boolean; real: boolean }
const KEY = 'gacha3-targets-filter'
type Store = { getItem(k: string): string | null; setItem(k: string, v: string): void }
export function loadFilters(s: Store): TargetFilters {
  try { const v = JSON.parse(s.getItem(KEY) ?? '{}'); return { pt: v.pt === true, real: v.real === true } } catch { return { pt: false, real: false } }
}
export function saveFilters(s: Store, f: TargetFilters) { s.setItem(KEY, JSON.stringify({ pt: f.pt, real: f.real })) }
export const activeCount = (f: TargetFilters) => Number(f.pt) + Number(f.real)

type T = { listener_id?: number | null; stock_prize_count?: number }
/** 絞り込む。何も選ばなければ同じ配列の並びのまま。balanceOf は人（listener）の pt の残高 */
export function filterTargets<X extends T>(list: X[], f: TargetFilters, balanceOf: (listenerId: number) => number): X[] {
  if (!f.pt && !f.real) return list
  return list.filter((t) => (!f.pt || (t.listener_id != null && balanceOf(t.listener_id) > 0)) && (!f.real || (t.stock_prize_count ?? 0) > 0))
}
