// #544: デモ（mock.ts）は景品の重み 0 を 1 に直す。サーバーは 0 以上の整数を受け付ける（schemas/gacha.py、ge=0。0 = ふだんは出ない）
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { emptyWorkspace, fromTemplate } from '../src/domain/templates.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

test('重み 0 の景品を足すと 0 のまま', async () => {
  const s = await api.createSet(10, { name: '重み0' })
  const p = await api.addPrize(10, s.id, { name: 'Z', weight: 0 })
  assert.equal(p.weight, 0)
  assert.equal((await api.getSet(10, s.id)).prizes.find((x) => x.id === p.id)!.weight, 0)
})

test('重みを 0 に直すと 0 のまま', async () => {
  const s = await api.createSet(10, { name: '重み0' })
  const p = await api.addPrize(10, s.id, { name: 'Z', weight: 5 })
  const q = await api.updatePrize(10, s.id, p.id, { weight: 0 })
  assert.equal(q.weight, 0)
  assert.equal((await api.getSet(10, s.id)).prizes.find((x) => x.id === p.id)!.weight, 0)
})

test('重み 0 の景品はデモの通常の抽選で出ない', async () => {
  const s = await api.createSet(10, { name: '重み0' })
  await api.addPrize(10, s.id, { name: 'A', weight: 10 })
  await api.addPrize(10, s.id, { name: 'Z', weight: 0 })
  const t = await api.createTarget(10, '引いた人')
  const r = await api.roll(10, s.id, { target_id: t.id, count: 50 })
  assert.deepEqual(r.items.map((x) => x.prize_name), ['A'])
})

test('重みは 0 以上の整数だけ（サーバーと同じく、負の数・小数は 422 で断る）', async () => {
  const s = await api.createSet(10, { name: '重み' })
  const p = await api.addPrize(10, s.id, { name: 'A', weight: 3 })
  for (const w of [-1, 1.5]) {
    await assert.rejects(api.addPrize(10, s.id, { name: 'B', weight: w }), (e: { status: number }) => e.status === 422)
    await assert.rejects(api.updatePrize(10, s.id, p.id, { weight: w }), (e: { status: number }) => e.status === 422)
  }
  assert.equal((await api.getSet(10, s.id)).prizes.length, 1)
  assert.equal((await api.getSet(10, s.id)).prizes[0].weight, 3)
})

test('端末のガチャの取り込みも重み 0 を 0 のまま入れる（0 より大きい重みは localImportBody と同じく 100 倍して最小 1）', async () => {
  const ws = emptyWorkspace()
  const g = fromTemplate('blank')
  g.prizes = [
    { local_id: 'pz', name: 'Z', tag_local_id: 't-r', weight: 0, is_lose: false, lose_message: null, stock_quantity: null },
    { local_id: 'pa', name: 'A', tag_local_id: 't-r', weight: 2.5, is_lose: false, lose_message: null, stock_quantity: null },
    { local_id: 'pb', name: 'B', tag_local_id: 't-r', weight: 0.001, is_lose: false, lose_message: null, stock_quantity: null },
  ]
  ws.gachas.push(g)
  const r = await api.importLocal(ws)
  const set = await api.getSet(r.project_id, r.gacha_set_ids[g.local_id])
  assert.deepEqual(set.prizes.map((p) => [p.name, p.weight]), [['Z', 0], ['A', 250], ['B', 1]])
})
