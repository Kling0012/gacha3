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
  assert.match(rule('styles/public.css', '.pub-top .wrap > .logo, .pub-top .wrap > .btn'), /min-width: 44px/)
  assert.match(rule('components/AccountMenu.vue', '.acct-btn'), /min-width: 44px/)
})

test('受け取りページの目次は縦のスマホでも 44px 未満にしない', () => {
  assert.doesNotMatch(read('views/Receive.vue'), /\.toc-a \{[^}]*min-height: (?:[0-3]?\d|4[0-3])px/)
})

test('表のチェックボックス用共通ユーティリティ .hit-cell は --tap（48px）四方以上', () => {
  const r = rule('style.css', '.hit-cell')
  assert.match(r, /display: inline-flex/)
  assert.match(r, /align-items: center/)
  assert.match(r, /justify-content: center/)
  assert.match(r, /min-width: var\(--tap\)/)
  assert.match(r, /min-height: var\(--tap\)/)
})

test('Discord 設定のカテゴリ表のチェックボックスはすべて <label class="hit-cell"> で包む', () => {
  const vue = read('views/account/DiscordSettings.vue')
  const tbody = vue.slice(vue.indexOf('<table class="ac-cats">'), vue.indexOf('</table>'))
  const inputs = tbody.match(/<input[^>]+type="checkbox"[^>]*>/g) ?? []
  assert.equal(inputs.length, 3)
  const wrapped = tbody.match(/<label class="hit-cell"><input[^>]+type="checkbox"[^>]*><\/label>/g) ?? []
  assert.equal(wrapped.length, 3)
})

test('TermsBox と FilesTab の独立リンクは .linkish を使う（.linkish.inline は文中リンクのみ）', () => {
  const terms = read('components/TermsBox.vue')
  assert.match(terms, /<RouterLink class="linkish[^"]*" to="\/terms"/)
  const files = read('components/account/FilesTab.vue')
  assert.match(files, /<a v-if="isUrl\(f\.text_content\)" class="linkish"/)
  assert.match(files, /\.linkish\.inline \{ min-height: 0; display: inline; \}/)
})

test('ダッシュボードの最近の抽選 .ev-who は --tap（48px）の高さで、コピーボタンと入れ子にしない', () => {
  const vue = read('views/project/Dashboard.vue')
  const r = rule('views/project/Dashboard.vue', '.ev-who')
  assert.match(r, /display: inline-flex/)
  assert.match(r, /align-items: center/)
  assert.match(r, /min-height: var\(--tap\)/)
  assert.match(vue, /<RouterLink[^>]*class="ev-who"[^>]*>[^<]*<\/RouterLink>/)
})

test('ガチャ実行のテストモードスイッチは <label class="run-switch"> で行ごと 48px、aria-describedby="trial-h" を維持', () => {
  for (const f of ['views/account/SetRun.vue', 'views/GachaRun.vue']) {
    const vue = read(f)
    assert.match(vue, /<label class="run-switch"><input id="trial-sw"[^>]*role="switch"[^>]*aria-describedby="trial-h"[^>]*><span class="run-switch-t">テストモード<\/span><\/label>/)
    assert.match(vue, /<p id="trial-h" class="hint">/)
  }
  const r = rule('styles/run.css', '.run-switch')
  assert.match(r, /min-height: var\(--tap\)/)
})

test('サムネイル削除ボタン .ac-thumb-del は見た目 28px のまま 44x44px の ::before 当たり判定を持ち、隣と重ならない余白を取る', () => {
  const del = rule('styles/account.css', '.ac-thumb-del')
  assert.match(del, /width: 28px/)
  assert.match(del, /height: 28px/)
  const hit = rule('styles/account.css', '.ac-thumb-del::before')
  assert.match(hit, /width: 44px/)
  assert.match(hit, /height: 44px/)
  assert.match(rule('styles/account.css', '.ac-thumbs'), /gap: var\(--space-6\)/)
})

test('表の中のボタンはタッチ端末（pointer: coarse）で 44px 以上にする', () => {
  const css = read('style.css')
  assert.match(css, /@media \(pointer: coarse\) \{\s*\.tbl \.btn \{ min-height: 44px; \}\s*\.tbl \.btn\.icon \{ width: 44px; \}\s*\}/)
})
