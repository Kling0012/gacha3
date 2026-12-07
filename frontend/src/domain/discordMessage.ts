// Discord の結果の本文の 1 行目（#384）の見本。置き換えはサーバーの services/discord.py の fill と同じ（対応表 tests/fixtures/discordMessage.json）
export const DEFAULT_TEMPLATE = '#リスナー名# さんのガチャの結果'
export const TEMPLATE_MAX = 1000
export const SAMPLE = { リスナー名: 'みるく', ガチャ名: '夏のガチャ', 連数: '10', pt: '3,000', 景品: 'SSR 限定ボイス\n壁紙 ×2', 受け取りリンク: 'https://example.com/s/abc123' }
export const TOKENS = Object.keys(SAMPLE)

export function fillTemplate(template: string | null, values: Record<string, string>, fallback: string): string {
  const t = (template ?? '').replace(/#(リスナー名|ガチャ名|連数|pt|景品|受け取りリンク)#/g, (_, k: string) => values[k])
  return t.trim() ? t : fallback
}

/** 個人チャンネルに届く形の見本。受け取りリンクを送らない設定ならリンクは空 */
export function previewOf(draft: string, sendLink: boolean): string {
  const values = sendLink ? SAMPLE : { ...SAMPLE, 受け取りリンク: '' }
  return fillTemplate(draft, values, fillTemplate(DEFAULT_TEMPLATE, values, ''))
}
