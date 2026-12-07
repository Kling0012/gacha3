import { test } from 'node:test'
import assert from 'node:assert/strict'
import { addedTagNames, dragTo, fullOrder, moveTo, searchSources, sortSets } from '../src/domain/setOrder.ts'

// サーバーの順（手動）は 3, 1, 2
const sets = [
  { id: 3, name: 'いちご', created_at: '2026-12-03T00:00:00', last_rolled_at: null },
  { id: 1, name: 'あめ', created_at: '2026-12-01T00:00:00', last_rolled_at: '2026-12-02T10:00:00' },
  { id: 2, name: 'うさぎ', created_at: '2026-12-02T00:00:00', last_rolled_at: '2026-12-03T09:00:00' },
]
const ids = (xs: { id: number }[]) => xs.map((x) => x.id)

test('sortSets: 手動はサーバーの順のまま、写しを返す', () => {
  const r = sortSets(sets, 'own')
  assert.deepEqual(ids(r), [3, 1, 2]); assert.notEqual(r, sets)
})
test('sortSets: 最近実行した順、回していない物は最後', () => assert.deepEqual(ids(sortSets(sets, 'last')), [2, 1, 3]))
test('sortSets: 作成順は新しい順', () => assert.deepEqual(ids(sortSets(sets, 'new')), [3, 2, 1]))
test('sortSets: 名前順', () => assert.deepEqual(ids(sortSets(sets, 'name')), [1, 3, 2]))

test('moveTo: 上へ・下へ・端から端へ。元は変えない', () => {
  const a = [1, 2, 3, 4]
  assert.deepEqual(moveTo(a, 2, 1), [1, 3, 2, 4])
  assert.deepEqual(moveTo(a, 0, 1), [2, 1, 3, 4])
  assert.deepEqual(moveTo(a, 3, 0), [4, 1, 2, 3])
  assert.deepEqual(moveTo(a, 0, 3), [2, 3, 4, 1])
  assert.deepEqual(a, [1, 2, 3, 4])
})

test('fullOrder: 終了したガチャを後ろに、全部をちょうど 1 回ずつ', () => {
  assert.deepEqual(fullOrder([2, 1], [1, 9, 2, 8]), [2, 1, 9, 8])
  assert.deepEqual(fullOrder([], [5, 6]), [5, 6])
})

const srcs = [
  { name: 'クリスマス', project_name: null, new_tag_names: ['SSR', 'UR'] },
  { name: 'お正月', project_name: '冬の配信', new_tag_names: ['UR', 'LR'] },
  { name: 'Summer', project_name: 'ホロ夏', new_tag_names: [] },
]
test('searchSources: ガチャ名・イベント名・大文字小文字を区別しない、空は全部', () => {
  assert.equal(searchSources(srcs, '').length, 3)
  assert.deepEqual(searchSources(srcs, '冬').map((x) => x.name), ['お正月'])
  assert.deepEqual(searchSources(srcs, ' summer ').map((x) => x.name), ['Summer'])
  assert.deepEqual(searchSources(srcs, 'クリス').map((x) => x.name), ['クリスマス'])
})
test('addedTagNames: 選んだ物の追加される等級を重ねずに', () => {
  assert.deepEqual(addedTagNames(srcs.slice(0, 2)), ['SSR', 'UR', 'LR'])
  assert.deepEqual(addedTagNames([]), [])
})

test('dragTo: 高さの違うカードを越えても行ったり来たりしない', () => {
  // A は 150px、B は 300px、間は 16px。A の取っ手を 10px ずつ下へ
  const h: Record<string, number> = { A: 150, B: 300 }
  let order = ['A', 'B']
  let flips = 0
  for (let y = 10; y <= 460; y += 10) {
    let top = 0
    const rows = order.map((k) => { const r = { top, height: h[k] }; top += h[k] + 16; return r })
    const to = rows.findIndex((r) => y >= r.top && y < r.top + r.height)
    const from = order.indexOf('A')
    if (to < 0) continue
    const next = moveTo(order, from, dragTo(from, to, y, rows[to].top, rows[to].height))
    if (next.join('') !== order.join('')) flips++
    order = next
  }
  assert.equal(flips, 1)
  assert.deepEqual(order, ['B', 'A'])
  // 上へは真ん中より上で入れ替える
  assert.equal(dragTo(1, 0, 200, 0, 300), 1)
  assert.equal(dragTo(1, 0, 100, 0, 300), 0)
})
