// ガイドの容量の数字が backend の設定と同じか（利用者 2026-11-22「数字はコードから読み、決め打ちで書かない」）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { FILE_MAX_MB, QUOTA_MB, features, shots } from '../src/domain/guide.ts'

const cfg = readFileSync(new URL('../../backend/app/config.py', import.meta.url), 'utf8')
const mb = (name: string) => {
  const m = cfg.match(new RegExp(`${name}: int = ([\\d\\s*]+)`))
  assert.ok(m, `${name} が config.py に無い`)
  return m[1].split('*').reduce((a, b) => a * Number(b.trim()), 1) / 1024 / 1024
}

test('1 ファイルの上限は MAX_FILE_SIZE と同じ', () => { assert.equal(FILE_MAX_MB, mb('MAX_FILE_SIZE')) })
test('合計の枠は DEFAULT_STORAGE_QUOTA_BYTES と同じ', () => { assert.equal(QUOTA_MB, mb('DEFAULT_STORAGE_QUOTA_BYTES')) })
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
