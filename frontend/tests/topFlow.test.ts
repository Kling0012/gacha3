// トップの図解（ファイルを置く → 抽選する → 当たった人が受け取る）。モック（docs/design/mock の viewTop）に合わせる。
// 見本画像や小さな補足文で説明せず、図だけで伝わる形にする（2026-12-04）。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8')
const top = read('../src/views/Top.vue')
const flow = top.match(/<figure class="flow"[\s\S]*?<\/figure>/)?.[0] ?? ''

test('トップの図解: 3 段のラベルが順に並ぶ', () => {
  assert.deepEqual([...flow.matchAll(/class="flow-t">([^<]+)</g)].map((m) => m[1]), ['ファイルを置く', '抽選する', '当たった人が受け取る'])
  assert.equal([...flow.matchAll(/class="flow-ar"/g)].length, 2)
  assert.equal([...flow.matchAll(/class="flow-step/g)].length, 3)
})

test('トップの図解: 受け取る段は 1 人ごとの専用ページを 3 つ並べる', () => {
  assert.match(flow, /class="flow-step flow-main"[\s\S]*?class="flow-each"><Icon v-for="n in 3"[^>]*name="pageUser"/)
  assert.match(read('../src/components/Icon.vue'), /\n  pageUser: 'M/)
})

test('トップの図解: 読み上げから外し、操作できる物を置かない', () => {
  assert.match(flow, /aria-hidden="true"/)
  assert.doesNotMatch(flow, /<(a|button|input|select|textarea|summary)\b/)
})

test('トップの図解: 見本画像と小さな補足文は使わない', () => {
  assert.doesNotMatch(top, /run-in/)
  assert.doesNotMatch(flow, /flow-cap|class="small/)
})

test('トップの図解: 押せる物に見せない（枠・角丸・影・背景なし）', () => {
  const css = read('../src/styles/public.css')
  const rules = [...css.matchAll(/\n\.pub \.flow[^{]*\{([^}]*)\}/g)].map((m) => m[1]).join('\n')
  assert.match(rules, /display: grid/)
  assert.doesNotMatch(rules, /border|background|box-shadow/)
})
