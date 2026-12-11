// カードの設定（2026-11-24 段 8）。選んだ値は覚える: ログインした有料化の設置はサーバー（card_designs）、それ以外はこの端末。
import { paid, type CardDesign } from '../api/paid.ts'
import { DEFAULT_CARD, type CardOpts } from '../domain/card.ts'
import { schedulePut } from '../domain/scheduleCard.ts'
import { features, featuresLoaded } from './features.ts'
import { user } from './session.ts'

const KEY = 'gacha3-card'
export const LOCAL_DEFAULT: CardDesign = { template: 'ribbon', ratio: 'wide', dense: 'A', watermark_show: true, watermark_text: null, image_id: null, image_url: null, use_theme: true, tags: ['ガチャボックス'],
  sched_ratio: 'wide', sched_watermark_show: true, sched_image_id: null, sched_image_url: null }

export function localPrefs(): CardDesign {
  try { return { ...LOCAL_DEFAULT, ...JSON.parse(localStorage.getItem(KEY) || '{}'), watermark_show: true, watermark_text: null, image_id: null, image_url: null,
    sched_watermark_show: true, sched_image_id: null, sched_image_url: null } } catch { return { ...LOCAL_DEFAULT } }
}
export function saveLocal(d: Partial<CardDesign>) {
  const { template, ratio, dense, sched_ratio } = { ...localPrefs(), ...d }
  localStorage.setItem(KEY, JSON.stringify({ template, ratio, dense, sched_ratio }))
}

export async function loadPrefs(): Promise<CardDesign> {
  await featuresLoaded
  if (user.value && features.value.billing) {
    try { return await paid.cardDesign() } catch { /* 端末の値 */ }
  }
  return localPrefs()
}

/** 週間予定の画像で選んだ形を覚える（#392）。端末が覚えるのは縦横だけ（ロゴと画像は 500 円のプランの人のサーバーの設定） */
export async function saveSchedulePrefs(d: CardDesign) {
  saveLocal({ sched_ratio: d.sched_ratio })
  if (user.value && features.value.billing) await paid.saveCardDesign(schedulePut(d))
}

export function loadImage(url: string): Promise<HTMLImageElement | null> {
  return new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = url })
}

/** 描く時の設定（デザインのメインの色・自分の画像を含む） */
export async function cardOptions(d?: CardDesign): Promise<Partial<CardOpts> & { tags: string[] }> {
  await featuresLoaded
  const p = d ?? await loadPrefs()
  let accent: string | null = null
  if (p.use_theme && user.value && features.value.billing) {
    try { const t = await paid.theme(); accent = t.can_theme ? t.default?.accent ?? null : null } catch { /* 標準の色 */ }
  }
  const image = p.image_url ? await loadImage(p.image_url) : null
  return { ...DEFAULT_CARD, template: p.template, ratio: p.ratio, dense: p.dense, accent, image, watermark: { show: p.watermark_show, text: p.watermark_text }, tags: p.tags }
}

