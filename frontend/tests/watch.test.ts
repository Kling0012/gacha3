import { test } from 'node:test'
import assert from 'node:assert/strict'
import { addDraw, KEEP, watchRows } from '../src/domain/watch.ts'
import type { WatchDraw } from '../src/api/types.ts'

const d = (id: number): WatchDraw => ({ id, member: 'あお', gacha: 'G', rolls: 1, items: [] })

test('ウォッチ: 新しい順、同じ番号は 1 回、覚えるのは最後の数件', () => {
  let l: WatchDraw[] = []
  l = addDraw(addDraw(addDraw(l, d(1)), d(2)), d(2))
  assert.deepEqual(l.map((x) => x.id), [2, 1])
  for (let i = 3; i < 40; i++) l = addDraw(l, d(i))
  assert.equal(l.length, KEEP)
  assert.equal(l[0].id, 39)
})

test('ウォッチ: 行はレアリティの高い順、ハズレは最後', () => {
  const tag = (id: number, sort_order: number) => ({ id, name: `R${sort_order}`, color: null, sort_order })
  const rows = watchRows({ id: 1, member: 'a', gacha: 'g', rolls: 10, items: [
    { prize_id: 1, prize_name: 'ハズレ', is_lose: true, tag: null, count: 5, pity_count: 0 },
    { prize_id: 2, prize_name: 'N', is_lose: false, tag: tag(1, 0), count: 4, pity_count: 0 },
    { prize_id: 3, prize_name: 'SSR', is_lose: false, tag: tag(2, 2), count: 1, pity_count: 1 },
  ] })
  assert.deepEqual(rows.map((r) => [r.name, r.n, r.pity]), [['SSR', 1, true], ['N', 4, false], ['ハズレ', 5, false]])
})
