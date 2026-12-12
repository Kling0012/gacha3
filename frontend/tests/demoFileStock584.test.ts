// #584 デモの在庫: サーバーは在庫をファイルごとに持ち、引くたびに減らす。デモはガチャごと・景品ごとに数えるので、同じファイルを別の景品で何度も渡し、残りも減らない
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')
beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

async function setup() {
  const f = await api.createTextFile(10, { label: '1 個だけのチェキ', content: '住所を送ってください', stock_quantity: 1 })
  const a = await api.createSet(10, { name: 'ガチャ A' })
  await api.addPrize(10, a.id, { name: 'チェキ', weight: 1, file_id: f.id })
  const b = await api.createSet(10, { name: 'ガチャ B' })
  await api.addPrize(10, b.id, { name: 'チェキ', weight: 1, file_id: f.id })
  const t = await api.createTarget(10, '引く人')
  return { f, a, b, t }
}

test('在庫 1 のファイルを 1 回渡したら、別のガチャの同じファイルの景品はもう出ない（サーバーはファイルの在庫で数える）', async () => {
  const { a, b, t } = await setup()
  const r1 = await api.roll(10, a.id, { target_id: t.id, count: 1 })
  assert.deepEqual(r1.items.map((x) => x.prize_name), ['チェキ'])
  let given: string[] = []
  try { given = (await api.roll(10, b.id, { target_id: t.id, count: 1 })).items.map((x) => x.prize_name) } catch { /* 断られるのも可 */ }
  assert.deepEqual(given, [])
})

test('1 回渡した後、景品のファイルの一覧の在庫は 0（サーバーは残りを持つ）', async () => {
  const { f, a, t } = await setup()
  await api.roll(10, a.id, { target_id: t.id, count: 1 })
  const list = await api.listFiles(10, {})
  assert.equal(list.items.find((x) => x.id === f.id)?.stock_quantity, 0)
})

test('見本のサイン入りチェキは 1 個配った後の残り 2 で、あと 2 個まで出る', async () => {
  const list = await api.listFiles(10, {})
  assert.equal(list.items.find((x) => x.id === 40)?.stock_quantity, 2)
  // 同じファイル（id 40）の景品を別のガチャに置き、残りの 2 個を配る
  const g = await api.createSet(10, { name: 'チェキだけ' })
  await api.addPrize(10, g.id, { name: 'チェキ', weight: 1, file_id: 40 })
  const t = await api.createTarget(10, '引く人')
  const r = await api.roll(10, g.id, { target_id: t.id, count: 2 })
  assert.deepEqual(r.items.map((x) => [x.prize_name, x.count]), [['チェキ', 2]])
  await assert.rejects(api.roll(10, g.id, { target_id: t.id, count: 1 }))
  assert.equal((await api.listFiles(10, {})).items.find((x) => x.id === 40)?.stock_quantity, 0)
})

test('取り込みでは、端末で配った数（記録と累計）を引いた残りを在庫に持つ（サーバーと同じ）', async () => {
  const { emptyWorkspace } = await import('../src/domain/templates.ts')
  const w = emptyWorkspace()
  w.listeners.push({ local_id: 'l1', name: 'A' })
  w.gachas.push({ local_id: 'g1', name: 'G', draw_mode: 'repeatable', probability_mode: 'weight', pity_count: null, pity_rules: [],
    pt: { pt_per_roll: 100, bundles: [], comp_pt: null, haipos_free_rolls: null },
    prizes: [{ local_id: 'p1', name: 'チェキ', tag_local_id: null, weight: 1, is_lose: false, lose_message: null, stock_quantity: 5 }] })
  w.draws.push({ local_id: 'd1', gacha_local_id: 'g1', listener_local_id: 'l1', kind: 'count', pt_spent: 0, paid_rolls: 1, haipos_rolls: 0, at: new Date().toISOString(), results: [{ prize_local_id: 'p1', is_pity: false }] })
  w.tallies = { g1: { l1: { rolls: 2, paid: 2, pt: 0, haipos: 0, prizes: { p1: 2 } } } }
  const r = await api.importLocal(w)
  const files = await api.listFiles(r.project_id, {})
  assert.equal(files.items.find((x) => x.original_name === 'チェキ')?.stock_quantity, 2)
  // 残り 2 なので、あと 2 個まで（3 連目は在庫切れで出ない）
  const t = await api.createTarget(r.project_id, 'B')
  const out = await api.roll(r.project_id, r.gacha_set_ids.g1, { target_id: t.id, count: 3 })
  assert.equal(out.items.find((x) => x.prize_name === 'チェキ')?.count, 2)
})
