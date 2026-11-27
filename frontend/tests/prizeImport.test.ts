import { test } from 'node:test'
import assert from 'node:assert/strict'
import { canAddPrizes, pickerView, usedFileIds } from '../src/domain/prizeImport.ts'
import type { FileItem } from '../src/api/types.ts'

const files = Array.from({ length: 35 }, (_, i) => ({ id: i + 1, original_name: i < 3 ? `画像${i + 1}.png` : `ボイス${i}`, text_content: i < 3 ? null : `https://example.com/v${i}` }) as FileItem)

test('pickerView: 30 件で切らない（35 件全部が対象）', () => {
  assert.equal(pickerView(files, {}).total, 35)
  assert.equal(pickerView(files, {}).shown.length, 35)
})
test('pickerView: 出す件数は limit、合計は全件', () => {
  const v = pickerView(files, { limit: 20 })
  assert.equal(v.shown.length, 20); assert.equal(v.total, 35)
})
test('pickerView: 古い物も名前と中身で探せる', () => {
  assert.deepEqual(pickerView(files, { q: '画像' }).shown.map((f) => f.id), [1, 2, 3])
  assert.deepEqual(pickerView(files, { q: 'V12' }).shown.map((f) => f.id), [13])
})
test('pickerView: 使用済みは除く', () => {
  const v = pickerView(files, { q: '画像', exclude: [2] })
  assert.deepEqual(v.shown.map((f) => f.id), [1, 3]); assert.equal(v.total, 2)
})
test('usedFileIds: ハズレとファイル無しは数えず、重複は 1 つ', () => {
  assert.deepEqual(usedFileIds([{ file_id: 5, is_lose: false }, { file_id: 5, is_lose: false }, { file_id: null, is_lose: false }, { file_id: 9, is_lose: true }]), [5])
})
test('canAddPrizes: 回した・終えたガチャは追加できない', () => {
  assert.equal(canAddPrizes({ status: 'active', can_edit: true, has_rolls: false }), true)
  assert.equal(canAddPrizes({ status: 'active', can_edit: false, has_rolls: true }), false)
  assert.equal(canAddPrizes({ status: 'distributed', can_edit: true, has_rolls: false }), false)
})
