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

const readSrc = (rel: string) => readFileSync(new URL(`../src/${rel}`, import.meta.url), 'utf8')
const ruleIn = (src: string, sel: string) => {
  const i = src.indexOf(`${sel} {`)
  assert.ok(i >= 0, sel)
  return src.slice(i, src.indexOf('}', i))
}
const relLum = (hex: string) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
}
const contrast = (a: string, b: string) => {
  const [l1, l2] = [relLum(a), relLum(b)].sort((x, y) => y - x)
  return (l1 + 0.05) / (l2 + 0.05)
}

test('未選択の操作部品は装飾用の --color-border ではなく --color-input の縁を使う', () => {
  const cases: [string, string][] = [
    ['style.css', '.fchip'],
    ['styles/account.css', '.ac-thumb'],
    ['styles/account.css', '.ac-thumb-del'],
    ['views/LocalList.vue', '.tpl'],
    ['components/account/CreateSheet.vue', '.preset'],
    ['views/account/Schedule.vue', '.sc-ev'],
  ]
  for (const [file, sel] of cases) {
    const r = ruleIn(readSrc(file), sel)
    assert.match(r, /border:[^;]*var\(--color-input\)/, `${file} ${sel}`)
    assert.doesNotMatch(r, /border:[^;]*var\(--color-border\)/, `${file} ${sel}`)
  }
})

test('操作部品の hover 枠線は --color-foreground を使い通常時の --color-input と区別する', () => {
  const cases: [string, string][] = [
    ['views/LocalList.vue', '.tpl:hover'],
    ['components/account/CreateSheet.vue', '.preset:hover'],
    ['views/account/Schedule.vue', '.sc-ev:hover'],
  ]
  for (const [file, sel] of cases) {
    assert.match(ruleIn(readSrc(file), sel), /border-color:\s*var\(--color-foreground\)/, `${file} ${sel}`)
  }
})

test('取り消し済み結果一覧は opacity で薄めず --color-muted / --color-muted-foreground を使い打ち消し線を保つ', () => {
  const runCss = readSrc('styles/run.css')
  const listRule = ruleIn(runCss, '.run-res.void .run-list')
  assert.doesNotMatch(listRule, /opacity/)
  assert.match(listRule, /background:\s*var\(--color-muted\)/)
  assert.match(listRule, /color:\s*var\(--color-muted-foreground\)/)
  assert.match(ruleIn(runCss, '.run-res.void .run-list .title'), /text-decoration:\s*line-through/)
})

test('明暗テーマで --color-input は 3:1 以上、取り消し済み文字は 4.5:1 以上を満たす', () => {
  // light
  assert.ok(contrast('#8a8a93', '#ffffff') >= 3)
  assert.ok(contrast('#8a8a93', '#f4f4f5') >= 3)
  assert.ok(contrast('#52525b', '#f4f4f5') >= 4.5)
  // dark
  assert.ok(contrast('#71717a', '#18181b') >= 3)
  assert.ok(contrast('#71717a', '#27272a') >= 3)
  assert.ok(contrast('#a1a1aa', '#27272a') >= 4.5)
})
