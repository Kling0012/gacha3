// ダッシュボードの「対応が必要」（2026-11-27 利用者「すぐ見るべき所・やるべきことが分かるように」）。
// 今ある数字だけから作る。0 件の物は出さない。並びは急ぐ順: ガチャが無い → 在庫切れ → 未開封 → 下書き
import type { Dashboard } from '../api/index.ts'

export type Todo = { key: string; label: string; count: string; action: string; to: string; icon: string }

export function dashTodos(pid: number, d: Pick<Dashboard, 'sets' | 'unopened' | 'out_of_stock'>): Todo[] {
  const out: Todo[] = []
  const active = d.sets.active ?? 0, draft = d.sets.draft ?? 0
  if (!active && !draft) out.push({ key: 'none', label: '回せるガチャがない', count: '', action: 'ガチャを作成', to: `/p/${pid}/sets`, icon: 'box' })
  if (d.out_of_stock > 0) out.push({ key: 'stock', label: '在庫切れの景品', count: `${d.out_of_stock} 件`, action: '在庫を確認', to: '/files', icon: 'alert' })
  if (d.unopened > 0) out.push({ key: 'unopened', label: '受け取りページが未開封の参加者', count: `${d.unopened} 人`, action: 'リンクを送る', to: `/p/${pid}/targets`, icon: 'link' })
  if (draft > 0) out.push({ key: 'draft', label: '下書きのガチャ', count: `${draft} 件`, action: '設定を確認', to: `/p/${pid}/sets`, icon: 'box' })
  return out
}
