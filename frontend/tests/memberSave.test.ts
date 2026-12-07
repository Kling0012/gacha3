// メンバー分の保存（#387）の「出す・出さない」と範囲
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { canSaveDraw } from '../src/domain/historyDraws.ts'
import { saveRanges } from '../src/domain/receive.ts'
import type { DLFile } from '../src/api/types.ts'

const item = (is_lose: boolean) => ({ prize_id: 1, prize_name: 'A', is_lose, tag: null, count: 1, pity_count: 0 })
const f = (id: number, set: number | null): DLFile => ({ id, original_name: `f${id}`, file_size: 1, mime_type: null, won_at: null, gacha_set_name: set ? `S${set}` : null, gacha_set_id: set, tag_id: null, tag_name: null, is_common: set == null, added_at: null })

test('履歴の行: 当たりのある回は保存できる', () => {
  assert.equal(canSaveDraw({ voided: false, items: [item(true), item(false)] }), true)
})

test('履歴の行: 取り消した回は保存のボタンを出さない', () => {
  assert.equal(canSaveDraw({ voided: true, items: [item(false)] }), false)
})

test('履歴の行: ハズレだけの回は保存のボタンを出さない', () => {
  assert.equal(canSaveDraw({ voided: false, items: [item(true), item(true)] }), false)
})

test('メンバーの詳細: 当てたガチャごとに範囲を出す', () => {
  const r = saveRanges({ files: [f(1, 1), f(2, 2), f(3, 1)], common_files: [] })
  assert.deepEqual(r, { sets: [{ id: 1, name: 'S1' }, { id: 2, name: 'S2' }], any: true })
})

test('メンバーの詳細: 個別の景品だけの人も「すべて」で保存できる', () => {
  assert.deepEqual(saveRanges({ files: [], common_files: [f(9, null)] }), { sets: [], any: true })
})

test('メンバーの詳細: 保存できるファイルが無い人（テキストだけ・読み込み前）には出さない', () => {
  assert.equal(saveRanges({ files: [], common_files: [] }).any, false)
  assert.equal(saveRanges(null).any, false)
})
