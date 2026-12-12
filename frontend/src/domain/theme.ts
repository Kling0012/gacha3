// 受け取りページとカードのデザインの値（2026-11-24 段 8・9）。この 1 か所が形の正（カードも同じ値を読む）。
// 鍵: accent・background・card・text（#rrggbb）、font（system|rounded|serif|mincho）、preset（none|dots|stripe|gradient）、bg_image_id。
export type ThemeTokens = { accent?: string; background?: string; card?: string; text?: string; font?: 'system' | 'rounded' | 'serif' | 'mincho'; preset?: 'none' | 'dots' | 'stripe' | 'gradient'; bg_image_id?: number | null }
export type PageTheme = { tokens: ThemeTokens; bg_url: string | null } | null | undefined

export const FONTS: { id: NonNullable<ThemeTokens['font']>; label: string; stack: string }[] = [
  { id: 'system', label: '標準', stack: 'var(--font-sans)' },
  { id: 'rounded', label: '丸ゴシック', stack: '"M PLUS Rounded 1c", "Hiragino Maru Gothic ProN", "Arial Rounded MT Bold", var(--font-sans)' },
  { id: 'serif', label: '明朝', stack: '"Hiragino Mincho ProN", "Yu Mincho", "Noto Serif JP", serif' },
  { id: 'mincho', label: 'クラシック', stack: 'Georgia, "Hiragino Mincho ProN", "Yu Mincho", serif' },
]
export const PRESETS: { id: NonNullable<ThemeTokens['preset']>; label: string }[] = [
  { id: 'none', label: 'なし' }, { id: 'dots', label: 'ドット' }, { id: 'stripe', label: 'ストライプ' }, { id: 'gradient', label: 'グラデーション' },
]
export const DEFAULT_TOKENS: ThemeTokens = { accent: '#e11d48', background: '#fafafa', card: '#ffffff', text: '#18181b', font: 'system', preset: 'none' }

/** 消した背景の画像を、読み込んである配色（全体の既定と各イベント）から外す。サーバーが消した時に外すのと同じく鍵ごと（#499、#615） */
export function withoutBgImage<S extends { default: ThemeTokens | null; projects: Record<string, ThemeTokens> }>(s: S, id: number): S {
  const drop = (x: ThemeTokens): ThemeTokens => {
    if (x.bg_image_id !== id) return x
    const out = { ...x }
    delete out.bg_image_id
    return out
  }
  return { ...s, default: s.default && drop(s.default), projects: Object.fromEntries(Object.entries(s.projects).map(([k, v]) => [k, drop(v)])) }
}

const HEX = /^#[0-9a-f]{6}$/i
/** 文字の色: 背景の明るさで黒か白（WCAG の相対輝度） */
export function onColor(hex: string): string {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  const L = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
  return L > 0.179 ? '#111111' : '#ffffff'
}

/** 2 色を混ぜる（a を w の割合） */
export function mix(a: string, b: string, w: number): string {
  const h = (x: string, i: number) => parseInt(x.slice(i, i + 2), 16)
  return '#' + [1, 3, 5].map((i) => Math.round(h(a, i) * w + h(b, i) * (1 - w)).toString(16).padStart(2, '0')).join('')
}

function presetBg(p: ThemeTokens['preset'], accent: string): string | null {
  if (p === 'dots') return `radial-gradient(${accent}22 1.5px, transparent 1.6px) 0 0 / 18px 18px`
  if (p === 'stripe') return `repeating-linear-gradient(135deg, ${accent}14 0 12px, transparent 12px 24px)`
  if (p === 'gradient') return `linear-gradient(160deg, ${accent}26, transparent 60%)`
  return null
}

/** ページの要素に当てる style（CSS 変数）。デザインが無ければ空＝標準の見た目 */
export function themeStyle(th: PageTheme): Record<string, string> {
  if (!th || !th.tokens) return {}
  const t = th.tokens, s: Record<string, string> = {}
  if (t.accent && HEX.test(t.accent)) { s['--color-primary'] = t.accent; s['--color-on-primary'] = onColor(t.accent) }
  if (t.background && HEX.test(t.background)) { s['--color-background'] = t.background; s['background-color'] = t.background }
  if (t.card && HEX.test(t.card)) s['--color-card'] = t.card
  if (t.text && HEX.test(t.text)) {
    s['--color-foreground'] = t.text; s.color = t.text
    // 薄い文字・枠も文字色から作る（暗い表示の色が明るいデザインの上に残らないように）
    const under = (t.card && HEX.test(t.card) ? t.card : t.background && HEX.test(t.background) ? t.background : null)
    if (under) { s['--color-muted-foreground'] = mix(t.text, under, 0.72); s['--color-border'] = mix(t.text, under, 0.16); s['--color-input'] = mix(t.text, under, 0.4); s['--color-muted'] = mix(t.text, under, 0.06) }
  }
  const f = FONTS.find((x) => x.id === t.font)
  if (f && f.id !== 'system') s['font-family'] = f.stack
  const layers = [th.bg_url ? `url("${th.bg_url}") center / cover no-repeat` : null, presetBg(t.preset, t.accent && HEX.test(t.accent) ? t.accent : '#e11d48')].filter(Boolean)
  if (layers.length) { s.background = layers.join(', '); if (t.background) s['background-color'] = t.background }
  return s
}
