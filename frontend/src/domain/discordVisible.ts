// チャンネルを選ぶときに表示するカテゴリ（2026-11-22 利用者「チャンネルを表示するカテゴリも絞れるように」）
import type { DiscordChannel } from '../api/types.ts'

export const NO_CATEGORY = 'none'
/** visible が null なら全部。今の送り先のチャンネルは隠れたカテゴリにあっても出す */
export function visibleChannels(chans: DiscordChannel[], visible: string[] | null | undefined, current?: string | null): DiscordChannel[] {
  if (!visible) return chans
  const set = new Set(visible)
  return chans.filter((c) => c.id === current || set.has(c.parent_id ?? NO_CATEGORY))
}
/** 画面のチェック（全部 ON）を保存する値に: 全部なら null（今まで通り） */
export function toVisible(checked: string[], all: string[]): string[] | null {
  return all.every((k) => checked.includes(k)) ? null : all.filter((k) => checked.includes(k))
}
