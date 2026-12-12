// #609 デモの在庫: 同じガチャの 2 つの景品が同じファイル（在庫 1）を使う時、サーバーはファイルごとに数えて 1 回の引き・コンプで 1 個までにする。
// デモの抽選は景品ごとに数えていたので、2 つとも渡していた。端末のガチャ（ファイルが無い）は今までどおり景品ごとに数える
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { roll, type Rng } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha, Prize } from '../src/domain/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')
beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

async function shared(comp: boolean) {
  const f = await api.createTextFile(10, { label: '1 個だけのチェキ', content: '住所を送ってください', stock_quantity: 1 })
  const g = await api.createSet(10, { name: 'G' })
  if (comp) await api.updateSet(10, g.id, { comp_pt: 1000 })
  await api.addPrize(10, g.id, { name: 'チェキ A', weight: 1, file_id: f.id })
  await api.addPrize(10, g.id, { name: 'チェキ B', weight: 1, file_id: f.id })
  if (!comp) await api.addPrize(10, g.id, { name: 'ハズレ', weight: 1, is_lose: true })
  const t = await api.createTarget(10, '引く人')
  return { f, g, t }
}
const wins = (items: { is_lose: boolean; count: number }[]) => items.filter((x) => !x.is_lose).reduce((a, x) => a + x.count, 0)

test('デモ: 同じファイル（在庫 1）の 2 つの景品は、1 回の 30 連で合わせて 1 個まで', async () => {
  const { f, g, t } = await shared(false)
  const r = await api.roll(10, g.id, { target_id: t.id, count: 30 })
  assert.equal(wins(r.items), 1)
  assert.equal((await api.listFiles(10, {})).items.find((x) => x.id === f.id)?.stock_quantity, 0)
})

test('デモ: コンプでも同じファイル（在庫 1）の 2 つの景品は 1 個まで', async () => {
  const { g, t } = await shared(true)
  const r = await api.roll(10, g.id, { target_id: t.id, comp: true } as never)
  assert.equal(wins(r.items), 1)
})

test('デモ: 天井で渡す景品も同じファイルの在庫を数える', async () => {
  const f = await api.createTextFile(10, { label: '1 個だけのチェキ', content: '住所を送ってください', stock_quantity: 1 })
  const g = await api.createSet(10, { name: 'G' })
  await api.addPrize(10, g.id, { name: 'チェキ A', weight: 1, file_id: f.id })
  const b = await api.addPrize(10, g.id, { name: 'チェキ B', weight: 0, file_id: f.id })
  await api.addPrize(10, g.id, { name: 'ハズレ', weight: 1, is_lose: true })
  await api.updateSet(10, g.id, { pity_rules: [{ type: 'total_count', n: 30, quantity: 1, reward: { kind: 'prize', prize_id: b.id } }] })
  const t = await api.createTarget(10, '引く人')
  const r = await api.roll(10, g.id, { target_id: t.id, count: 30 })
  assert.equal(r.items.filter((x) => x.prize_name.startsWith('チェキ')).reduce((a, x) => a + x.count, 0), 1, JSON.stringify(r.items))
})

// 抽選そのもの: stock_key が同じ景品は 1 つの在庫として数える。無ければ景品ごと（端末のガチャ）
function gacha(key: string | undefined): Gacha {
  const p = (local_id: string, extra: Partial<Prize> = {}): Prize => ({ local_id, name: local_id, tag_local_id: null, weight: 1, is_lose: false, lose_message: null, stock_quantity: 1, ...extra })
  return {
    local_id: 'g1', name: '試す', draw_mode: 'repeatable', probability_mode: 'weight', pity_count: null, pity_rules: [],
    pt: { pt_per_roll: 300, bundles: [], comp_pt: 100, haipos_free_rolls: null },
    prizes: [p('pA', { stock_key: key }), p('pB', { stock_key: key }), p('pL', { is_lose: true, stock_quantity: null })],
  }
}
const first: Rng = () => 0

test('抽選: 同じ stock_key の景品は 1 回の引きとコンプで合わせて在庫まで', () => {
  const g = gacha('f1'), ws = emptyWorkspace()
  ws.gachas.push(g); ws.listeners.push({ local_id: 'l1', name: '人' })
  const o = roll(ws, g, 'l1', { mode: 'count', count: 5 }, first)
  assert.deepEqual(o.results.map((r) => r.prize_local_id), ['pA', 'pL', 'pL', 'pL', 'pL'])
  const c = roll(ws, g, 'l1', { mode: 'comp' }, first)
  assert.deepEqual(c.results.map((r) => r.prize_local_id), ['pA'])
  assert.deepEqual(c.stock_out_prize_names, ['pB'])
})

test('抽選: stock_key が無い景品（端末のガチャ）は今までどおり景品ごとに数える', () => {
  const g = gacha(undefined), ws = emptyWorkspace()
  ws.gachas.push(g); ws.listeners.push({ local_id: 'l1', name: '人' })
  const o = roll(ws, g, 'l1', { mode: 'count', count: 5 }, first)
  assert.deepEqual(o.results.map((r) => r.prize_local_id), ['pA', 'pB', 'pL', 'pL', 'pL'])
  const c = roll(ws, g, 'l1', { mode: 'comp' }, first)
  assert.deepEqual(c.results.map((r) => r.prize_local_id), ['pA', 'pB'])
})
