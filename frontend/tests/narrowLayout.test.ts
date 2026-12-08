import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p: string) => p.startsWith('../')
  ? readFileSync(new URL(p, import.meta.url), 'utf8')
  : readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '')

test('狭い画面の横スクロール部品は端の合図と現在項目の自動表示を持つ', () => {
  const composable = read('composables/horizontalScroll.ts')
  assert.match(composable, /scrollIntoView/)
  assert.match(composable, /prefers-reduced-motion/)
  assert.match(composable, /scrollWidth/)
  assert.match(tpl('components/StreamerNav.vue'), /gnav-strip[\s\S]*nav-scroll-edge/)
  assert.match(tpl('components/SettingsTabs.vue'), /acct-nav-scroll/)
  assert.match(tpl('views/people/PersonDetail.vue'), /pe-tabs-scroll/)
})

test('続きの合図は、メニューの置き場所によらず出せる（display: none で打ち消さない）', () => {
  const css = read('style.css')
  assert.doesNotMatch(css, /\.nav-scroll-edge[^{}]*\{[^}]*display:\s*none/)
  // ページの地の上に載る参加者詳細の切り替えは、カードの色ではなく地の色でぼかす
  assert.match(css, /\.pe-tabs-scroll \.nav-scroll-edge\.left[^{]*\{[^}]*--color-background/)
})

test('履歴のイベント切り替えは検索欄の下の段に置ける', () => {
  const t = tpl('components/account/DrawLog.vue')
  const search = t.indexOf('class="field pe-q"')
  const event = t.indexOf('pe-event-row')
  assert.ok(search >= 0 && event > search)
  assert.match(t, /pe-q-row/)
  assert.match(t, /pe-event-row/)
})

test('スマホの抽選操作は下の固定帯で、下のタブ分の余白を持つ', () => {
  // run.css は style.css の後に読む。sticky の指定に勝たせるため、ここに置く
  const css = read('styles/run.css')
  assert.match(css, /@media \(max-width: 767px\) and \(orientation: portrait\)[\s\S]*\.page\.run \.actionbar[\s\S]*position: fixed/)
  assert.match(css, /tabbar\.ev/)
})

test('特商法の開示と返金の文は改まった表現にそろえる', () => {
  assert.match(read('views/Legal.vue'), /請求があった場合は、遅滞なく開示します/)
  assert.match(readFileSync(new URL('../../backend/app/routers/legal.py', import.meta.url), 'utf8'), /日割りでの返金は行いません。法令で返金が求められる場合を除きます。/)
})
