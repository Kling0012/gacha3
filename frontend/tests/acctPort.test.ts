// アカウントの設定・イベントの設定・ダッシュボードを新しいデザインのモックに移した形（PR #366、2026-11-28）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const src = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')

test('ダッシュボード: 見出しの下に配信者、最近の抽選の行に受け取りリンクのコピー', () => {
  const v = src('views/project/Dashboard.vue')
  assert.match(v, /配信者: \{\{ user\.username \}\}/)
  assert.match(v, /さんの受け取りリンクをコピー/)
  assert.match(v, /api\.listTargets\(pid\)/)
})

test('ダッシュボード: モックに無い「対応が必要」「くわしい数字」も残す', () => {
  const v = src('views/project/Dashboard.vue')
  assert.match(v, />対応が必要</)
  assert.match(v, />くわしい数字</)
})

test('イベントの設定: イベント名に必須の印、アカウント全体の設定はデザイン・Discord 連携・プラン', () => {
  const v = src('views/project/ProjectSection.vue')
  assert.match(v, /イベント名<span class="ev-req">必須<\/span>/)
  const card = v.slice(v.indexOf('アカウント全体の設定'), v.indexOf('イベントを終了'))
  assert.deepEqual([...card.matchAll(/to="(\/\w+)"/g)].map((m) => m[1]), ['/design', '/discord', '/plan'])
  assert.match(card, /v-if="features\.billing"><RouterLink class="item" to="\/design"/)
})

test('アカウント: ユーザー名は必須の印と、入力欄の上の補足', () => {
  const v = src('views/account/AccountSettings.vue')
  assert.match(v, /ユーザー名<span class="ac-req">必須<\/span><\/label>\s*<p id="name-hint"[^>]*>[^<]+<\/p>\s*<input id="ac-name"/)
})

test('招待とチケット: 課金の無い設置は API を呼ばずに利用不可を出す', () => {
  const t = src('components/account/tickets.ts')
  assert.ok(t.indexOf('if (!features.value.billing) return') < t.indexOf('paid.inviteCode()'))
  const v = src('views/account/Invite.vue')
  assert.match(v, /off\.value = !features\.value\.billing/)
  assert.match(v, /招待とチケットは利用不可/)
})
