// プロジェクトの設定の Discord の 1 行（利用者 2026-11-22 09:21「Bot 導入してない人にはそもそも出ない」）。
// サイトに Bot が無い（enabled=false）・読めないときは何も出さない（null）。
import type { DiscordState } from '../api/types.ts'
export function discordRow(st: DiscordState | null): { val: string; linked: boolean } | null {
  if (!st?.enabled) return null
  return st.guild ? { val: st.guild.name || 'つないだサーバー', linked: true } : { val: 'つないでいない', linked: false }
}
