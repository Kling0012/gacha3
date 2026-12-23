import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')

test('狭い画面では .gnav-strip .gnav が折り返し、端のぼかしを隠し、下線を各行内に収める', () => {
  const css = read('style.css')
  const narrow = css.match(/@media \(max-width: 639px\) \{\n[\s\S]*?\n\}/)?.[0] ?? ''
  assert.match(narrow, /\.gnav-strip \.gnav \{[^}]*flex-wrap:\s*wrap;[^}]*overflow-x:\s*visible;/)
  assert.match(narrow, /\.gnav-strip \.gnav-b\[aria-current\]::after \{[^}]*bottom:\s*2px;/)
  assert.match(narrow, /\.gnav-strip \.nav-scroll-edge \{[^}]*opacity:\s*0;[^}]*visibility:\s*hidden;/)
})

test('.pe-tabs は横スクロールせず折り返し、.pe-title も省略せずに折り返す', () => {
  const css = read('styles/people.css')
  assert.match(css, /\.pe-tabs \{[^}]*flex-wrap:\s*wrap;[^}]*overflow-x:\s*visible;/)
  assert.doesNotMatch(css, /\.pe-tabs \{[^}]*overflow-x:\s*auto/)
  assert.match(css, /\.pe-title \{[^}]*white-space:\s*normal;[^}]*overflow-wrap:\s*anywhere;/)
  assert.doesNotMatch(css, /\.pe-title \{[^}]*text-overflow:\s*ellipsis/)
})

test('設定のナビゲーションは 1024px 未満で折り返し、端のぼかしを隠す', () => {
  const vue = read('components/SettingsTabs.vue')
  const narrow = vue.match(/@media \(max-width: 1023px\) \{[\s\S]*?\n\}/)?.[0] ?? ''
  assert.match(narrow, /\.acct-nav \{[^}]*top:\s*auto;/)
  assert.match(narrow, /\.acct-nav \.nav-scroll-edge \{[^}]*display:\s*none;/)
  assert.match(narrow, /\.acct-nav-scroll \{[^}]*flex-wrap:\s*wrap;[^}]*overflow-x:\s*visible;/)
  assert.match(narrow, /\.acct-nav ul \{[^}]*flex-wrap:\s*wrap;/)
  assert.doesNotMatch(narrow, /overflow-x:\s*auto/)
})

test('最近の抽選の補足と狭い画面の .item .sub は省略せず折り返す', () => {
  const eventsCss = read('styles/events.css')
  assert.match(eventsCss, /\.ev-draw \.sub\.num \{[^}]*white-space:\s*normal;[^}]*overflow-wrap:\s*anywhere;/)
  const styleCss = read('style.css')
  assert.match(styleCss, /@media \(max-width: 639px\) \{ \.item \.sub:not\(\.txt\) \{[^}]*white-space:\s*normal;[^}]*overflow-wrap:\s*anywhere;/)
})

test('ファイル一覧は 480px 未満で 1 列になり、ファイル名と補足は折り返す', () => {
  const vue = read('components/account/FilesTab.vue')
  assert.match(vue, /\.files \{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\);/)
  assert.match(vue, /@media \(min-width: 480px\) \{ \.files \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \} \}/)
  assert.match(vue, /\.ft-name \{[^}]*white-space:\s*normal;[^}]*overflow-wrap:\s*anywhere;/)
  assert.match(vue, /\.ft-sub \{[^}]*white-space:\s*normal;[^}]*overflow-wrap:\s*anywhere;/)
  assert.doesNotMatch(vue, /\.ft-name \{[^}]*text-overflow:\s*ellipsis/)
  assert.doesNotMatch(vue, /\.ft-sub \{[^}]*text-overflow:\s*ellipsis/)
})
