// #583 天井の決まりで渡せる景品が残っていない時、端末とデモはサーバーと同じく何も足さない。
// 配信者が選んでいない「好きな物と交換」の行を作らない（「好きな物と交換」を選んだ決まりだけが交換の行を作る）。
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { roll, toDraw } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha } from '../src/domain/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

const prize = (id: string, weight: number, stock: number | null = null) => ({ local_id: id, name: id, tag_local_id: null, weight, is_lose: false, lose_message: null, stock_quantity: stock })

function gacha(rewardPrize: string, draw_mode: Gacha['draw_mode'], prizes: ReturnType<typeof prize>[]): Gacha {
  return { local_id: 'g1', name: 'G', draw_mode, probability_mode: 'weight', pity_count: null,
    pity_rules: [{ type: 'every_n', n: 1, quantity: 1, reward: { kind: 'prize', prize_local_id: rewardPrize } }],
    pt: { pt_per_roll: null, bundles: [], comp_pt: null, haipos_free_rolls: null }, prizes } as Gacha
}

test('端末: 引切で天井の景品をもう持っている時、天井の分は何も足さない', () => {
  const g = gacha('S', 'exhaustible_target', [prize('A', 1), prize('B', 1), prize('S', 0)])
  const ws = emptyWorkspace()
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'A' })
  const o1 = roll(ws, g, 'l1', { mode: 'count', count: 1 })
  assert.deepEqual(o1.results.filter((r) => r.is_pity).map((r) => r.prize_local_id), ['S'])
  ws.draws.push(toDraw(o1, g.local_id, 'l1', 'd1'))
  const o2 = roll(ws, g, 'l1', { mode: 'count', count: 1 })
  assert.equal(o2.results.length, 1)
  assert.ok(o2.results.every((r) => r.prize_local_id != null), '頼んでいない「好きな物と交換」の行ができた')
})

test('端末: 天井の景品の在庫が 0 の時も何も足さない', () => {
  const g = gacha('S', 'repeatable', [prize('A', 1), prize('S', 0, 0)])
  const ws = emptyWorkspace()
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'A' })
  const o = roll(ws, g, 'l1', { mode: 'count', count: 3 })
  assert.equal(o.results.length, 3)
  assert.equal(o.results.filter((r) => r.is_pity).length, 0)
})

test('端末: 「好きな物と交換」を選んだ決まりは今までどおり交換の行を作る', () => {
  const g = gacha('S', 'repeatable', [prize('A', 1)])
  g.pity_rules = [{ type: 'every_n', n: 1, quantity: 1, reward: { kind: 'choice' } }]
  const ws = emptyWorkspace()
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'A' })
  const o = roll(ws, g, 'l1', { mode: 'count', count: 2 })
  assert.equal(o.results.filter((r) => r.is_pity && r.prize_local_id == null).length, 2)
})

test('デモ: 引切・1 人で天井の景品をもう持っている時、「好きな物と交換」は出ない', async () => {
  const s = await api.createSet(10, { name: '天井', draw_mode: 'exhaustible_target' })
  await api.addPrize(10, s.id, { name: 'A', weight: 1 })
  await api.addPrize(10, s.id, { name: 'B', weight: 1 })
  const sp = await api.addPrize(10, s.id, { name: 'S', weight: 0 })
  await api.updateSet(10, s.id, { pity_rules: [{ type: 'every_n', n: 1, quantity: 1, reward: { kind: 'prize', prize_id: sp.id } }] })
  const t = await api.createTarget(10, '試す人')
  const r1 = await api.roll(10, s.id, { target_id: t.id, count: 1 })
  assert.ok(r1.items.some((x) => x.prize_id === sp.id))
  const r2 = await api.roll(10, s.id, { target_id: t.id, count: 1 })
  assert.equal(r2.total_rolls, 1)
  assert.ok(r2.items.every((x) => x.prize_id != null && x.prize_name !== '好きな物と交換'), '頼んでいない「好きな物と交換」が出た')
})
