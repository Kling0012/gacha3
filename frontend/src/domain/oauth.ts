// 外部ログインから戻った時の理由（/login?oauth=…・/security?oauth=…）の文言（2026-11-24）
export const OAUTH_MESSAGE: Record<string, string> = {
  exists: 'このメールアドレスのアカウントがあります。ログインしてからセキュリティのページで連携してください',
  expired: '確認の期限が切れました。もう一度お試しください',
  cancelled: 'ログインを取り消しました',
  failed: '外部サービスでログインできませんでした。もう一度お試しください',
  x_paused: 'X ログインは一時的に利用できません。ほかの方法でログインしてください',
  need_login: 'ログインしてから連携してください',
  linked: '連携しました',
  taken: 'この外部アカウントはほかのアカウントに連携されています',
}
export const oauthMessage = (q: unknown) => (typeof q === 'string' ? OAUTH_MESSAGE[q] ?? '' : '')
