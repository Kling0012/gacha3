// プランの価値に気づく場面の 1 行の案内（#380）。出すかどうかと文をここに集める。中身は domain/plan.ts の比較表に合わせる。
import type { CardDesign, MyPlan } from '../api/paid.ts'
import { PLAN_QUOTA_BYTES, bytesLabel } from './plan.ts'

export type HintKind = 'storage' | 'discord' | 'card' | 'ads'

/** 使用量が枠の 80% 以上。今の枠より大きくなる次のプランを出す（サイト管理で広げた枠が上回るプランは出さない） */
export function storageHint(billing: boolean, plan: Pick<MyPlan, 'tier' | 'quota_bytes'> | null, used: number): string | null {
  const quota = plan?.quota_bytes
  if (!billing || !plan || !quota || used < quota * 0.8) return null
  const next = ([300, 500] as const).find((t) => t > plan.tier && PLAN_QUOTA_BYTES[t] > quota)
  return next ? `${next} 円のプランで容量を ${bytesLabel(PLAN_QUOTA_BYTES[next])} に増やせます` : null
}

/** 3 つ目の有効化を断られた時（呼ぶ側が判断）。無料の人だけ */
export const discordHint = (billing: boolean, plan: Pick<MyPlan, 'tier'> | null) =>
  billing && plan?.tier === 0 ? '300 円のプランで Discord 連携サーバーを 3 件に増やせます' : null

/** カードにロゴが入る人（無料・300 円）。can_upload_design はサーバーの設定を読めた時だけある */
export const cardHint = (billing: boolean, d: Pick<CardDesign, 'can_upload_design' | 'watermark_show'> | null) =>
  billing && d?.can_upload_design === false && d.watermark_show ? '500 円のプランでウォーターマークの変更と非表示ができます' : null

/** adsOn: 広告の配信元を設定した設置か。pageAds: 開いている受け取りページに広告の枠が出ているか */
export const adsHint = (billing: boolean, adsOn: boolean, plan: Pick<MyPlan, 'ads_hidden'> | null, pageAds: boolean) =>
  billing && adsOn && pageAds && plan?.ads_hidden === false ? '300 円のプランで受け取りページの広告を非表示にできます' : null

// ---- 閉じた案内は種類ごとにこの端末で覚え、30 日は出さない
type Store = Pick<Storage, 'getItem' | 'setItem'>
const HIDE_MS = 30 * 24 * 60 * 60 * 1000
const key = (k: HintKind) => `gacha3-hint-${k}`
export const closeHint = (k: HintKind, store: Store, now = Date.now()) => store.setItem(key(k), String(now))
export const hintClosed = (k: HintKind, store: Store, now = Date.now()) => now - Number(store.getItem(key(k)) ?? -Infinity) < HIDE_MS

// ---- 受け取りページは参加者も開くので、配信者が自分の画面の「受け取りページを表示」などから開いた物だけをプレビューとして覚える。
// 同じ端末で別のアカウントに入り直しても出ないように、開いた人の id と組にする
const PREVIEW_KEY = 'gacha3-own-preview'
const previewOf = (userId: number, path: string) => `${userId}:${path}`
export function markPreview(url: string | null | undefined, userId: number | undefined, store: Store) {
  if (url && userId != null) store.setItem(PREVIEW_KEY, previewOf(userId, new URL(url, 'http://local').pathname))
}
export const ownPreview = (userId: number | undefined, path: string, store: Store) => userId != null && store.getItem(PREVIEW_KEY) === previewOf(userId, path)
