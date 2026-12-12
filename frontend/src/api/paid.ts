// 有料化・招待コード・メール確認の口（2026-11-24）。Api の型（モックと共通）とは別に置く。
// どれも BILLING_ENABLED の設置だけで使う。features() が billing: false なら呼ばない。
import { ApiError } from './types.ts'
import { authFetch } from './authFetch.ts'

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, credentials: 'same-origin', headers: {} }
  if (body instanceof FormData) init.body = body
  else if (body !== undefined) { init.body = JSON.stringify(body); (init.headers as Record<string, string>)['Content-Type'] = 'application/json' }
  let r: Response
  try { r = await authFetch(path, init) } catch { throw new ApiError(0, '通信できませんでした') }
  if (!r.ok) {
    let d: unknown = null
    try { d = ((await r.json()) as { detail?: unknown }).detail } catch { /* 本文なし */ }
    throw new ApiError(r.status, typeof d === 'string' ? d : '処理できませんでした')
  }
  if (r.status === 204) return undefined as T // 本文なし（削除など）
  return (await r.json()) as T
}

export type Features = {
  billing: boolean; checkout: boolean; passkey: boolean
  oauth: { google: boolean; discord: boolean; x: boolean }; x_login_paused: boolean; invite_code_max_uses: number
  /** 特定商取引法に基づく表記が出せる設置（#378）。値が揃っていない設置では false でリンクを出さない */
  tokushoho?: boolean
}
export type MyPlan = {
  billing: boolean; tier: 0 | 300 | 500; ends_at: string | null; quota_bytes: number | null; discord_slots: number | null
  can_theme: boolean; can_upload_design: boolean; can_pick_tags: boolean; ads_hidden: boolean
}
export type InviteCode = { code: string; link: string; used: number; max_uses: number; received: boolean; received_status: string | null; email_verified: boolean }
export type Ticket = { id: number; granted_at: string | null; used_at: string | null }

export type Passkey = { id: number; name: string | null; created_at: string | null; last_used_at: string | null }
export type Security = { has_password: boolean; password_disabled: boolean; passkeys: Passkey[] }

export type Identity = { provider: 'google' | 'discord' | 'x'; email: string | null; removable: boolean }

export type BillingSub = { tier: 0 | 300 | 500; status: string | null; current_period_end: string | null; cancel_at_period_end: boolean; pending_tier: number | null }

export type DesignImage = { id: number; url: string; width: number | null; height: number | null }
export type ThemeState = { default: import('../domain/theme.ts').ThemeTokens | null; projects: Record<string, import('../domain/theme.ts').ThemeTokens>; can_theme: boolean }

export type CardDesign = { template: 'ribbon' | 'knight' | 'ticket'; ratio: 'wide' | 'tall' | 'square'; dense: 'A' | 'B' | 'C' | 'D'
  watermark_show: boolean; watermark_text: string | null; image_id: number | null; image_url: string | null; use_theme: boolean; tags: string[]
  /** 週間予定の画像（#392）の縦横・ロゴ・自分の画像。image_url は読むだけ */
  sched_ratio: 'wide' | 'tall' | 'square'; sched_watermark_show: boolean; sched_image_id: number | null; sched_image_url: string | null
  tier?: number; can_upload_design?: boolean; can_pick_tags?: boolean; tag_presets?: string[] }

