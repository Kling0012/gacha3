// #610 デモのガチャの複製: サーバー（copy_gacha_set、#581・#383）は天井の「この景品」「〜以上」を複製した景品・レアリティへ付け替え、同じイベントの複製ではメンバーごとのファイルも写す。デモは元を指したまま・写さなかった
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')
beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

test('「この景品」を渡す天井のあるガチャを複製すると、複製の天井は複製した景品を指して渡す（サーバー #581 と同じ）', async () => {
  const g = await api.createSet(10, { name: '元' })
  await api.addPrize(10, g.id, { name: 'ハズレ', weight: 1, is_lose: true })
  const sp = await api.addPrize(10, g.id, { name: 'とっておき', weight: 0 })
  await api.updateSet(10, g.id, { pity_rules: [{ type: 'total_count', n: 1, quantity: 1, reward: { kind: 'prize', prize_id: sp.id } }] })
  const c = await api.copySet(10, g.id, {})
  const copied = await api.getSet(10, c.id)
  const cp = copied.prizes.find((p) => p.name === 'とっておき')!
  assert.deepEqual(copied.pity_rules[0].reward, { kind: 'prize', prize_id: cp.id })
  const t = await api.createTarget(10, '引く人')
  const r = await api.roll(10, c.id, { target_id: t.id, count: 1 })
  assert.ok(r.items.some((x) => x.prize_name === 'とっておき'), JSON.stringify(r.items.map((x) => x.prize_name)))
  // 元のガチャの決まりは元の景品のまま
  assert.deepEqual((await api.getSet(10, g.id)).pity_rules[0].reward, { kind: 'prize', prize_id: sp.id })
})

test('「〜以上」の天井のあるガチャを複製すると複製のレアリティを指し、元を消しても複製の天井はその景品を渡す', async () => {
  const g = await api.createSet(10, { name: '元' })
  const tags = await api.listTags(10, g.id)
  const top = [...tags].sort((a, b) => b.sort_order - a.sort_order)[0]
  await api.addPrize(10, g.id, { name: 'ハズレ', weight: 1, is_lose: true })
  await api.addPrize(10, g.id, { name: 'SR の景品', weight: 0, tag_id: top.id })
  await api.updateSet(10, g.id, { pity_rules: [{ type: 'total_count', n: 1, quantity: 1, reward: { kind: 'tag_at_least', tag_id: top.id } }] })
  const c = await api.copySet(10, g.id, {})
  const ctop = (await api.listTags(10, c.id)).find((t) => t.name === top.name)!
  assert.deepEqual((await api.getSet(10, c.id)).pity_rules[0].reward, { kind: 'tag_at_least', tag_id: ctop.id })
  await api.deleteSet(10, g.id)
  const t = await api.createTarget(10, '引く人')
  const r = await api.roll(10, c.id, { target_id: t.id, count: 1 })
  assert.ok(r.items.some((x) => x.prize_name === 'SR の景品'), JSON.stringify(r.items.map((x) => x.prize_name)))
})

test('メンバーごとのファイルを付けた景品のあるガチャを同じイベントで複製すると、複製の景品にも付く（サーバー #383 と同じ）', async () => {
  const g = await api.createSet(10, { name: '元' })
  const f1 = await api.createTextFile(10, { label: 'ふつうの', content: 'a' })
  const f2 = await api.createTextFile(10, { label: 'この人だけの', content: 'b' })
  const p = await api.addPrize(10, g.id, { name: '景品', weight: 1, file_id: f1.id })
  const t = await api.createTarget(10, '特別な人')
  await api.setPrizeOverride(10, g.id, p.id, t.id, f2.id)
  const c = await api.copySet(10, g.id, {})
  const cp = (await api.getSet(10, c.id)).prizes[0]
  const rows = await api.listPrizeOverrides(10, c.id, cp.id)
  assert.deepEqual(rows.map((x) => [x.target_id, x.file_id]), [[t.id, f2.id]])
  // 元の景品の分はそのまま
  assert.equal((await api.listPrizeOverrides(10, g.id, p.id)).length, 1)
})

test('別のイベントへ写す時も天井は写した景品を指すが、メンバーごとのファイルは写さない（メンバーが違う、サーバーの copy_loaded_set_across と同じ）', async () => {
  const g = await api.createSet(10, { name: '元' })
  const f1 = await api.createTextFile(10, { label: 'ふつうの', content: 'a' })
  const f2 = await api.createTextFile(10, { label: 'この人だけの', content: 'b' })
  const sp = await api.addPrize(10, g.id, { name: 'とっておき', weight: 1, file_id: f1.id })
  await api.updateSet(10, g.id, { pity_rules: [{ type: 'total_count', n: 1, quantity: 1, reward: { kind: 'prize', prize_id: sp.id } }] })
  const t = await api.createTarget(10, '特別な人')
  await api.setPrizeOverride(10, g.id, sp.id, t.id, f2.id)
  const other = await api.createProject({ name: '別のイベント' })
  const c = await api.copySet(other.id, g.id, {})
  const copied = await api.getSet(other.id, c.id)
  assert.equal(c.project_id, other.id)
  assert.deepEqual(copied.pity_rules[0].reward, { kind: 'prize', prize_id: copied.prizes[0].id })
  assert.equal((await api.listPrizeOverrides(other.id, c.id, copied.prizes[0].id)).length, 0)
})
