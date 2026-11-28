// #272: 回す画面は横長の画面で 2 列（左に入力、右に結果）。アカウントと端末の両方の回す画面に効くこと
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const SRC = fileURLToPath(new URL('../src/', import.meta.url))
const read = (p: string) => readFileSync(SRC + p, 'utf8')

for (const f of ['views/account/SetRun.vue', 'views/GachaRun.vue']) {
  test(`${f}: 入力と結果を 2 列の枠に分ける`, () => {
    const t = read(f).match(/<template>([\s\S]*)<\/template>/)![1]
    assert.match(t, /<main[^>]*class="page run has-action"/)
    const cols = t.indexOf('class="run-cols"'), inn = t.indexOf('class="run-in"'), out = t.indexOf('class="run-out"')
    assert.ok(cols > 0 && cols < inn && inn < out, '入力の列の後に結果の列')
    assert.ok(t.indexOf('id="draw-form"') > inn && t.indexOf('id="draw-form"') < out, '入力は左の列')
    assert.ok(t.indexOf('class="result section"') > out, '結果は右の列')
    assert.ok(t.indexOf('class="actionbar"') > out, '下の帯は列の外')
  })
}

test('style.css: 幅 1024px 以上とスマホ横で 2 列、下の帯は 1 行', () => {
  const css = read('style.css')
  const m = css.match(/@media \(min-width: 1024px\), \(orientation: landscape\) and \(max-height: 499px\) \{([\s\S]*?)\n\}/)
  assert.ok(m, '横長の画面の条件')
  assert.match(m![1], /\.run-cols \{[^}]*grid-template-columns/)
  assert.match(m![1], /\.run \.actionbar > \.inner > \.btn\.big \{[^}]*grid-column: 2/)
  assert.match(m![1], /\.run \.result > \.share \{[^}]*order/)
  // 縦長の画面では枠が無いのと同じ（今の並びのまま）
  assert.match(css, /\.run-in, \.run-out \{ display: contents; \}/)
})
