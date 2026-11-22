import { test } from 'node:test'
import assert from 'node:assert/strict'
import { toVisible, visibleChannels } from '../src/domain/discordVisible.ts'

const C = [{ id: '51', name: 'a', parent_id: '50', category: '個人' }, { id: '71', name: 'b', parent_id: '70', category: '部屋' }, { id: '53', name: '雑談', parent_id: null, category: null }]

test('表示するカテゴリ: null は全部、カテゴリなしは none、今の送り先は残す', () => {
  assert.deepEqual(visibleChannels(C, null).map((c) => c.id), ['51', '71', '53'])
  assert.deepEqual(visibleChannels(C, ['50']).map((c) => c.id), ['51'])
  assert.deepEqual(visibleChannels(C, ['50', 'none']).map((c) => c.id), ['51', '53'])
  assert.deepEqual(visibleChannels(C, ['50'], '71').map((c) => c.id), ['51', '71'])
})
test('表示するカテゴリ: 全部 ON は null', () => {
  assert.equal(toVisible(['50', '70', 'none'], ['50', '70', 'none']), null)
  assert.deepEqual(toVisible(['none', '50'], ['50', '70', 'none']), ['50', 'none'])
})
