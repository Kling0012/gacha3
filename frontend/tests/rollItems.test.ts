import { test } from 'node:test'
import assert from 'node:assert/strict'
import { itemsOf, resultRows, rollCount } from '../src/domain/rollItems.ts'
import type { RollResult } from '../src/api/types.ts'

// 前の SetRun のまとめ方（1 連 1 個の一覧から作っていた）をそのまま写した物
function oldGrouped(results: RollResult[], owned: Set<number>, tagOrder: Map<number, number>) {
  const m = new Map<string, { key: string; name: string; tag: unknown; n: number; pity: boolean; isNew: boolean; sort: number; lose: boolean; msg: string | null }>()
  for (const r of results) {
    const key = r.prize_id != null ? String(r.prize_id) : 'choice'
    const cur = m.get(key) ?? { key, name: r.prize_name, tag: r.tag, n: 0, pity: false, isNew: r.prize_id != null && !r.is_lose && !owned.has(r.prize_id), sort: r.is_lose ? 999 : r.prize_id == null ? -999 : -(r.tag ? tagOrder.get(r.tag.id) ?? 0 : -1), lose: r.is_lose, msg: r.lose_message }
    cur.n++
    cur.pity ||= r.is_pity
    m.set(key, cur)
  }
  return [...m.values()].sort((a, b) => a.sort - b.sort)
}

const ssr = { id: 4, name: 'SSR', color: '#f00' }, n = { id: 1, name: 'N', color: null }
const P = (id: number | null, name: string, tag: RollResult['tag'], is_lose = false, is_pity = false): Omit<RollResult, 'roll_number'> =>
  ({ prize_id: id, prize_name: name, is_lose, file_id: id, lose_message: is_lose ? 'また来てね' : null, is_pity, pity_rule_index: is_pity ? 0 : null, tag })

test('まとめから作った表は、前の 1 連 1 個からの表と同じ（天井・ハズレ・好きな物と交換・持っていた物）', () => {
  const kinds = [P(1, 'しおり', n), P(2, 'サイン', ssr), P(9, 'ハズレ', null, true), P(2, 'サイン', ssr, false, true), P(null, '好きな物と交換', null, false, true), P(3, 'ブロマイド', n)]
  let seed = 3
  const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648)
  const results: RollResult[] = Array.from({ length: 3000 }, (_, i) => ({ ...kinds[Math.floor(rnd() * kinds.length)], roll_number: i + 1 }))
  const owned = new Set([3]), order = new Map([[1, 0], [4, 3]])
  const items = itemsOf(results)
  assert.deepEqual(resultRows(items, owned, order), oldGrouped(results, owned, order))
  assert.equal(rollCount(items), 3000)
  assert.equal(new Set(items.map((x) => x.prize_id)).size, items.length)
  assert.equal(items.find((x) => x.prize_id === 2)!.pity_count, results.filter((r) => r.prize_id === 2 && r.is_pity).length)
})

test('同じ景品が天井とふだんの両方で出ても 1 行', () => {
  const rows = resultRows([{ prize_id: 2, prize_name: 'サイン', is_lose: false, file_id: 2, lose_message: null, tag: ssr, count: 5, pity_count: 1 }], new Set(), new Map([[4, 3]]))
  assert.deepEqual(rows.map((r) => [r.name, r.n, r.pity, r.isNew]), [['サイン', 5, true, true]])
  assert.deepEqual(resultRows([], new Set(), new Map()), [])
})
