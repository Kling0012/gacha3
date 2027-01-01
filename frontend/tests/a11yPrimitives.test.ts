// 共通のオーバーレイ・メニュー・トースト・イベント切り替えのアクセシビリティ要件（WCAG 2.2 SC 2.4.3 / 4.1.2 / 3.2.2 / 2.2.1）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')

test('AccountMenu: disclosure パターンに揃え、focusout とルート遷移で閉じる', () => {
  const s = read('components/AccountMenu.vue')
  assert.doesNotMatch(s, /aria-haspopup="true"/)
  assert.doesNotMatch(s, /role="group"/)
  assert.match(s, /:aria-expanded="open"/)
  assert.match(s, /:aria-controls="menuId"/)
  assert.match(s, /@focusout="onFocusOut"/)
  assert.match(s, /!root\.value\.contains\(e\.relatedTarget as Node \| null\)/)
  assert.match(s, /watch\(\(\) => route\.fullPath/)
})

test('EventSelect: 自動遷移する select をやめ、開閉ボタンと RouterLink の一覧にする', () => {
  const s = read('components/EventSelect.vue')
  assert.doesNotMatch(s, /<select\b/)
  assert.match(s, /:aria-expanded="open"/)
  assert.match(s, /:aria-controls="popId"/)
  assert.match(s, /<RouterLink[^>]*:to="`\/p\/\$\{p\.id\}`"/)
  assert.match(s, /<RouterLink[^>]*to="\/p"/)
  assert.match(s, /@focusout="onFocusOut"/)
  assert.match(s, /e\.key === 'Escape'/)
  assert.match(s, /e\.stopPropagation\(\)/)
  assert.match(s, /watch\(\(\) => route\.fullPath/)
})

test('EventTabs と CreateSheet はルート遷移時にシートを同期的に閉じる', () => {
  assert.match(read('components/EventTabs.vue'), /s\.close\(\{ immediate: true \}\)/)
  assert.match(read('components/account/CreateSheet.vue'), /sh\.close\(\{ immediate: true \}\)/)
})

test('Toaster: 本文を aria-hidden にせず aria-describedby で結び、閉じるボタンと Escape 終了を備える', () => {
  const s = read('components/Toaster.vue')
  assert.doesNotMatch(s, /class="tx"[^>]*aria-hidden="true"|aria-hidden="true"[^>]*class="tx"/)
  assert.match(s, /:id="`toast-tx-\$\{t\.id\}`"[^>]*class="tx"/)
  assert.match(s, /class="toast-btn"[^>]*:aria-describedby="`toast-tx-\$\{t\.id\}`"/)
  assert.match(s, /class="toast-close"[^>]*aria-label="閉じる"/)
  assert.match(s, /role="status"[^>]*aria-live="polite"/)
  assert.match(s, /@keydown\.esc\.stop=/)
  assert.match(s, /e\.key !== 'Escape'/)

  const css = read('style.css')
  const closeRule = css.slice(css.indexOf('\n.toast-close {'), css.indexOf('}', css.indexOf('\n.toast-close {')))
  assert.match(closeRule, /min-width: 44px/)
  assert.match(closeRule, /min-height: 44px/)
})
