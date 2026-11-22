// プロジェクトに入る前のメニュー（2026-11-22 利用者「この画面に共通を置かない、前の画面もサイドのリストの形に揃える」）:
// プロジェクト一覧・リスナー・景品ファイル・Discord。プロジェクトの中のメニューには出さない。
// Discord は Bot の無いサイトでも出す（中身が準備中、利用者 2026-11-22 18:08）。
// サイト管理は super_admin にだけ、同じリストの一番下に出す（利用者 2026-11-22 19:08「サイト管理の画面も合わせよう」）。

export interface NavItem { to: string; label: string; icon: string; match: (path: string) => boolean }
export function sharedNav(admin = false): NavItem[] {
  return [
    { to: '/p', label: 'プロジェクト一覧', icon: 'box', match: (p) => p === '/p' },
    { to: '/listeners', label: 'メンバー', icon: 'users', match: (p) => p === '/listeners' || p.startsWith('/listeners/') },
    { to: '/files', label: '景品ファイル', icon: 'folder', match: (p) => p === '/files' },
    { to: '/discord', label: 'Discord', icon: 'mail', match: (p) => p === '/discord' || p === '/discord/callback' },
    ...(admin ? [{ to: '/admin', label: 'サイト管理', icon: 'settings', match: (p: string) => p === '/admin' }] : []),
  ]
}
/** 下のタブを出す、入る前の画面の一番上のページ（スマホの下のタブは最初の 4 つ。サイト管理はアカウントのメニューから） */
export const sharedTop = ['/p', '/listeners', '/files', '/discord', '/admin']
