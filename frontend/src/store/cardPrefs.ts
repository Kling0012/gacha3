// カードの設定（2026-11-24 段 8）。選んだ値は覚える: ログインした有料化の設置はサーバー（card_designs）、それ以外はこの端末。
import { paid, type CardDesign } from '../api/paid.ts'
import { DEFAULT_CARD, type CardOpts } from '../domain/card.ts'
import { features } from './features.ts'
import { user } from './session.ts'

const KEY = 'gacha3-card'
export const LOCAL_DEFAULT: CardDesign = { template: 'ribbon', ratio: 'wide', dense: 'A', watermark_show: true, watermark_text: null, image_id: null, image_url: null, use_theme: true, tags: ['ガチャボックス'] }

export function localPrefs(): CardDesign {
  try { return { ...LOCAL_DEFAULT, ...JSON.parse(localStorage.getItem(KEY) || '{}'), watermark_show: true, watermark_text: null, image_id: null, image_url: null } } catch { return { ...LOCAL_DEFAULT } }
}
export function saveLocal(d: Partial<CardDesign>) {
  const { template, ratio, dense } = { ...localPrefs(), ...d }
  localStorage.setItem(KEY, JSON.stringify({ template, ratio, dense }))
}

export async function loadPrefs(): Promise<CardDesign> {
  if (user.value && features.value.billing) {
    try { return await paid.cardDesign() } catch { /* 端末の値 */ }
  }
  return localPrefs()
}

function loadImage(url: string): Promise<HTMLImageElement | null> {
  return new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = url })
}

/** 描く時の設定（デザインのメインの色・自分の画像を含む） */
export async function cardOptions(d?: CardDesign): Promise<Partial<CardOpts> & { tags: string[] }> {
  const p = d ?? await loadPrefs()
  let accent: string | null = null
  if (p.use_theme && user.value && features.value.billing) {
    try { const t = await paid.theme(); accent = t.can_theme ? t.default?.accent ?? null : null } catch { /* 標準の色 */ }
  }
  const image = p.image_url ? await loadImage(p.image_url) : null
  return { ...DEFAULT_CARD, template: p.template, ratio: p.ratio, dense: p.dense, accent, image, watermark: { show: p.watermark_show, text: p.watermark_text }, tags: p.tags }
}

