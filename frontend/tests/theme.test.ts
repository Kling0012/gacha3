import { test } from 'node:test'
import assert from 'node:assert/strict'
import { DEFAULT_TOKENS, onColor, themeStyle } from '../src/domain/theme.ts'

test('デザインが無ければ標準の見た目', () => {
  assert.deepEqual(themeStyle(null), {})
  assert.deepEqual(themeStyle(undefined), {})
})

test('色・文字色・フォント・背景', () => {
  const s = themeStyle({ tokens: { accent: '#ffee00', text: '#222222', font: 'serif', preset: 'dots' }, bg_url: '/api/design-images/3/file' })
  assert.equal(s['--color-primary'], '#ffee00')
  assert.equal(s['--color-on-primary'], '#111111') // 明るい色の上は黒
  assert.equal(onColor('#1e3a8a'), '#ffffff')
  assert.equal(s['--color-foreground'], '#222222')
  assert.match(s['font-family'], /Mincho/)
  assert.match(s.background, /design-images\/3\/file/)
  assert.match(s.background, /radial-gradient/)
})

test('形の違う値は使わない', () => {
  assert.deepEqual(themeStyle({ tokens: { accent: 'red' as string }, bg_url: null }), {})
})

test('薄い文字は文字色とカードの色から', async () => {
  const { mix } = await import('../src/domain/theme.ts')
  const s = themeStyle({ tokens: { text: '#000000', card: '#ffffff' }, bg_url: null })
  assert.equal(s['--color-muted-foreground'], mix('#000000', '#ffffff', 0.72))
  assert.equal(mix('#000000', '#ffffff', 0.5), '#808080')
})

const relLum = (hex: string) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
}
const contrast = (a: string, b: string) => {
  const [l1, l2] = [relLum(a), relLum(b)].sort((x, y) => y - x)
  return (l1 + 0.05) / (l2 + 0.05)
}

test('既定の明暗テーマで --color-input が 0.5 比率かつ 3:1 以上のコントラストを満たす', () => {
  const light = themeStyle({ tokens: DEFAULT_TOKENS, bg_url: null })
  assert.equal(light['--color-input'], '#8c8c8d')
  assert.ok(contrast(light['--color-input'], '#ffffff') >= 3)

  const dark = themeStyle({ tokens: { text: '#f4f4f5', card: '#18181b' }, bg_url: null })
  assert.equal(dark['--color-input'], '#868688')
  assert.ok(contrast(dark['--color-input'], '#18181b') >= 3)
})
