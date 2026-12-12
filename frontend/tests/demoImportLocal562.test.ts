// #562: デモ（mock.ts）の端末のガチャの取り込みを、サーバー（services/project.py import_local_project）にそろえる。
// レアリティは取り込むガチャごとに写す・景品のあるガチャは有効で作る・引いた記録と累計も入れる（消した景品の結果は localImportBody と同じく外して累計へ）
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { emptyWorkspace, fromTemplate } from '../src/domain/templates.ts'
import type { Draw, Workspace } from '../src/domain/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

const at = (min: number) => new Date(Date.UTC(2026, 11, 1, 12, min)).toISOString()
function draw(g: string, l: string, prizeIds: (string | null)[], o: Partial<Draw> = {}): Draw {
  return { local_id: `d${Math.random()}`, gacha_local_id: g, listener_local_id: l, kind: 'normal', pt_spent: 300 * prizeIds.length, paid_rolls: prizeIds.length, haipos_rolls: 0, at: at(0),
    results: prizeIds.map((p) => ({ prize_local_id: p, is_pity: false })), ...o }
}
function ws2(): { ws: Workspace; a: ReturnType<typeof fromTemplate>; b: ReturnType<typeof fromTemplate> } {
  const ws = emptyWorkspace()
  const a = fromTemplate('digital'), b = fromTemplate('real')
  ws.gachas.push(a, b)
  ws.listeners.push({ local_id: 'l1', name: 'あお' }, { local_id: 'l2', name: 'みるく' })
  return { ws, a, b }
}

test('レアリティは取り込むガチャごとに写り、景品と天井はそのガチャのレアリティを指す', async () => {
  const { ws, a, b } = ws2()
  const r = await api.importLocal(ws)
  const ids = new Set<number>()
  for (const g of [a, b]) {
    const sid = r.gacha_set_ids[g.local_id]
    const tags = await api.listTags(r.project_id, sid)
    assert.deepEqual(tags.map((t) => t.name), ['SSR', 'SR', 'R', 'N'])
    assert.ok(tags.every((t) => t.gacha_set_id === sid))
    for (const t of tags) { assert.ok(!ids.has(t.id), '別のガチャとレアリティを分け合っている'); ids.add(t.id) }
    const set = await api.getSet(r.project_id, sid)
    for (const p of set.prizes) if (!p.is_lose) assert.ok(tags.some((t) => t.id === p.tag_id), `景品 ${p.name} のレアリティがこのガチャに無い`)
    for (const rule of set.pity_rules) if (rule.reward.kind === 'tag_at_least') { const tid = rule.reward.tag_id; assert.ok(tags.some((t) => t.id === tid), '天井のレアリティがこのガチャに無い') }
  }
  // イベント全体のレアリティ（ガチャに分ける前の残り）は作らない
  assert.equal((await api.listTags(r.project_id)).filter((t) => t.gacha_set_id == null).length, 0)
})

test('ガチャが 1 つも無ければ、レアリティはイベントの物として残る（サーバーと同じ）', async () => {
  const ws = emptyWorkspace()
  const r = await api.importLocal(ws)
  const tags = await api.listTags(r.project_id)
  assert.deepEqual(tags.map((t) => [t.name, t.gacha_set_id ?? null]), [['SSR', null], ['SR', null], ['R', null], ['N', null]])
})

test('景品のあるガチャは有効で、景品 0 個のガチャは下書きで取り込む（サーバーの activate）', async () => {
  const ws = emptyWorkspace()
  const a = fromTemplate('digital'), blank = fromTemplate('blank')
  ws.gachas.push(a, blank)
  const r = await api.importLocal(ws)
  assert.equal((await api.getSet(r.project_id, r.gacha_set_ids[a.local_id])).status, 'active')
  assert.equal((await api.getSet(r.project_id, r.gacha_set_ids[blank.local_id])).status, 'draft')
})