export const paid = {
  cardDesign: () => call<CardDesign>('GET', '/api/card-design'),
  saveCardDesign: (d: Partial<CardDesign>) => call<CardDesign>('PUT', '/api/card-design', d),
  shareCardPage: (png: Blob, title: string) => { const d = new FormData(); d.append('file', new File([png], 'card.png', { type: 'image/png' })); return call<{ id: string; url: string }>('POST', `/api/shared-cards?title=${encodeURIComponent(title)}`, d) },
  theme: () => call<ThemeState>('GET', '/api/theme'),
  saveTheme: (tokens: import('../domain/theme.ts').ThemeTokens | null, project_id?: number) => call<ThemeState>('PUT', '/api/theme', { tokens, project_id: project_id ?? null }),
  designImages: () => call<{ items: DesignImage[]; max: number }>('GET', '/api/design-images'),
  uploadDesignImage: (f: File) => { const d = new FormData(); d.append('file', f); return call<DesignImage>('POST', '/api/design-images', d) },
  deleteDesignImage: (id: number) => call<void>('DELETE', `/api/design-images/${id}`),
  indexDesign: () => call<{ link_id: number | null; theme: import('../domain/theme.ts').PageTheme }>('GET', '/api/me/index-design'),
  setIndexDesign: (link_id: number | null) => call<{ link_id: number | null; theme: import('../domain/theme.ts').PageTheme }>('PUT', '/api/me/index-design', { link_id }),
  subscription: () => call<BillingSub>('GET', '/api/billing/subscription'),
  checkout: (tier: 300 | 500) => call<{ url?: string; changed?: boolean; subscription?: BillingSub }>('POST', '/api/billing/checkout', { tier }),
  portal: () => call<{ url: string }>('POST', '/api/billing/portal'),
  setMode: (mode: 'streamer' | 'viewer') => call<{ mode: string }>('PUT', '/api/me/mode', { mode }),
  // 設定のアカウント（2026-11-25）。課金の有無に関係なく使う
  setUsername: (username: string) => call<{ username: string }>('PUT', '/api/me/username', { username }),
  oauthPendingEmail: (pending: string, email: string) => call<{ pending: string }>('POST', '/api/auth/oauth/pending/email', { pending, email }),
  oauthPendingVerify: (pending: string, code: string, agree_terms = false) => call<{ user: import('./types.ts').AuthUser; next?: string; granted?: number[] }>('POST', '/api/auth/oauth/pending/verify', { pending, code, agree_terms }),
  // 外部ログインから同意せずに戻った人のアカウント作成（#306）
  oauthPendingTerms: (pending: string) => call<{ user: import('./types.ts').AuthUser; next: string }>('POST', '/api/auth/oauth/pending/terms', { pending, agree_terms: true }),
  identities: () => call<{ items: Identity[]; providers: Record<string, boolean> }>('GET', '/api/auth/identities'),
  unlinkIdentity: (p: string) => call<{ items: Identity[]; providers: Record<string, boolean> }>('DELETE', `/api/auth/identities/${p}`),
  security: () => call<Security>('GET', '/api/auth/passkeys'),
  passkeyRegOptions: () => call<{ state: string; options: unknown }>('POST', '/api/auth/passkey/register/options'),
  passkeyRegVerify: (state: string, credential: unknown) => call<Security & { ask_disable_password: boolean }>('POST', '/api/auth/passkey/register/verify', { state, credential }),
  renamePasskey: (id: number, name: string) => call<Security>('PATCH', `/api/auth/passkeys/${id}`, { name }),
  deletePasskey: (id: number) => call<Security>('DELETE', `/api/auth/passkeys/${id}`),
  disablePassword: () => call<Security>('DELETE', '/api/auth/password'),
  enablePassword: () => call<Security>('POST', '/api/auth/password/enable'),
  passkeyLoginOptions: () => call<{ state: string; options: unknown }>('POST', '/api/auth/passkey/login/options'),
  passkeyLoginVerify: (state: string, credential: unknown) => call<{ user: import('./types.ts').AuthUser }>('POST', '/api/auth/passkey/login/verify', { state, credential }),
  setGuildEnabled: (gid: string, enabled: boolean) => call<import('./types.ts').DiscordState>('PUT', `/api/discord/guilds/${encodeURIComponent(gid)}`, { enabled }),
  features: () => call<Features>('GET', '/api/features'),
  plan: () => call<MyPlan>('GET', '/api/me/plan'),
  inviteCode: () => call<InviteCode>('GET', '/api/me/invite-code'),
  regenerateCode: () => call<InviteCode>('POST', '/api/me/invite-code/regenerate'),
  applyCode: (code: string) => call<{ status: string; granted: number[]; email_verified: boolean }>('POST', '/api/me/invite-code', { code }),
  tickets: () => call<{ tickets: Ticket[]; unused: number; days: number }>('GET', '/api/me/tickets'),
  useTicket: (id?: number) => call<{ used: boolean; mode?: 'entitlement' | 'extend_subscription'; ends_at?: string }>('POST', '/api/me/tickets/use', id ? { id } : {}),
  sendVerify: () => call<{ verified: boolean; sent: boolean }>('POST', '/api/auth/verify-email/send'),
  verify: (code: string) => call<{ verified: boolean; granted: number[] }>('POST', '/api/auth/verify-email', { code }),
}
