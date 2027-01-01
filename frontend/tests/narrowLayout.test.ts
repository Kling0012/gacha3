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
  assert.match(tpl('components/SettingsTabs.vue'), /acct-nav-scroll/)
  assert.match(tpl('views/people/PersonDetail.vue'), /pe-tabs-scroll/)
})

test('狭い画面の共通メニューは下の帯を出さず上のバーのメニューボタンから開く', () => {
  const nav = read('components/StreamerNav.vue')
  const t = tpl('components/StreamerNav.vue')
  assert.doesNotMatch(t, /gnav-strip/)
  assert.match(t, /class="gnav-menu"/)
  assert.match(t, /class="btn quiet gnav-menu-btn"/)
  assert.match(t, /class="menu gnav-pop"/)
  assert.match(nav, /Escape/)
  assert.match(nav, /watch\(\(\) => route\.fullPath/)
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

test('項目の中身が後から広がっても、今の項目を横に寄せ直す（参加者詳細の件数が後から届く時）', async () => {
  // DOM の無い node で、ResizeObserver と要素を最小の形で用意する。今の項目は 4 つ目で、件数が届いて右端が 20px 外に出た
  let fire = () => {}
  const observed: unknown[] = []
  class RO { constructor(cb: () => void) { fire = cb } observe(t: unknown) { observed.push(t) } disconnect() { observed.length = 0 } }
  class El {
    children: El[] = []
    scrollLeft = 0
    clientWidth = 300
    scrollWidth = 620
    box = () => ({ left: 0, right: 300, width: 300 })
    addEventListener() {}
    removeEventListener() {}
    querySelector() { return this.children[3] ?? null }
    scrollIntoView() {}
    getBoundingClientRect() { return this.box() }
  }
  Object.assign(globalThis, { ResizeObserver: RO, HTMLElement: El, matchMedia: () => ({ matches: false }) })
  const { useHorizontalScroll } = await import('../src/composables/horizontalScroll.ts')
  const warn = console.warn
  console.warn = () => {}
  const { setEl } = useHorizontalScroll()
  console.warn = warn
  const strip = new El()
  strip.children = [new El(), new El(), new El(), new El()]
  const current = strip.children[3]
  let grown = false
  current.box = () => { const width = grown ? 100 : 80, left = 520 - strip.scrollLeft; return { left, right: left + width, width } }
  setEl(strip as unknown as HTMLElement)
  strip.scrollLeft = 300
  fire()
  // 人が左端まで送った後に、大きさの変わらない知らせが来ても（手で送っただけでも来る）動かさない
  strip.scrollLeft = 0
  fire()
  assert.equal(strip.scrollLeft, 0, '手で送った位置は動かさない')
  // 件数が届いて今の項目が広がると、横に寄せ直す
  strip.scrollLeft = 300
  grown = true
  fire()
  assert.ok(observed.includes(current), '項目の大きさも見張る')
  assert.ok(current.box().right <= strip.box().right, `今の項目の右端 ${current.box().right} が見える範囲 ${strip.box().right} に入る`)
})
