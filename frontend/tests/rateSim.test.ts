import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { atLeastOne, baseRates, fromServerSet, simulate, simulateChunk } from '../src/domain/rateSim.ts'
import { prizeRates } from '../src/domain/draw.ts'
import { emptyWorkspace, fromTemplate } from '../src/domain/templates.ts'
import type { Gacha } from '../src/domain/types.ts'

type Case = { name: string; mode: 'weight' | 'fixed'; pickup_rate?: number; tags: Record<string, number | null>; prizes: { id: number; tag: number | null; weight: number; pickup?: boolean; lose?: boolean }[]; expected: Record<string, number> }
const { cases } = JSON.parse(readFileSync(new URL('./fixtures/rates.json', import.meta.url), 'utf8')) as { cases: Case[] }

function seeded(seed: number) {
  return () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296 }
}
const near = (a: number, b: number, eps: number, msg?: string) => assert.ok(Math.abs(a - b) <= eps, `${msg ?? ''} ${a} ≠ ${b}`)

for (const c of cases) {
  test(`サーバーと同じ排出率: ${c.name}`, () => {
    const got = baseRates(c.mode, c.prizes.map((p) => ({ id: String(p.id), tag: p.tag == null ? null : String(p.tag), weight: p.weight, pickup: p.pickup, lose: p.lose })), new Map(Object.entries(c.tags)), c.pickup_rate)
    for (const [id, want] of Object.entries(c.expected)) near(got.get(id) ?? 0, want, 1e-9, id)
  })
}

test('重みは回す画面の prizeRates とも同じ', () => {
  // 端末のガチャにピックアップは無い（#381）
  for (const c of cases.filter((x) => x.mode === 'weight' && !x.prizes.some((p) => p.pickup))) {
    const g = { prizes: c.prizes.map((p) => ({ local_id: String(p.id), weight: p.weight })) } as Gacha
    const r = prizeRates(g)
    for (const [id, want] of Object.entries(c.expected)) near((r.get(id) ?? 0) / 100, want, 1e-9, id)
  }
})

test('n 連で 1 個以上', () => {
  near(atLeastOne(0.01, 100), 1 - 0.99 ** 100, 1e-12)
  assert.equal(atLeastOne(0, 10), 0)
  assert.equal(atLeastOne(1, 1), 1)
})

test('天井なしの重複ありは計算と試算が近い', () => {
  const g = fromTemplate('yami')
  g.pity_rules = []; g.pity_count = null
  const ws = emptyWorkspace()
  const rates = prizeRates(g)
  const s = simulateChunk(g, ws.tags, 10, 20000, seeded(7))
  for (const p of g.prizes) near((s.hit.get(p.local_id) ?? 0) / s.trials, atLeastOne((rates.get(p.local_id) ?? 0) / 100, 10), 0.02, p.name)
})

test('確定枠は試算に入る: 11 連で SR 以上が毎回出る', () => {
  const g = fromTemplate('digital')
  const s = simulateChunk(g, emptyWorkspace().tags, 11, 300, seeded(3))
  const srUp = g.prizes.filter((p) => ['t-ssr', 't-sr'].includes(p.tag_local_id!))
  assert.ok(srUp.length > 0)
  // 1 回の試行で SR か SSR の少なくとも一方が出る
  assert.ok((s.hit.get('tag:t-sr') ?? 0) + (s.hit.get('tag:t-ssr') ?? 0) >= s.trials)
})

test('引切型は同じ景品が 1 回の試行で 2 個出ない', () => {
  const g = fromTemplate('yami')
  g.draw_mode = 'exhaustible_target'; g.pity_rules = []; g.pity_count = null
  const s = simulateChunk(g, emptyWorkspace().tags, g.prizes.length, 50, seeded(9))
  for (const p of g.prizes) assert.equal(s.got.get(p.local_id), 50, p.name)
})

test('分けて回しても回数は同じで、止めたら null', async () => {
  const g = fromTemplate('yami')
  const tags = emptyWorkspace().tags
  const s = await simulate(g, tags, 10, 1234, { rng: seeded(1), chunk: 500 })
  assert.equal(s?.trials, 1234)
  let calls = 0
  assert.equal(await simulate(g, tags, 10, 5000, { rng: seeded(1), chunk: 100, stop: () => ++calls > 2 }), null)
})

test('サーバーのガチャ: 固定確率は重みを 1 回の確率にする・在庫と天井を写す', () => {
  const set = { id: 5, name: 'g', draw_mode: 'exhaustible_set', probability_mode: 'fixed', pity_enabled: true, pity_count: 30,
    pt_per_roll: 100, bundles: [], comp_pt: null, haipos_free_rolls: null,
    pity_rules: [{ type: 'total_count', n: 20, quantity: 1, reward: { kind: 'tag_at_least', tag_id: 1 } }],
    prizes: [{ id: 10, name: 'a', weight: 1, is_lose: false, lose_message: null, file_id: 7, tag_id: 1 }, { id: 11, name: 'b', weight: 1, is_lose: false, lose_message: null, file_id: null, tag_id: 2 }] }
  const tags = [{ id: 1, project_id: 1, name: 'SSR', color: null, probability: 5, sort_order: 3, created_at: '' }, { id: 2, project_id: 1, name: 'N', color: '#000000', probability: 95, sort_order: 0, created_at: '' }]
  const { gacha, tags: t } = fromServerSet(set as never, tags, (f) => (f === 7 ? 2 : null))
  near(gacha.prizes[0].weight, 0.05, 1e-12)
  near(gacha.prizes[1].weight, 0.95, 1e-12)
  assert.equal(gacha.prizes[0].stock_quantity, 2)
  assert.equal(gacha.pity_count, 30)
  assert.deepEqual(gacha.pity_rules[0].reward, { kind: 'tag_at_least', tag_local_id: 't1' })
  assert.equal(t[0].color, '#64748b')
})
