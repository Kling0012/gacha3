// プランと招待コード（2026-11-24 設計案 v13）。画面の文言と、コードの形をここに集める。

export type Tier = 0 | 300 | 500

export type PlanRow = { tier: Tier; name: string; price: string; items: string[] }

const GB = 1024 ** 3
/** プランごとの合計の容量（2026-11-28 利用者「無料 1GB・300 で 3GB・500 で 5GB」）。
 * backend/app/config.py の DEFAULT_STORAGE_QUOTA_BYTES・PLAN_QUOTA_BYTES_300・_500 と同じにする（tests/plan.test.ts が照らし合わせる） */
export const PLAN_QUOTA_BYTES: Record<Tier, number> = { 0: 1 * GB, 300: 3 * GB, 500: 5 * GB }

export const PLANS: PlanRow[] = [
  { tier: 0, name: '無料', price: '0 円', items: [`容量 ${bytesLabel(PLAN_QUOTA_BYTES[0])}`, 'Discord 連携サーバー 2 件', 'カードはウォーターマーク入り'] },
  { tier: 300, name: '300 円プラン', price: '月額 300 円', items: [`容量 ${bytesLabel(PLAN_QUOTA_BYTES[300])}`, '受け取りページの広告非表示', 'Discord 連携サーバー 3 件', '受け取りページのデザイン設定'] },
  { tier: 500, name: '500 円プラン', price: '月額 500 円', items: ['300 円プランの全機能', `容量 ${bytesLabel(PLAN_QUOTA_BYTES[500])}`, 'Discord 連携サーバー 5 件', 'カード画像のアップロード', 'ウォーターマークの変更と非表示', 'ハッシュタグの設定'] },
]

export const INVITE_RESULT: Record<string, string> = {
  ok: '招待コードを登録しました',
  not_found: '招待コードが見つかりません',
  self: 'ご自身の招待コードは登録できません',
  already: '招待コードは登録済みです',
  revoked: 'この招待コードは再発行により無効になりました',
  full: 'この招待コードは使用できる人数の上限に達しました',
}

/** 招待の決まり（2026-11-24 16:27〜16:41 利用者）。backend/app/config.py の INVITE_CODE_MAX_USES・INVITE_TICKET_DAYS と同じ（tests/plan.test.ts） */
export const INVITE_MAX_USES = 20
export const TICKET_DAYS = 14

/** アカウント作成の直後に出す 1 行。招待コードを入れなかった人には招待特典の話を出さない */
export function signupInviteToast(status: string | null, verified: boolean): { text: string; action: string | null } | null {
  if (status == null) return null
  const msg = INVITE_RESULT[status] ?? '招待コードを登録できませんでした'
  if (status !== 'ok') return { text: `${msg}。プランのページから再度入力できます`, action: '入力する' }
  return verified ? { text: '招待コードを登録しました', action: null } : { text: '招待コードを登録しました。メールアドレスの確認後にチケットを付与します', action: '確認する' }
}

/** チケットを使用した後の 1 行。500 円プランのお申し込み中は次回の請求日が後ろへ移る */
export function ticketUsedMessage(r: { mode?: string; ends_at?: string }, days: number): string {
  if (r.mode === 'extend_subscription') return `次回の請求日を ${days} 日後に変更しました`
  const until = r.ends_at ? new Date(r.ends_at).toLocaleDateString('ja-JP') : ''
  return until ? `500 円プランを ${until} まで有効にしました` : `500 円プランを ${days} 日間有効にしました`
}

/** 招待コードを使用できる人数に達したか。達したらコピーの操作を止める */
export function inviteFull(i: { used: number; max_uses: number } | null): boolean {
  return !!i && i.used >= i.max_uses
}

/** 外部ログインの作成でその場で付いたチケット（/plan?granted=id）。「今すぐ使用」を 1 回出す */
export function grantedFromQuery(q: unknown): number | null {
  const n = typeof q === 'string' && /^\d+$/.test(q) ? Number(q) : NaN
  return Number.isSafeInteger(n) && n > 0 ? n : null
}

const ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'

/** 入力の正規化: 大文字・小文字、ハイフン・空白を区別しない */
export function normalizeCode(raw: string): string {
  return (raw || '').replace(/[\s\-‐－ー]/g, '').toUpperCase()
}

/** 送る前の形の確認（8 文字・使える文字だけ） */
export function looksLikeCode(raw: string): boolean {
  const c = normalizeCode(raw)
  return c.length === 8 && [...c].every((ch) => ALPHABET.includes(ch))
}

export function bytesLabel(n: number | null): string {
  if (n == null) return '無制限'
  if (n >= 1024 ** 3) return `${+(n / 1024 ** 3).toFixed(1)}GB`
  return `${Math.round(n / 1024 ** 2)}MB`
}
