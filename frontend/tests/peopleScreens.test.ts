// 参加者・履歴の画面を新しいデザインのモック（docs/design/mock の members・member・history、2026-11-28）に合わせる。
// 道具（検索・絞り込み・並べ替え）は 1 人目から同じ形で出す。pt は「付与」でなく「記録」と呼ぶ（利用者 2026-11-28「PT付与じゃなくて記録に変える」）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')
const FILES = ['views/people/People.vue']

test('people.css: モックの刻み（--s1〜・--r-*）を使わず、ほかのグループとぶつからないよう pe- を付ける', () => {
  const css = read('styles/people.css')
  assert.doesNotMatch(css, /var\(--s\d+\)|var\(--r-(sm|md|lg)\)/)
  assert.doesNotMatch(css, /#[0-9a-f]{3,6}\b/i)
  const sels = [...css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/(^|[\s,{}])\.([a-z][\w-]*)/g)].map((m) => m[2])
  const own = new Set(['card', 'fchip', 'field', 'btn', 'num', 'grow', 'ok', 'hot', 'bad', 'plus', 'off', 'three'])
  assert.deepEqual([...new Set(sels.filter((s) => !s.startsWith('pe-') && !own.has(s)))], [])
})

test('pt は「付与」と書かない', () => {
  for (const f of FILES) assert.ok(!read(f).includes('付与'), f)
})

test('参加者: 見出しは .ph、追加のカードと名簿のカード。検索・並べ替え・参加したイベントは数にかかわらず出す', () => {
  const t = tpl('views/people/People.vue')
  assert.match(t, /<header class="ph">[\s\S]*?<h1>参加者<\/h1>[\s\S]*?class="ph-lead"/)
  assert.ok(t.indexOf('参加者を追加') < t.indexOf('id="ml-h"'))
  const bar = t.match(/<div class="toolbar"[^>]*>[\s\S]*?<\/div>/)?.[0] ?? ''
  assert.ok(bar, '絞り込みの帯がある')
  assert.ok(!/<div class="toolbar"[^>]*v-if/.test(t), '帯は数で隠さない')
  for (const w of ['名前で検索', '並べ替え', '参加したイベント']) assert.ok(bar.includes(w), w)
  assert.ok(t.includes('pt をまとめて記録'), 'まとめて記録は残す')
  assert.ok(read('views/people/People.vue').includes('api.ptBulk('))
})
