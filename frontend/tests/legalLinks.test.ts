// 特定商取引法に基づく表記（#378）: リンクの出し分け。features.tokushoho（API が値を返す設置）でだけ
// 公開ページのフッターとプランのページから出す。API が 404 の画面は「見つかりません」の扱い（LoadError）と同じ。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const SRC = new URL('../src/', import.meta.url)
const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')

test('フッターの特定商取引法のリンクは features.tokushoho の設置でだけ出る', () => {
  const t = tpl('components/PubShell.vue')
  assert.match(t, /v-if="features\.tokushoho"[^>]*to="\/legal\/tokushoho"/)
  // 見せる用の版（isSite）は規約の欄ごと出さない（今まで通り）
  const around = t.slice(t.indexOf('<template v-if="!isSite">'), t.indexOf('</template>', t.indexOf('<template v-if="!isSite">')))
  assert.ok(around.includes('features.tokushoho'), 'リンクは !isSite の中')
})

test('プランのページにも同じ条件でリンクを出す', () => {
  const t = tpl('views/account/Plan.vue')
  assert.match(t, /v-if="features\.tokushoho"[^>]*to="\/legal\/tokushoho"/)
})

test('表記の画面は PubShell の doc-grid（規約と同じ系統）。404 の時は LoadError', () => {
  const t = tpl('views/Legal.vue')
  assert.match(t, /<PubShell>/)
  assert.match(t, /class="doc-grid"/)
  assert.match(t, /class="card doc-toc"/)
  assert.match(t, /<LoadError v-else-if="loadErr"/)
})

test('表記を出せない時（読み込み中と 404）も見出しの h1 を出す（axe の page-has-heading-one）', () => {
  const t = tpl('views/Legal.vue')
  const rest = t.slice(t.indexOf('<template v-else>'))
  assert.ok(t.includes('<template v-else>'), '表記の無い時の枝がある')
  assert.match(rest, /<h1>特定商取引法に基づく表記<\/h1>[\s\S]*<LoadError v-else-if="loadErr"/)
})

test('API の口: 404 の時は ApiError、features に tokushoho を持つ', () => {
  const s = read('api/legal.ts')
  assert.match(s, /\/api\/legal\/tokushoho/)
  assert.match(s, /new ApiError\(r\.status/)
  const p = read('api/paid.ts')
  assert.match(p, /tokushoho\?: boolean/)
})
