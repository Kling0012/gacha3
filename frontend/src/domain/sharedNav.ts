// 共通の組のメニュー（配信者の持ち物）: リスナー・景品ファイル・Discord（2026-11-22）。
// Discord はサイトに Bot があるときだけ（利用者 2026-11-22 09:21「Bot 導入してない人にはそもそも出ない」）。
import type { DiscordState } from '../api/types.ts'
import { discordRow } from './discordRow.ts'

export interface NavItem { to: string; label: string; icon: string; match: (path: string) => boolean }
export function sharedNav(st: DiscordState | null): NavItem[] {
  return [
    { to: '/listeners', label: 'リスナー', icon: 'users', match: (p) => p === '/listeners' || p.startsWith('/listeners/') },
    { to: '/files', label: '景品ファイル', icon: 'folder', match: (p) => p === '/files' },
    ...(discordRow(st) ? [{ to: '/discord', label: 'Discord', icon: 'mail', match: (p: string) => p === '/discord' || p === '/discord/callback' }] : []),
  ]
}
