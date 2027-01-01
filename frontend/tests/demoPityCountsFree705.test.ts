// #705 デモで「天井の数え方」を「無料の回も含める」（pity_counts_free）にしても、配ポスの無料分が天井の累計に入らなかった。
// サーバー（roll_store.count_paid・gacha_engine.roll_gacha の drawn_for_pity）は、この設定のガチャでは配ポスの無料分も
// 「残り全部確定」「回数天井」「n 連ごと」の累計と回す画面の progress の rolls に数える。既定（false）は有料の回だけ。
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { nextPities, roll } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha } from '../src/domain/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

async function gacha(countsFree: boolean, extra: Record<string, unknown> = {}) {
  const s = await api.createSet(10, { name: '無料も数える', draw_mode: 'repeatable', haipos_free_rolls: 1, pity_enabled: true, pity_count: 2, ...extra })
  for (const n of ['A', 'B', 'C', 'D']) await api.addPrize(10, s.id, { name: n, weight: 1 })
  if (countsFree) await api.updateSet(10, s.id, { pity_counts_free: true })
  const t = await api.createTarget(10, '試す人')
  return { s, t }
}

test('無料の回も含めるガチャでは、有料 1 連＋配ポス 1 回で累計 2 連の「残り全部確定」が届き、progress の rolls も 2', async () => {
  const { s, t } = await gacha(true)
  const r = await api.roll(10, s.id, { target_id: t.id, count: 1, haipos: true })
  // サーバー: 累計 1（有料）＋1（無料）= 2 で残り全部確定。まだ持っていない当たりが全部足され、4 種そろう（引いた 2 個が同じなら 5 個）
  assert.ok(r.total_rolls >= 4, `残り全部確定が出ていない（total_rolls=${r.total_rolls}）`)
  assert.equal(new Set(r.items.map((x) => x.prize_name)).size, 4)
  assert.equal(r.items.reduce((a, x) => a + x.pity_count, 0), r.total_rolls - 2)
  const p = await api.progress(10, s.id, t.id)
  assert.equal(p.rolls, 2)
})

test('既定（有料の回だけ）は今まで通り、配ポスの無料分を天井に数えない', async () => {
  const { s, t } = await gacha(false)
  const r = await api.roll(10, s.id, { target_id: t.id, count: 1, haipos: true })
  assert.equal(r.total_rolls, 2)
  assert.equal((await api.progress(10, s.id, t.id)).rolls, 1)
})

test('無料の回も含めるガチャでは、n 連ごとの天井も配ポスの無料分を数える', async () => {
  const s = await api.createSet(10, { name: 'n 連ごと', draw_mode: 'repeatable', haipos_free_rolls: 1, pity_enabled: true })
  await api.addPrize(10, s.id, { name: 'A', weight: 1 })
  const sp = await api.addPrize(10, s.id, { name: 'S', weight: 0 })
  await api.updateSet(10, s.id, { pity_counts_free: true, pity_rules: [{ type: 'every_n', n: 2, quantity: 1, reward: { kind: 'prize', prize_id: sp.id } }] })
  const t = await api.createTarget(10, '試す人')
  const r = await api.roll(10, s.id, { target_id: t.id, count: 1, haipos: true })
  assert.deepEqual(r.items.map((x) => [x.prize_name, x.count]).sort(), [['A', 2], ['S', 1]])
})

test('引切で残りより多く頼んでも、無料の回を含めてこの回で残り全部確定が届くなら断らない（サーバーの paid_planned と同じ）', async () => {
  const s = await api.createSet(10, { name: '引切', draw_mode: 'exhaustible_target', haipos_free_rolls: 2, pity_enabled: true, pity_count: 3 })
  for (const n of ['A', 'B', 'C']) await api.addPrize(10, s.id, { name: n, weight: 1 })
  await api.updateSet(10, s.id, { pity_counts_free: true })
  const t = await api.createTarget(10, '試す人')
  await api.roll(10, s.id, { target_id: t.id, count: 1 })
  // 残り 2 回に有料 1＋配ポス 2 を頼む。サーバー: min(3, 2) = 2 を足すと累計 1+2 = 3 で届くので 400 にしない
  const r = await api.roll(10, s.id, { target_id: t.id, count: 1, haipos: true })
  assert.equal(r.total_rolls, 2)
  assert.equal(r.remaining_rolls, 0)
})

test('端末の抽選: pity_counts_free が true のガチャは配ポスの無料分も累計と「次の天井まで」に数え、無ければ今まで通り', () => {
  const base = { local_id: 'g1', name: 'G', draw_mode: 'repeatable', probability_mode: 'weight', pity_count: 2, pity_rules: [],
    pt: { pt_per_roll: null, bundles: [], comp_pt: null, haipos_free_rolls: 1 },
    prizes: ['A', 'B', 'C'].map((id) => ({ local_id: id, name: id, tag_local_id: null, weight: 1, is_lose: false, lose_message: null, stock_quantity: null })) } as Gacha
  const ws = emptyWorkspace()
  ws.listeners.push({ local_id: 'l1', name: 'L' })
  const rng = () => 0
  assert.equal(roll(ws, base, 'l1', { mode: 'count', count: 1, haipos: true }, rng).results.length, 2)
  const free = { ...base, pity_counts_free: true }
  assert.equal(roll(ws, free, 'l1', { mode: 'count', count: 1, haipos: true }, rng).results.length, 4) // A×2 ＋ 残り全部確定の B・C
  ws.gachas.push(free)
  ws.draws.push({ local_id: 'd1', gacha_local_id: 'g1', listener_local_id: 'l1', kind: 'count', pt_spent: 0, paid_rolls: 0, haipos_rolls: 1, at: new Date().toISOString(), results: [{ prize_local_id: 'A', is_pity: false }] })
  assert.deepEqual(nextPities(ws, free, 'l1'), [{ label: '残り全部確定', left: 1, unit: '連' }])
  assert.deepEqual(nextPities(ws, base, 'l1'), [{ label: '残り全部確定', left: 2, unit: '連' }])
})
