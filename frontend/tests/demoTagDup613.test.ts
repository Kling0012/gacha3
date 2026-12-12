// #613 デモのレアリティ: サーバーは同じガチャの中で同じ名前のレアリティを「タグ『SR』は既に存在します」(400) で断る。デモは足せてしまい、名前を同じにも変えられた
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')
beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

test('同じガチャに同じ名前のレアリティを足すとサーバーと同じ 400・同じ文言で断る', async () => {
  const g = await api.createSet(10, { name: 'G' })
  const tags = await api.listTags(10, g.id)
  const name = tags[0].name
  await assert.rejects(api.createTag(10, { name, color: '#123456', sort_order: 9, gacha_set_id: g.id }),
    (e: any) => e.status === 400 && e.message === `タグ「${name}」は既に存在します`)
  assert.equal((await api.listTags(10, g.id)).filter((t) => t.name === name).length, 1)
})

test('別のガチャなら同じ名前のレアリティを足せる（サーバーもガチャごとに見る）', async () => {
  const g = await api.createSet(10, { name: 'G' })
  const h = await api.createSet(10, { name: 'H' })
  await api.createTag(10, { name: '限定', color: '#123456', sort_order: 9, gacha_set_id: g.id })
  const t = await api.createTag(10, { name: '限定', color: '#123456', sort_order: 9, gacha_set_id: h.id })
  assert.equal(t.name, '限定')
})

test('レアリティの名前を同じガチャの別のレアリティと同じにするとサーバーと同じ 400・同じ文言で断る', async () => {
  const g = await api.createSet(10, { name: 'G' })
  const [a, b] = await api.listTags(10, g.id)
  await assert.rejects(api.updateTag(10, b.id, { name: a.name }),
    (e: any) => e.status === 400 && e.message === `タグ「${a.name}」は既に存在します`)
  assert.equal((await api.listTags(10, g.id)).find((t) => t.id === b.id)?.name, b.name)
})

test('自分の名前のままの更新や色だけの更新は通る', async () => {
  const g = await api.createSet(10, { name: 'G' })
  const [a] = await api.listTags(10, g.id)
  const t = await api.updateTag(10, a.id, { name: a.name, color: '#000000' })
  assert.equal(t.color, '#000000')
})
