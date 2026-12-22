// 新しいデザイン（docs/design/mock、2026-11-28）の共通の部品を style.css に置く。画面ごとの移植はこの部品を使う。
// 刻みは今の --space-*・--radius-* だけ（モックの --s1〜・--r-* を 2 つ目の刻みとして持ち込まない）。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const css = readFileSync(new URL('../src/style.css', import.meta.url), 'utf8')
const rule = (sel: string) => {
  const i = css.indexOf(`\n${sel} {`)
  assert.ok(i >= 0, `${sel} がある`)
  return css.slice(i, css.indexOf('}', i))
}
const px = (s: string, prop: string) => Number(s.match(new RegExp(`${prop}: (\\d+)px`))?.[1] ?? NaN)

test('モックの刻み（--s1〜・--r-*）を使わず、今の --space-*・--radius-* で書く', () => {
  assert.doesNotMatch(css, /var\(--s\d+\)/)
  assert.doesNotMatch(css, /var\(--r-(sm|md|lg)\)/)
  assert.doesNotMatch(css, /--s\d+:/)
})

test('枠に使う値（上のバーの高さ・左の列の幅・薄いローズの地）は明暗の両方にある', () => {
  assert.match(css, /--top-h: 56px;/)
  assert.match(css, /--side-w: 248px;/)
  assert.equal(css.match(/--color-primary-soft: #[0-9a-f]{6};/g)?.length, 2)
})

test('共通の部品がそろっている', () => {
  for (const sel of [
    '.topbar', '.topbar-in', '.logo', '.gnav', '.gnav-b', '.gnav-menu', '.gnav-menu-btn', '.gnav-pop', '.top-q', '.evsw', '.acct', '.menu', '.menu-lbl', '.menu-i',
    '.app-body', '.app-body.solo', '.app-body > .side', '.side-proj', '.side-nav ul', '.nav-btn', '.tabbar.ev',
    '.ph', '.ph-t', '.ph-lead', '.ph-acts', '.card', '.card-h', '.card-b', '.card-f', '.toolbar', '.meter', '.meter-bar', '.free-note', '.hint', '.linkish',
  ]) rule(sel)
})

test('上のバーは画面の上に留まり、見出しの帯（移植前の .bar）はその下に留まる', () => {
  assert.match(rule('.topbar'), /position: sticky; top: 0;/)
  assert.match(rule('.app-body .bar'), /top: calc\(var\(--top-h\)/)
  assert.match(rule('.app-body > .side'), /position: sticky; top: calc\(var\(--top-h\)/)
})

test('狭い画面: 1024px 未満は共通のメニューを上のバーのボタンへ・左の列を隠す。イベントの切り替えがある時は 1440px 未満でボタンへ', () => {
  assert.match(css, /@media \(max-width: 1023px\) \{ \.gnav-top \{ display: none; \} \.gnav-menu \{ display: block; \}/)
  assert.match(css, /@media \(max-width: 1023px\) \{ \.app-body \{ grid-template-columns: minmax\(0, 1fr\); \} \.app-body > \.side \{ display: none; \} \}/)
  assert.match(css, /@media \(max-width: 1439px\) \{ \.topbar\.has-ev \.gnav-top \{ display: none; \} \.topbar\.has-ev \.gnav-menu \{ display: block; \} \}/)
  assert.match(css, /@media \(min-width: 1024px\) \{ \.tabbar\.ev \{ display: none; \} \}/)
})

test('押せる物の高さは 44px 以上', () => {
  for (const sel of ['.gnav-b', '.gnav-menu-btn', '.top-q', '.evsw', '.menu-i', '.fchip', '.linkish']) assert.ok(px(rule(sel), 'min-height') >= 44, sel)
  assert.match(rule('.nav-btn'), /min-height: var\(--tap\)/)
  assert.match(rule('.logo'), /min-height: var\(--tap\)/)
})

test('今いる場所は aria-current（"page" とその下の階層の "true" の両方）で色を付ける', () => {
  for (const sel of ['.gnav-b[aria-current]', '.nav-btn[aria-current]', '.tabbar.ev > [aria-current]', '.menu-i[aria-current]']) assert.match(rule(sel), /--color-primary-text/)
})

test('名前がぶつかる物は今の部品を使う: 押して切り替える札は .fchip、メーターは .meter-bar', () => {
  assert.match(css, /\.fchip:has\(input:checked\), \.fchip\[aria-pressed="true"\] \{/)
  assert.match(rule('.meter-bar > i'), /width: var\(--w, 0%\)/)
  // 見出しの帯の .bar・等級の .chip は今のまま
  assert.match(rule('.bar'), /position: sticky;/)
  assert.match(rule('.chip'), /display: inline-flex;/)
})
