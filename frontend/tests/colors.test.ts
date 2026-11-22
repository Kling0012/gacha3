import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

// D17: 地は白と薄いグレー・文字は墨。ローズは主ボタン・今いる場所・NEW・フォーカスの輪だけ
const css = readFileSync(new URL('../src/style.css', import.meta.url), 'utf8')
const rule = (sel: string) => { const i = css.indexOf(`${sel} {`); assert.ok(i >= 0, sel); return css.slice(i, css.indexOf('}', i)) }
test('地と文字は無彩色', () => {
  assert.match(css, /--color-background: #fafafa;/)
  assert.match(css, /--color-foreground: #18181b;/)
  assert.match(css, /--color-border: #e4e4e7;/)
})
test('ローズを使うのは主ボタンと今いる場所だけ（リンク・静かなボタン・チェックは墨）', () => {
  for (const sel of ['a', '.btn.quiet']) assert.doesNotMatch(rule(sel), /--color-primary/)
  assert.doesNotMatch(rule('input[type="checkbox"], input[type="radio"]'), /--color-primary/)
  assert.match(rule('.btn.primary'), /--color-primary/)
  assert.match(rule('.tabbar a[aria-current="page"]'), /--color-primary-text/)
})
