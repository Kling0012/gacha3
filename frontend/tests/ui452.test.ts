// #452: 公開の画面で、前の読み込みの失敗や古い応答を残さない（Dashboard.vue と同じ連番で捨てる）。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const src = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')

test('#452 探す: 始めに前の失敗を消し、古い応答（成功も失敗も）を捨てる', () => {
  const v = src('views/Explore.vue')
  assert.match(v, /let seq = 0/)
  const load = v.slice(v.indexOf('async function load()'), v.indexOf('onMounted(load)'))
  assert.ok(load.indexOf('loadErr.value = null') < load.indexOf('const my = ++seq'), '前の失敗を先に消す')
  assert.match(load, /if \(my === seq\) items\.value = /)
  assert.match(load, /catch \(e\) \{ if \(my === seq\) loadErr\.value = e \}/)
})

test('#452 公開イベント: ガチャを変えたら同じ watcher で 1 ページ目に戻し、古い応答を捨てる', () => {
  const v = src('views/PublicProject.vue')
  assert.doesNotMatch(v, /watch\(setId,/)
  const hist = v.slice(v.indexOf('watch([() => props.id, setId, pageNo]'))
  assert.ok(hist.length > 0, '抽選の記録の watcher が無い')
  assert.match(hist, /set !== old\[1\] && page !== 1\) \{ pageNo\.value = 1; return \}/)
  assert.match(hist, /const my = \+\+histSeq/)
  assert.match(hist, /if \(my === histSeq\) hist\.value = v/)
  const page = v.slice(v.indexOf('watch(() => props.id'), v.indexOf('watch([() => props.id, setId, pageNo]'))
  assert.match(page, /const my = \+\+pageSeq/)
  assert.match(page, /if \(my === pageSeq\)/)
})

test('#452 ウォッチ: 待つ間に画面を離れたら繋がない。古い check は state を変えない', () => {
  const v = src('views/Watch.vue')
  assert.match(v, /let gen = 0/)
  assert.match(v, /if \(my !== gen\) return/)
  assert.match(v, /onBeforeUnmount\(\(\) => \{ gen\+\+; close\(\) \}\)/)
  assert.match(v, /check\(my\)/)
})
