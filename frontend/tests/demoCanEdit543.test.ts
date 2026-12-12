// #543: デモ（mock.ts）は引いた後のガチャでも can_edit: true を返し、重みの変更・景品の追加・削除を断らない（サーバーは断る）
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

async function drawn() {
  const s = await api.createSet(10, { name: '引いた後' })
  const a = await api.addPrize(10, s.id, { name: 'A', weight: 10 })
  const b = await api.addPrize(10, s.id, { name: 'B', weight: 10 })
  const t = await api.createTarget(10, '引いた人')
  await api.roll(10, s.id, { target_id: t.id, count: 3 })
  return { s, a, b, t }
}
const refused = (msg: string) => (e: { status: number; message: string }) => e.status === 400 && e.message === msg

test('引く前のガチャは can_edit が true、引いた後は false（サーバーは not has_rolls）', async () => {
  const s = await api.createSet(10, { name: '引く前' })
  await api.addPrize(10, s.id, { name: 'A', weight: 10 })
  assert.equal((await api.getSet(10, s.id)).can_edit, true)
  const { s: d } = await drawn()
  const g = await api.getSet(10, d.id)
  assert.equal(g.has_rolls, true)
  assert.equal(g.can_edit, false)
})

test('引いた後のガチャの景品の確率に効く欄は変えられない（サーバーと同じ 400 と文言）', async () => {
  const { s, a } = await drawn()
  const msg = '既にガチャ実行履歴があるため景品を編集できません'
  await assert.rejects(api.updatePrize(10, s.id, a.id, { weight: 500 }), refused(msg))
  await assert.rejects(api.updatePrize(10, s.id, a.id, { is_lose: true }), refused(msg))
  await assert.rejects(api.updatePrize(10, s.id, a.id, { tag_id: null }), refused(msg))
  await assert.rejects(api.updatePrize(10, s.id, a.id, { is_pickup: true }), refused(msg))
  const g = await api.getSet(10, s.id)
  assert.equal(g.prizes.find((p) => p.id === a.id)!.weight, 10)
})

test('引いた後も確率に効かない欄（名前・説明・ハズレの文言・コンプの対象）は直せる', async () => {
  const { s, a } = await drawn()
  const p = await api.updatePrize(10, s.id, a.id, { name: 'A2', description: 'せつめい', lose_message: null, comp_eligible: false })
  assert.equal(p.name, 'A2')
  assert.equal((await api.getSet(10, s.id)).prizes.find((x) => x.id === a.id)!.name, 'A2')
})

test('引いた後のガチャの景品は消せない（サーバーと同じ 400 と文言）', async () => {
  const { s, a } = await drawn()
  await assert.rejects(api.removePrize(10, s.id, a.id), refused('既にガチャ実行履歴があるため景品を削除できません'))
  assert.equal((await api.getSet(10, s.id)).prizes.length, 2)
})

test('引いた後か終えたガチャには景品を足せない（サーバーと同じ 400 と文言）', async () => {
  const msg = '終了したか、もう回したガチャには景品を追加できません。複製して新しいガチャを作ってください'
  const { s } = await drawn()
  await assert.rejects(api.addPrize(10, s.id, { name: 'C', weight: 1 }), refused(msg))
  const f = await api.createSet(10, { name: '終えた' })
  await api.addPrize(10, f.id, { name: 'A', weight: 1 })
  await api.reopenSet(10, f.id) // 下書きは終えられないので有効にしてから
  await api.finishSet(10, f.id)
  await assert.rejects(api.addPrize(10, f.id, { name: 'C', weight: 1 }), refused(msg))
})
