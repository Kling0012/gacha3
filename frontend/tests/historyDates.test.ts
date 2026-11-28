// 履歴の期間の 2 つの日付の欄は、320px 幅の画面でも横にはみ出さない（#319）。
// 日付の欄は中身の幅が大きいので、並べる入れ物も欄も最小幅を 0 にして縮ませる。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const src = readFileSync(new URL('../src/components/account/DrawLog.vue', import.meta.url), 'utf8')
const css = src.slice(src.indexOf('<style'))

test('期間の日付を並べる入れ物は縮める', () => {
  assert.match(css, /\.pe-dates \{[^}]*display: flex;[^}]*min-width: 0;/)
})
test('日付の欄は等分で縮む', () => {
  assert.match(css, /\.pe-dates input \{[^}]*flex: 1 1 0;[^}]*min-width: 0;/)
})
