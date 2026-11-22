// 見せる用の版（pon.klinglab.app）は / と /guide だけ。アプリの画面・API を載せない
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const src = (p: string) => readFileSync(new URL(`../${p}`, import.meta.url), 'utf8')

test('見せる用の版の道は / と /guide とホームへ戻す道だけ', () => {
  const paths = [...src('src/site/router.ts').matchAll(/path: '([^']+)'/g)].map((m) => m[1])
  assert.deepEqual(paths, ['/', '/guide', '/:rest(.*)*'])
  assert.doesNotMatch(src('src/site/main.ts'), /\.\.\/router\.ts|initWorkspace/)
})

test('見せる用の版ではサーバーを呼ばない', () => {
  assert.match(src('src/store/session.ts'), /if \(isSite\) sessionReady\.value = true\s*else \{/)
})
