// ガイドの容量の数字が backend の設定と同じか（利用者 2026-11-22「数字はコードから読み、決め打ちで書かない」）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { FILE_MAX_MB, QUOTA_BYTES, QUOTA_LABEL, features, shots } from '../src/domain/guide.ts'
import { chapters, type Block } from '../src/domain/guideDoc.ts'
import { eventNav, eventTabs, globalNav } from '../src/domain/sharedNav.ts'

const cfg = readFileSync(new URL('../../backend/app/config.py', import.meta.url), 'utf8')
const mb = (name: string) => {
  const m = cfg.match(new RegExp(`${name}: int = ([\\d\\s*]+)`))
  assert.ok(m, `${name} が config.py に無い`)
  return m[1].split('*').reduce((a, b) => a * Number(b.trim()), 1) / 1024 / 1024
}

test('1 ファイルの上限は MAX_FILE_SIZE と同じ', () => { assert.equal(FILE_MAX_MB, mb('MAX_FILE_SIZE')) })
test('合計の枠は DEFAULT_STORAGE_QUOTA_BYTES と同じ', () => { assert.equal(QUOTA_BYTES / 1024 / 1024, mb('DEFAULT_STORAGE_QUOTA_BYTES')); assert.equal(QUOTA_LABEL, '1GB') })
test('テキストの景品は容量に数えない', () => {
  const f = readFileSync(new URL('../../backend/app/routers/files.py', import.meta.url), 'utf8')
  assert.match(f, /No storage quota consumed/)
})
test('できることは 配信者・参加者・Discord 対応 の 3 組', () => {
  assert.deepEqual(features.map((s) => s.title), ['配信者', '参加者', 'Discord 対応'])
})
test('文言に口語の「足す・付ける」と括弧の補足を使わない', () => {
  const words = [...features.flatMap((s) => [s.title, ...s.groups.flatMap((g) => [g.title ?? '', ...g.items])]), ...shots.flatMap((s) => [s.alt, s.caption])]
  const tpl = (f: string) => readFileSync(new URL(f, import.meta.url), 'utf8').match(/<template>([\s\S]*)<\/template>/)![1]
  const guide = tpl('../src/views/Guide.vue') + tpl('../src/views/Top.vue')
  for (const t of [...words, guide]) assert.doesNotMatch(t, /足す|足し|付ける|付けて|（/)
})
test('見本の画像はすべて明暗の 2 枚がある', () => {
  for (const s of shots) for (const th of ['light', 'dark']) readFileSync(new URL(`../public/img/guide/${s.key}-${th}.png`, import.meta.url))
})

// ---- 使い方ガイドの本文（2026-11-27 サイドバーと詳しい説明）
const texts = (b: Block): string[] => 'p' in b ? [b.p] : 'steps' in b ? b.steps : 'list' in b ? b.list : 'tips' in b ? b.tips : 'fields' in b ? [...b.fields, ...(b.paidFields ?? [])].flat() : []
const all = chapters.flatMap((c) => [c.title, c.lead, ...c.todo, ...c.parts.flatMap((p) => [p.h, ...p.blocks.flatMap(texts)])])

// 画面の移動の節は枠のメニュー（sharedNav.ts）と同じ名前で書く。メニューが変わったらガイドも直す
test('ガイドの画面の移動は、上のバー・イベントの左の列・下のタブの名前をそのまま書く', () => {
  const nav = chapters.flatMap((c) => c.parts).find((p) => p.h === '画面の移動')
  assert.ok(nav)
  const t = nav.blocks.flatMap(texts).join('\n')
  for (const i of [...globalNav(), ...eventNav(1)]) assert.match(t, new RegExp(`「${i.label}」`), i.label)
  for (const i of eventTabs(1)) assert.match(t, new RegExp(`「${i.tab ?? i.label}」`), i.tab ?? i.label)
  assert.match(t, /「その他」/)
  assert.match(t, /「使い方」/)
})

// 説明の文が です・ます で終わるかは copyRules.test.ts が見る（2026-11-28 利用者「A で」）
test('ガイドの本文に口語の「足す・付ける・つなぐ」と括弧の補足を使わない', () => {
  for (const t of all) assert.doesNotMatch(t, /足す|足し|付ける|付けて|つなぐ|（/, t)
})
test('各章の頭のやることは 1〜3 個、章の id は重ならない', () => {
  for (const c of chapters) assert.ok(c.todo.length >= 1 && c.todo.length <= 3, c.id)
  assert.equal(new Set(chapters.map((c) => c.id)).size, chapters.length)
})
test('見出しとやることは句読点なしの短い形', () => {
  for (const c of chapters) for (const t of [c.title, ...c.parts.map((p) => p.h), ...c.todo]) assert.doesNotMatch(t, /[。、]$/, t)
})
test('各 part の形はそろえる: p → steps → fields → list → shot → tips の順、注意は最後', () => {
  const order = ['p', 'steps', 'fields', 'list', 'shot', 'tips']
  for (const c of chapters) for (const p of c.parts) {
    const ks = p.blocks.map((b) => order.findIndex((k) => k in b))
    assert.deepEqual(ks, [...ks].sort((a, b) => a - b), `${c.id} ${p.h}`)
  }
})
test('強調の ** は対になっている', () => {
  for (const t of all) assert.equal((t.match(/\*\*/g) ?? []).length % 2, 0, t)
})
test('流れの章はアカウント作成から結果の確認まで', () => {
  const ids = chapters.map((c) => c.id)
  for (const [a, b] of [['signup', 'prizes'], ['prizes', 'make'], ['make', 'publish'], ['publish', 'stream'], ['stream', 'results']]) assert.ok(ids.indexOf(a) < ids.indexOf(b), `${a} < ${b}`)
})

// 2026-11-28 招待とチケットの決定をガイドに。有料プランのある設置だけ出す
test('ガイドに招待コードと特典の節があり、数字は plan.ts から読む', async () => {
  const { INVITE_MAX_USES, TICKET_DAYS } = await import('../src/domain/plan.ts')
  const part = chapters.flatMap((c) => c.parts).find((p) => p.h === '招待コードと特典')
  assert.ok(part && part.paid, '招待コードと特典の節が無い')
  const t = part.blocks.flatMap(texts).join('\n')
  assert.match(t, new RegExp(`${INVITE_MAX_USES} 人まで`))
  assert.match(t, new RegExp(`${TICKET_DAYS} 日後`))
  assert.match(t, /期限はありません/)
  assert.match(t, /1 回/)
  assert.match(t, /上限はありません/)
  const vue = readFileSync(new URL('../src/views/Guide.vue', import.meta.url), 'utf8')
  assert.match(vue, /!x\.paid \|\| features\.billing/)
})
