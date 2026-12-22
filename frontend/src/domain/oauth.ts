// 外部ログインから戻った時の理由（/login?oauth=…・/security?oauth=…）の文言（2026-11-24）
export const OAUTH_MESSAGE: Record<string, string> = {
  exists: 'このメールアドレスのアカウントがあります。ログインしてから設定で連携してください',
  expired: '確認の期限が切れました。もう一度お試しください',
  cancelled: 'ログインを取り消しました',
  failed: '外部サービスでログインできませんでした。もう一度お試しください',
  x_paused: 'X ログインは一時的に利用できません。ほかの方法でログインしてください',
  closed: '現在、新規登録は受け付けていません',
  need_login: 'ログインしてから連携してください',
  linked: '連携しました',
  taken: 'この外部アカウントはほかのアカウントに連携されています',
}
export const oauthMessage = (q: unknown) => (typeof q === 'string' ? OAUTH_MESSAGE[q] ?? '' : '')

// メールアドレスの登録（/signup/email）に来た理由の文言。提供元でメールの確認が済んでいない人も来る（#425）
export function pendingEmailNote(why: unknown) {
  return why === 'unverified'
    ? 'ログインに使ったサービスでメールアドレスの確認が済んでいません。確認コードを送るメールアドレスを入力してください。'
    : 'X からメールアドレスを受け取れませんでした。確認コードを送るメールアドレスを入力してください。'
}

export const TERMS_REQUIRED = '利用規約とプライバシーポリシーに同意してください'

// 外部ログインの開始の URL（#306）。作成のページで同意した時だけ agree_terms を付ける（同意の無い作成は backend が止める）
export function oauthStartHref(p: string, o: { mode?: 'login' | 'link'; invite?: string; next?: string; agreed?: boolean } = {}) {
  const q = new URLSearchParams()
  if (o.mode === 'link') q.set('mode', 'link')
  if (o.invite) q.set('invite', o.invite)
  if (o.next) q.set('next', o.next)
  if (o.agreed && o.mode !== 'link') q.set('agree_terms', 'true')
  const s = q.toString()
  return `/api/auth/oauth/${p}/start${s ? '?' + s : ''}`
}
