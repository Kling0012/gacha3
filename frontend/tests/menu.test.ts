import { test } from 'node:test'
import assert from 'node:assert/strict'
import { menuLayout, menuOrder } from '../src/domain/menu.ts'

const items = [
  { key: 'a', name: 'ねこ', tag: 'N', color: null, rank: 0 },
  { key: 'b', name: 'いぬ', tag: 'SSR', color: null, rank: 3 },
  { key: 'c', name: 'うさぎ', tag: 'N', color: null, rank: 0 },
  { key: 'd', name: 'あひる', tag: 'SR', color: null, rank: 2 },
]
const keys = (xs: { key: string }[]) => xs.map((x) => x.key).join('')

test('お品書きの並び: 今の並び・レアリティ順（同じなら今の並び）・名前順', () => {
  assert.equal(keys(menuOrder(items, 'asis')), 'abcd')
  assert.equal(keys(menuOrder(items, 'rarity')), 'bdac')
  assert.equal(keys(menuOrder(items, 'name')), 'dbca')
})
test('手で並べ替え: 並びに無い景品は今の並びで後ろへ', () => {
  assert.equal(keys(menuOrder(items, 'manual', ['c', 'a'])), 'cabd')
  assert.equal(keys(menuOrder(items, 'manual', [])), 'abcd')
})
test('お品書きの枠: 景品の数で列を変え、全部が画像の中に収まる', () => {
  assert.equal(menuLayout(1).cols, 1)
  assert.equal(menuLayout(4).cols, 2)
  const L = menuLayout(10)
  assert.equal(L.cols, 3)
  const last = L.cells[9].text
  assert.ok(last.y + last.h < L.height)
  assert.ok(L.cells.every((c) => c.img.x + c.img.w <= L.width))
})
