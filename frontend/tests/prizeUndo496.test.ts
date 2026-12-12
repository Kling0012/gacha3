// 景品を消して「元に戻す」と、同じ景品で戻る（#496）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import type { GachaPrize } from '../src/api/types.ts'
import { prizeUndo } from '../src/domain/prizeImport.ts'

const prize = (x: Partial<GachaPrize>): GachaPrize => ({
  id: 9, gacha_set_id: 1, name: 'サイン', description: null, weight: 3, is_lose: false, lose_message: null,
  file_id: 5, tag_id: 2, created_at: '2026-12-12T00:00:00', calculated_probability: null, ...x,
})

test('ファイル未設定の景品は仮置きのまま作る（名前だけのテキストを作らない）', () => {
  const u = prizeUndo(prize({ file_id: null, is_pending: true }))
  assert.equal(u.create.placeholder, true)
  assert.equal(u.create.file_id, null)
})

test('ファイルのある景品とハズレは仮置きにしない', () => {
  assert.equal(prizeUndo(prize({})).create.placeholder, false)
  assert.equal(prizeUndo(prize({ is_lose: true, file_id: null, lose_message: '残念' })).create.placeholder, false)
})

test('説明・ピックアップ・コンプの対象外も戻す', () => {
  const u = prizeUndo(prize({ description: '直筆', is_pickup: true, comp_eligible: false }))
  assert.equal(u.create.description, '直筆')
  assert.deepEqual(u.patch, { is_pickup: true, comp_eligible: false })
})

test('既定の設定なら作った後に直さない', () => {
  assert.equal(prizeUndo(prize({ is_pickup: false, comp_eligible: true })).patch, null)
  assert.equal(prizeUndo(prize({})).patch, null)
})

test('画面は控えた中身で作り、残りの設定を作った景品に送る', () => {
  const src = readFileSync(new URL('../src/views/account/SetEdit.vue', import.meta.url), 'utf8')
  assert.match(src, /const body = prizeUndo\(p\)/)
  assert.match(src, /api\.addPrize\(props\.pid, props\.sid, body\.create\)/)
  assert.match(src, /if \(body\.patch\) await api\.updatePrize\(props\.pid, props\.sid, np\.id, body\.patch\)/)
})
