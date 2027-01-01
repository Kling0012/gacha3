// アクセシビリティ（ランドマーク・見出し順）の回帰テスト:
// - PubShell は任意の #aside スロットを <main id="main"> の直前の兄弟として配置する
// - Guide は PubShell を使い、目次 <nav class="side"> を #aside に置いて <main> 内に header/nav/footer を入れ子にしない
// - StreamerNav の左の列は <h2> を置かず、イベント名を <p id="side-event-name" class="side-proj-name"> として <aside> に aria-labelledby で紐づける
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const SRC = fileURLToPath(new URL('../src/', import.meta.url))
const read = (p: string) => readFileSync(SRC + p, 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')

test('PubShell は #aside スロットを <main id="main" tabindex="-1"> の前の兄弟として出す', () => {
  const s = tpl('components/PubShell.vue')
  assert.match(s, /<slot name="aside" \/>\s*<main id="main" tabindex="-1"/)
  assert.match(s, /v-if="\$slots\.aside"/)
  assert.match(s, /<main v-else id="main" tabindex="-1"/)
})

test('Guide は PubShell を使い、目次を #aside に入れて自前の header と footer を持たない', () => {
  const g = tpl('views/Guide.vue')
  assert.match(g, /<PubShell\b/)
  assert.match(g, /<template #aside>[\s\S]*?<nav ref="bar" class="side"[^>]*aria-label="目次"[\s\S]*?<\/nav>\s*<\/template>/)
  assert.doesNotMatch(g, /<header\b/)
  assert.doesNotMatch(g, /<footer\b/)
  assert.doesNotMatch(g, /<main\b/)
  // .pub-top の高さを sticky と offset() に反映する
  const raw = read('views/Guide.vue')
  assert.match(raw, /\.pub-top/)
  assert.match(raw, /top:\s*calc\(var\(--top-h\)/)
})

test('StreamerNav の左の列は見出し要素を使わず、イベント名を aria-labelledby で <aside> に紐づける', () => {
  const s = tpl('components/StreamerNav.vue')
  const aside = s.match(/<aside\b[\s\S]*?<\/aside>/)?.[0] ?? ''
  assert.ok(aside, '<aside> が存在する')
  assert.doesNotMatch(aside, /<h[1-6]\b/, '<aside> 内に見出し要素を置かない')
  assert.match(aside, /<p id="side-event-name" class="side-proj-name" :title="name">\{\{ name \}\}<\/p>/)
  assert.match(aside, /:aria-labelledby="name \? 'side-event-name' : undefined"/)
  assert.match(aside, /:aria-label="name \? undefined : 'イベント'"/)
})

test('style.css は .side-proj-name で元の h2 と同じ書体を保つ', () => {
  const css = read('style.css')
  assert.doesNotMatch(css, /\.side-proj h2\b/)
  assert.match(css, /\.side-proj-name \{[^}]*font-size: var\(--text-lg\);[^}]*font-weight: 700;/)
})
