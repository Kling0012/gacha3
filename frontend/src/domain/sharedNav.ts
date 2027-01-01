// 配信者の画面の枠のメニュー（docs/design/mock の新しいデザイン、2026-11-28）:
// - 上のバーの共通のメニュー: イベント・参加者・ファイル・履歴・配信予定。イベントの中では「イベント」が今いる所になる。
//   全部のイベントのガチャの一覧（モックの「ガチャ」）はサーバーに無いので出さない（#346・#356）。
// - イベントの中のメニュー（PC は左の列、狭い画面は下のタブ 3 つ＋「その他」）。
// - アカウントのメニュー: Discord・サイト管理はここ（前の左のメニューから移した）。
// 今いる所は、そのページなら aria-current="page"、その下の階層のページなら "true"。

export interface NavItem { to: string; label: string; icon: string; match: (path: string) => boolean; /** 下のタブの短い名前 */ tab?: string }
/** サイト管理の中のページ（利用者 2026-11-22 19:13「使いづらいよね」: 1 ページの縦並びをやめて分ける） */
export const adminNav: NavItem[] = [
  { to: '/admin', label: 'ユーザー', icon: 'users', match: (p) => p === '/admin' },
  { to: '/admin/invites', label: '招待', icon: 'mail', match: (p) => p === '/admin/invites' },
  { to: '/admin/discord', label: 'Discord', icon: 'settings', match: (p) => p === '/admin/discord' },
]

/** その項目が今いる所か。項目のページそのものは 'page'、下の階層（ガチャの中身・イベントの中など）は 'true' */
export function navCurrent(i: Pick<NavItem, 'to' | 'match'>, path: string): 'page' | 'true' | undefined {
  if (path === i.to) return 'page'
  return i.match(path) ? 'true' : undefined
}

/** 上のバーの共通のメニュー（すべてのイベントで共通）。参加者に切り替えている時（viewer）は配信予定を出さない */
export function globalNav(viewer = false): NavItem[] {
  const out: NavItem[] = [
    { to: '/p', label: 'イベント', icon: 'box', match: (p) => p === '/p' || /^\/p\/\d+(\/|$)/.test(p) },
    { to: '/listeners', label: '全メンバー', icon: 'users', match: (p) => p === '/listeners' || p.startsWith('/listeners/') },
    { to: '/files', label: 'ファイル', icon: 'folder', match: (p) => p === '/files' },
    // 全部のイベントの履歴。イベントの中の履歴（/p/:pid/history）はイベントの方
    { to: '/history', label: '全履歴', icon: 'history', match: (p) => p === '/history' },
  ]
  if (!viewer) out.push({ to: '/schedule', label: '配信予定', icon: 'calendar', match: (p) => p === '/schedule' })
  return out
}

/** イベントの中のメニュー。ガチャの中身（/g/:sid）はガチャ、その実行（/g/:sid/run）はガチャ実行、参加者の詳しい所（/t/:tid）はイベント参加者 */
export function eventNav(pid: number): NavItem[] {
  const b = `/p/${pid}`
  return [
    { to: b, label: 'ダッシュボード', tab: 'ホーム', icon: 'dash', match: (p) => p === b },
    { to: `${b}/sets`, label: 'ガチャ', icon: 'gift', match: (p) => p === `${b}/sets` || (p.startsWith(`${b}/g/`) && !p.endsWith('/run')) },
    { to: `${b}/run`, label: 'ガチャ実行', icon: 'play', match: (p) => p === `${b}/run` || (p.startsWith(`${b}/g/`) && p.endsWith('/run')) },
    { to: `${b}/targets`, label: 'イベント参加者', icon: 'users', match: (p) => p === `${b}/targets` || p.startsWith(`${b}/t/`) },
    { to: `${b}/history`, label: 'イベント履歴', icon: 'history', match: (p) => p === `${b}/history` },
    { to: `${b}/settings`, label: '設定', icon: 'sliders', match: (p) => p === `${b}/settings` },
  ]
}
/** 狭い画面の下のタブに出す 3 つ（ホーム・ガチャ・ガチャ実行）。残りは「その他」のシートから */
export const EVENT_TABS = 3
export const eventTabs = (pid: number) => eventNav(pid).slice(0, EVENT_TABS)
export const eventMore = (pid: number) => eventNav(pid).slice(EVENT_TABS)

export interface MenuLink { to: string; label: string; icon: string; match: (path: string) => boolean }
/** アカウントのメニューのリンク（メール・参加者への切り替え・ログアウトは画面の側）。
 *  プラン・デザイン・切り替えは課金のある設置だけ（BILLING_ENABLED）。参加者の時は配信者のページを出さない */
export function accountMenu(o: { admin: boolean; billing: boolean; viewer: boolean }): MenuLink[] {
  const streamer = !o.viewer
  const out: (MenuLink | false)[] = [
    { to: '/settings', label: 'アカウントの設定', icon: 'user', match: (p) => p.startsWith('/settings/') && p !== '/settings/profile' },
    o.billing && streamer && { to: '/plan', label: 'プラン', icon: 'card', match: (p) => p === '/plan' },
    o.billing && streamer && { to: '/design', label: 'デザイン', icon: 'image', match: (p) => p === '/design' },
    streamer && { to: '/settings/profile', label: '配信者欄', icon: 'pageUser', match: (p) => p === '/settings/profile' },
    streamer && { to: '/discord', label: 'Discord', icon: 'mail', match: (p) => p === '/discord' || p === '/discord/callback' },
    { to: '/me', label: '受け取った景品', icon: 'gift', match: (p) => p === '/me' },
    o.admin && { to: '/admin', label: '運営の画面', icon: 'shield', match: (p) => p === '/admin' || p.startsWith('/admin/') },
  ]
  return out.filter((x): x is MenuLink => !!x)
}
