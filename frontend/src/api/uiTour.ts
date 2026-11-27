// 画面の上の案内（初回ガイド）の進み具合をアカウントに保存する口（#350）。
// 読むのは /api/auth/me の user.ui_tour、書くのは丸ごと置き換え。
import { ApiError } from './types.ts'
import type { UiTour } from './types.ts'
import { authFetch } from './authFetch.ts'

export async function saveUiTour(t: UiTour): Promise<UiTour> {
  let r: Response
  try {
    r = await authFetch('/api/auth/me/ui-tour', { method: 'PATCH', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(t) })
  } catch { throw new ApiError(0, '通信できませんでした') }
  if (!r.ok) throw new ApiError(r.status, '案内の記録を保存できませんでした')
  return ((await r.json()) as { ui_tour: UiTour }).ui_tour
}
