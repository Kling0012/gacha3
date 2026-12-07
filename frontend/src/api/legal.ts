// 特定商取引法に基づく表記の口（#378）。BILLING_ENABLED で値が揃った設置だけ 200。404 の設置では表記もリンクも出さない。
import { ApiError } from './types.ts'
import { authFetch } from './authFetch.ts'

export type Tokushoho = {
  seller_name: string; representative: string; address: string; phone: string; address_disclose_on_request: boolean
  email: string; hours: string
  prices: { tier: number; price: number; price_label: string }[]
  payment_method: string; payment_timing: string; delivery_timing: string
  cancellation: string; refund: string; plan_change: string; environment: string
}

export async function tokushoho(): Promise<Tokushoho> {
  let r: Response
  try { r = await authFetch('/api/legal/tokushoho', { credentials: 'same-origin' }) } catch { throw new ApiError(0, '通信できませんでした') }
  if (!r.ok) {
    let d: unknown = null
    try { d = ((await r.json()) as { detail?: unknown }).detail } catch { /* 本文なし */ }
    throw new ApiError(r.status, typeof d === 'string' ? d : '処理できませんでした')
  }
  return (await r.json()) as Tokushoho
}
