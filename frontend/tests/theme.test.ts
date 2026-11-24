import { test } from 'node:test'
import assert from 'node:assert/strict'
import { onColor, themeStyle } from '../src/domain/theme.ts'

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
