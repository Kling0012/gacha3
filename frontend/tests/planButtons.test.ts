// プランのカードの「申し込む」は、機能の行数が違ってもカードの下端にそろえる（利用者 2026-11-25 17:26「申し込むの位置を合わせよう」）。
// カードを縦の flex にし、ボタンを含む下の部分を margin-top: auto で押し下げる。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const src = readFileSync(new URL('../src/views/account/Plan.vue', import.meta.url), 'utf8')
const tpl = src.slice(src.indexOf('<template>'), src.indexOf('<style'))
const css = readFileSync(new URL('../src/styles/account.css', import.meta.url), 'utf8')

test('プランのボタンはカードの下の部分に入る', () => {
  const card = tpl.slice(tpl.indexOf('<article v-for="p in PLANS"'), tpl.indexOf('</article>'))
  const foot = card.indexOf('class="plan-foot"')
  assert.ok(foot > 0, '.plan-foot がある')
  assert.ok(card.indexOf('@click="ask(') > foot, '申し込むのボタンは .plan-foot の中')
  assert.ok(card.indexOf('class="items"') < foot, '機能の一覧は .plan-foot より前')
})

test('カードは縦の flex で、下の部分は margin-top: auto', () => {
  assert.match(css, /\.plan \{[^}]*display: flex;[^}]*flex-direction: column;/)
  assert.match(css, /\.plan-foot \{[^}]*margin-top: auto;/)
})
