// #344: 押せる範囲は 44px 以上。見た目の字の大きさ・行の詰まり方は変えずに、余白で広げる（実寸は画面の確認で測る）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
// 行の頭から始まるその選択子の中身
const rule = (file: string, selector: string) => {
  const s = read(file), at = `\n${s}`.indexOf(`\n${selector} {`)
  assert.ok(at >= 0, `${file} に ${selector}`)
  return s.slice(at, s.indexOf('}', at))
}

test('ガチャ一覧のガチャ名は短い名前でも 44px 四方以上', () => {
  const r = rule('styles/gacha.css', '.gc-name')
  assert.match(r, /min-width: 44px/)
  assert.match(r, /padding-block: 6px; margin-block: -6px/)
})

test('ガチャ設定の畳んだ欄のチェックは行ごと 44px 以上', () => {
  assert.match(rule('styles/gacha.css', '.ge-folds .check'), /min-height: var\(--tap\)/)
})

test('まとめて貼るの見出しは余白で 44px 以上', () => {
  assert.match(rule('components/PasteRows.vue', '.paste > summary'), /padding-block: 10px; margin-block: -10px/)
  // 開いた時は下の欄と重ねない（重ねると、どちらかの下の端・上の端が押せなくなる）
  assert.match(rule('components/PasteRows.vue', '.paste[open] > summary'), /margin-bottom: 0/)
})

test('お知らせのボタンは見た目の高さを変えずに 44px', () => {
  const r = rule('style.css', '.toast-btn')
  assert.match(r, /min-height: 44px/)
  assert.match(r, /margin: -6px;/)
  assert.match(r, /border: 6px solid transparent/)
  assert.match(r, /padding-box/)
  // キーボードの枠は、見える面の 2px 外のまま
  assert.match(rule('style.css', '.toast-btn:focus-visible'), /outline-offset: -4px/)
})

test('上のバーのロゴ・使い方・戻る・アカウントは幅も 44px 以上', () => {
  assert.match(rule('style.css', '.logo'), /min-width: 44px/)
  assert.match(rule('style.css', '.top-q'), /min-width: 44px/)
  // 公開ページの帯は .wrap > * の min-width: 0 より強い選択子で指定する
  assert.match(rule('styles/public.css', '.pub-top .wrap > .logo, .pub-top .wrap > .btn'), /min-width: var\(--tap\)/)
  assert.match(rule('styles/public.css', '.pub-top .wrap > .logo, .pub-top .wrap > .btn'), /justify-content: center/)
  assert.match(rule('components/AccountMenu.vue', '.acct-btn'), /min-width: var\(--tap\)/)
  assert.match(rule('components/AccountMenu.vue', '.acct-btn'), /justify-content: center/)
})

test('受け取りページの目次は縦のスマホでも 44px 未満にしない', () => {
  assert.doesNotMatch(read('views/Receive.vue'), /\.toc-a \{[^}]*min-height: (?:[0-3]?\d|4[0-3])px/)
})
