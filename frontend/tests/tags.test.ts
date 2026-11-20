import { test } from 'node:test'
import assert from 'node:assert/strict'
import { roll, rewardCandidates, nextPities, exhaustibleLeft, toDraw } from '../src/domain/draw.ts'
import { emptyWorkspace, fromTemplate, DEFAULT_TAGS } from '../src/domain/templates.ts'
import { normalizeTagOrder, sortTags, tagsForServer, rank } from '../src/domain/tags.ts'
import type { Gacha, Workspace } from '../src/domain/types.ts'

function seeded(seed: number) {
  return () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296 }
}
function setup(g: Gacha): Workspace {
  const ws = emptyWorkspace()
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'A' })
  return ws
}

test('既定のタグはサーバーと同じ向き（大きいほど上、N=0）', () => {
  const by = Object.fromEntries(DEFAULT_TAGS.map((t) => [t.name, t.sort_order]))
  assert.equal(by.N, 0)
  assert.ok(by.SSR > by.SR && by.SR > by.R && by.R > by.N)
  assert.deepEqual(sortTags(DEFAULT_TAGS).map((t) => t.name), ['SSR', 'SR', 'R', 'N', 'ハズレ'])
})

test('「SR 以上」は SSR と SR だけ（R・N・ハズレは入らない）', () => {
  const g = fromTemplate('digital')
  const ws = setup(g)
  const c = rewardCandidates(g, ws.tags, { kind: 'tag_at_least', tag_local_id: 't-sr' }, () => true)
  assert.deepEqual([...new Set(c.map((p) => p.tag_local_id))].sort(), ['t-sr', 't-ssr'])
})

test('旧い向き（SSR=0）の書き出しを読み込むと向きが直り、「SR 以上」が逆にならない', () => {
  const ws = emptyWorkspace()
  ws.tags = [
    { local_id: 't-ssr', name: 'SSR', color: '#d97706', probability: 3, sort_order: 0 },
    { local_id: 't-sr', name: 'SR', color: '#7c3aed', probability: 12, sort_order: 1 },
    { local_id: 't-r', name: 'R', color: '#2563eb', probability: 35, sort_order: 2 },
    { local_id: 't-n', name: 'N', color: '#64748b', probability: 50, sort_order: 3 },
    { local_id: 't-lose', name: 'ハズレ', color: '#9ca3af', probability: 0, sort_order: 9 },
  ]
  assert.equal(normalizeTagOrder(ws), true)
  assert.deepEqual(sortTags(ws.tags).map((t) => t.name), ['SSR', 'SR', 'R', 'N', 'ハズレ'])
  assert.equal(normalizeTagOrder(ws), false, '2 回目は何もしない')
  const g = fromTemplate('digital')
  ws.gachas.push(g)
  const c = rewardCandidates(g, ws.tags, { kind: 'tag_at_least', tag_local_id: 't-sr' }, () => true)
  assert.ok(c.every((p) => ['t-sr', 't-ssr'].includes(p.tag_local_id!)))
})

test('取り込みに送るタグは向きがそのまま・ハズレを含まない', () => {
  const ws = emptyWorkspace()
  const t = tagsForServer(ws)
  assert.ok(!t.some((x) => x.name === 'ハズレ'))
  const ssr = t.find((x) => x.name === 'SSR')!, n = t.find((x) => x.name === 'N')!
  assert.ok(ssr.sort_order > n.sort_order, 'サーバーでも SSR が N より上')
  assert.ok(rank(ws.tags.find((x) => x.name === 'ハズレ')) < rank(n))
})

test('既存の天井（pity_count）: 累計 n 連に届いた回に、まだ持っていない当たりを全部', () => {
  const g = fromTemplate('digital')
  g.pity_rules = []
  g.pity_count = 10
  const ws = setup(g)
  const first = roll(ws, g, 'l1', { mode: 'count', count: 9 }, seeded(3))
  assert.ok(first.results.every((r) => !r.is_pity))
  ws.draws.push(toDraw(first, g.local_id, 'l1', 'd1'))
  assert.deepEqual(nextPities(ws, g, 'l1')[0], { label: '残り全部確定', left: 1, unit: '連' })
  const second = roll(ws, g, 'l1', { mode: 'count', count: 1 }, seeded(4))
  const got = new Set([...first.results, ...second.results].map((r) => r.prize_local_id))
  for (const p of g.prizes) if (!p.is_lose) assert.ok(got.has(p.local_id), `${p.name} が出ている`)
  ws.draws.push(toDraw(second, g.local_id, 'l1', 'd2'))
  const third = roll(ws, g, 'l1', { mode: 'count', count: 5 }, seeded(5))
  assert.ok(third.results.every((r) => !r.is_pity), '2 回目以降は出ない')
})

test('引切型の残りの回数', () => {
  const g = fromTemplate('real')
  g.draw_mode = 'exhaustible_target'
  g.pity_rules = []
  const ws = setup(g)
  assert.equal(exhaustibleLeft(ws, g, 'l1'), 3)
  const o = roll(ws, g, 'l1', { mode: 'count', count: 2 }, seeded(1))
  ws.draws.push(toDraw(o, g.local_id, 'l1', 'd1'))
  assert.equal(exhaustibleLeft(ws, g, 'l1'), 1)
  assert.equal(exhaustibleLeft(ws, fromTemplate('real'), 'l1'), null)
})
