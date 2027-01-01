// #706 デモで「好きな物と交換」の天井が交換待ちにならず、景品の無い 1 連として結果と記録に入っていた。
// サーバー（gacha_engine.roll_gacha・create_choice_pity_grant・choose_pity_grant）と同じく、交換の権利は引いた結果にも記録にも入れず、
// 交換待ち（GET …/pity-grants?status=pending）として持つ。選ぶと、選んだ景品を天井の 1 行の引き（累計の連数には数えない）として足す。
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha } from '../src/domain/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

const choice = (n = 1) => [{ type: 'every_n' as const, n, quantity: 1, reward: { kind: 'choice' as const } }]
const status = (code: number) => (e: { status: number }) => e.status === code

async function setup(draw_mode: 'repeatable' | 'exhaustible_target' = 'repeatable') {
  const f = await api.createTextFile(10, { label: 'Aのファイル', content: 'a', stock_quantity: 5 })
  const s = await api.createSet(10, { name: '交換', draw_mode, pity_enabled: true, pity_rules: choice() })
  const a = await api.addPrize(10, s.id, { name: 'A', weight: 1, file_id: f.id })
  const b = await api.addPrize(10, s.id, { name: 'B', weight: 1 })
  const lose = await api.addPrize(10, s.id, { name: 'ハズレ', weight: 0, is_lose: true })
  const t = await api.createTarget(10, '試す人')
  return { f, s, a, b, lose, t }
}

test('交換の天井は結果にも記録にも入らず、交換待ちが 1 件できる（サーバーと同じ）', async () => {
  const { s, t } = await setup()
  const r = await api.roll(10, s.id, { target_id: t.id, count: 1 })
  assert.equal(r.total_rolls, 1)
  assert.ok(r.items.every((x) => x.prize_id != null), '景品の無い行が結果に入っている')
  const grants = await api.pityGrants(10, s.id)
  assert.deepEqual(grants.map((g) => [g.gacha_set_id, g.target_id, g.status]), [[s.id, t.id, 'pending']])
  const h = await api.history(10, { gacha_set_id: s.id })
  assert.equal(h.total, 1, '交換の権利が履歴に 1 連として残っている')
  assert.equal((await api.progress(10, s.id, t.id)).rolls, 1)
})

test('景品を選ぶと、その人の天井の 1 行として受け取りページ・履歴に入り、交換待ちから消える。累計の連数には数えない', async () => {
  const { f, s, a, t } = await setup()
  await api.roll(10, s.id, { target_id: t.id, count: 1 })
  const stockBefore = (await api.listFiles(10)).items.find((x) => x.id === f.id)!.stock_quantity!
  const [g] = await api.pityGrants(10, s.id)
  await api.choosePityGrant(10, s.id, g.id, a.id)
  assert.deepEqual(await api.pityGrants(10, s.id), [])
  const h = await api.history(10, { gacha_set_id: s.id })
  assert.equal(h.total, 2)
  assert.deepEqual([h.items[0].prize_id, h.items[0].is_pity], [a.id, true])
  assert.ok((await api.dlPage(t.dl_token)).text_entries.some((x) => x.id === f.id), '選んだ景品が受け取りページに無い')
  assert.equal((await api.listFiles(10)).items.find((x) => x.id === f.id)!.stock_quantity, stockBefore - 1, 'ファイルの在庫が減っていない')
  const p = await api.progress(10, s.id, t.id)
  assert.equal(p.rolls, 1)
  assert.ok(p.owned_prize_ids.includes(a.id))
  // 済んだ権利はもう選べない
  await assert.rejects(api.choosePityGrant(10, s.id, g.id, a.id), status(409))
})

