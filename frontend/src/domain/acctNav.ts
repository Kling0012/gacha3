// アカウントの設定の左のメニュー（docs/design/mock の acctShell、2026-11-28）。
// 「設定」: アカウント・ログインと安全・プラン・招待とチケット・受け取りページのデザイン・配信者欄・Discord 連携。
// 「運営」: サイト管理者だけ。ユーザー・招待・Discord（サイト管理の中のページ）。
// 出し分けはアカウントのメニュー（sharedNav.ts の accountMenu）と同じ: プラン・招待とチケット・デザインは課金のある設置だけ、
// 参加者に切り替えている時は配信者のページ（プラン・招待とチケット・デザイン・配信者欄・Discord）を出さない。
import { adminNav } from './sharedNav.ts'

export interface AcctLink { to: string; label: string; icon: string; match: (path: string) => boolean }

export function acctNav(o: { admin: boolean; billing: boolean; viewer: boolean }): { settings: AcctLink[]; admin: AcctLink[] } {
  const streamer = !o.viewer
  const paid = o.billing && streamer
  const settings: (AcctLink | false)[] = [
    { to: '/settings/account', label: 'アカウント', icon: 'user', match: (p) => p === '/settings/account' },
    { to: '/settings/login', label: 'ログインと安全', icon: 'shield', match: (p) => p === '/settings/login' },
    paid && { to: '/plan', label: 'プラン', icon: 'card', match: (p) => p === '/plan' },
    paid && { to: '/settings/invite', label: '招待とチケット', icon: 'gift', match: (p) => p === '/settings/invite' },
    paid && { to: '/design', label: '受け取りページのデザイン', icon: 'image', match: (p) => p === '/design' },
    streamer && { to: '/settings/profile', label: '配信者欄', icon: 'pageUser', match: (p) => p === '/settings/profile' },
    streamer && { to: '/discord', label: 'Discord 連携', icon: 'mail', match: (p) => p === '/discord' || p === '/discord/callback' },
  ]
  return {
    settings: settings.filter((x): x is AcctLink => !!x),
    admin: o.admin ? adminNav.map(({ to, label, icon, match }) => ({ to, label, icon, match })) : [],
  }
}
