// #545: 受け取りページの「抽選した記録」の読み込みに失敗すると「まだ抽選していません。」と出て、開き直しても読み直さない
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const src = readFileSync(new URL('../src/views/Receive.vue', import.meta.url), 'utf8')
const fn = (name: string) => {
  const i = src.indexOf(`function ${name}(`)
  assert.ok(i >= 0, `${name} が無い`)
  return src.slice(i, src.indexOf('\n}\n', i))
}

test('読み込みに失敗しても記録を空にしない（「まだ抽選していません。」を出さない）で、エラーの文を持つ', () => {
  const load = fn('loadHist')
  assert.doesNotMatch(load, /hist\.value = \[\]/)
  assert.match(load, /catch \(e\) \{ histErr\.value = e instanceof ApiError \? e\.message : '記録を読み込めませんでした' \}/)
  assert.match(load, /histErr\.value = ''/) // 読み直す前に前のエラーを消す
})

test('開き直すと、まだ読めていなければ読み直す（失敗の後も記録は null のまま）', () => {
  const open = fn('openHist')
  assert.match(open, /if \(!\(e\.target as HTMLDetailsElement\)\.open \|\| hist\.value\) return/)
  assert.match(open, /loadHist\(\)/)
})

test('エラーの文はほかのエラーと同じ形で出し、「もう一度読み込む」で読み直せる。「まだ抽選していません。」より先に出す', () => {
  const fold = src.slice(src.indexOf('<details v-if="total" class="card rcv-fold hist"'), src.indexOf('</details>', src.indexOf('rcv-fold hist')))
  assert.match(fold, /<template v-if="histErr">\s*<p class="err" role="alert"><Icon name="alert" size="sm" \/>\{\{ histErr \}\}<\/p>\s*<button class="btn quiet" type="button" @click="loadHist\(\)">もう一度読み込む<\/button>\s*<\/template>\s*<div v-else-if="!hist" class="sk sk-row"/)
  assert.ok(fold.indexOf('histErr') < fold.indexOf('まだ抽選していません。'))
})

test('別のリンクを開き直したらエラーの文も消す', () => {
  assert.match(src, /info\.value = page\.value = hist\.value = null\n {2}histErr\.value = ''/)
})