test('選べない景品・無い権利・在庫切れ・引切でもう出た景品は、サーバーと同じく断る', async () => {
  const { s, a, lose, t } = await setup('exhaustible_target')
  const r = await api.roll(10, s.id, { target_id: t.id, count: 1 })
  const [g] = await api.pityGrants(10, s.id)
  await assert.rejects(api.choosePityGrant(10, s.id, g.id, lose.id), status(422))
  const other = await api.createSet(10, { name: 'ほか' })
  const x = await api.addPrize(10, other.id, { name: 'X', weight: 1 })
  await assert.rejects(api.choosePityGrant(10, s.id, g.id, x.id), status(422))
  await assert.rejects(api.choosePityGrant(10, s.id, 99999, a.id), status(404))
  await assert.rejects(api.choosePityGrant(10, other.id, g.id, a.id), status(404))
  const drawn = r.items[0].prize_id!
  await assert.rejects(api.choosePityGrant(10, s.id, g.id, drawn), status(409))
  assert.equal((await api.pityGrants(10, s.id)).length, 1, '断った時に権利が済みになった')
})

test('在庫が 0 のファイルの景品は選べない', async () => {
  const { f, s, a, t } = await setup()
  await api.roll(10, s.id, { target_id: t.id, count: 1 })
  await api.updateFileStock(10, f.id, 0)
  const [g] = await api.pityGrants(10, s.id)
  await assert.rejects(api.choosePityGrant(10, s.id, g.id, a.id), status(422))
})

test('テストの抽選と、当たりが 1 つも無いガチャ（#572）では交換の権利を作らない', async () => {
  const { s, t } = await setup()
  const r = await api.testRoll(10, s.id, { target_id: t.id, count: 1 })
  assert.equal(r.total_rolls, 1)
  assert.deepEqual(await api.pityGrants(10, s.id), [])
  const loseOnly = await api.createSet(10, { name: 'ハズレだけ', draw_mode: 'repeatable', pity_enabled: true, pity_rules: choice() })
  await api.addPrize(10, loseOnly.id, { name: 'ハズレ', weight: 1, is_lose: true })
  const r2 = await api.roll(10, loseOnly.id, { target_id: t.id, count: 2 })
  assert.equal(r2.total_rolls, 2)
  assert.deepEqual(await api.pityGrants(10, loseOnly.id), [])
})

test('端末のガチャを取り込むと、交換の権利（景品の無い天井の行）は記録に入らず交換待ちになる（サーバーの import_local_project と同じ）', async () => {
  const ws = emptyWorkspace()
  const g = { local_id: 'g1', name: 'G', draw_mode: 'repeatable', probability_mode: 'weight', pity_count: null,
    pity_rules: [{ type: 'every_n', n: 1, quantity: 1, reward: { kind: 'choice' } }], pt: { pt_per_roll: null, bundles: [], comp_pt: null, haipos_free_rolls: null },
    prizes: [{ local_id: 'A', name: 'A', tag_local_id: null, weight: 1, is_lose: false, lose_message: null, stock_quantity: null }] } as Gacha
  ws.gachas.push(g); ws.listeners.push({ local_id: 'l1', name: 'あお' })
  ws.draws.push({ local_id: 'd1', gacha_local_id: 'g1', listener_local_id: 'l1', kind: 'count', pt_spent: 0, paid_rolls: 1, haipos_rolls: 0, at: new Date().toISOString(),
    results: [{ prize_local_id: 'A', is_pity: false }, { prize_local_id: null, is_pity: true, pity_rule_index: 0 }] })
  const r = await api.importLocal(ws)
  const sid = r.gacha_set_ids.g1
  const h = await api.history(r.project_id, { gacha_set_id: sid })
  assert.deepEqual(h.items.map((x) => x.prize_name), ['A'])
  const grants = await api.pityGrants(r.project_id, sid)
  assert.equal(grants.length, 1)
  const a = (await api.getSet(r.project_id, sid)).prizes[0]
  await api.choosePityGrant(r.project_id, sid, grants[0].id, a.id)
  assert.equal((await api.history(r.project_id, { gacha_set_id: sid })).total, 2)
})
