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

test('引いた記録が履歴・受け取りページ・天井の数えに入る', async () => {
  const { ws, a } = ws2()
  const [p0, p1, p2] = a.prizes
  ws.draws.unshift(draw(a.local_id, 'l1', [p0.local_id, p1.local_id], { at: at(1) }))
  ws.draws.unshift(draw(a.local_id, 'l1', [p2.local_id, p2.local_id, null], { at: at(2), paid_rolls: 2, haipos_rolls: 1, results: [
    { prize_local_id: p2.local_id, is_pity: false }, { prize_local_id: p2.local_id, is_pity: false }, { prize_local_id: null, is_pity: true }] }))
  const r = await api.importLocal(ws)
  const pid = r.project_id, sid = r.gacha_set_ids[a.local_id], tid = r.target_ids.l1
  const set = await api.getSet(pid, sid)
  assert.equal(set.has_rolls, true)
  assert.equal(set.can_edit, false)
  const h = await api.history(pid, { gacha_set_id: sid })
  // 古い順に番号が振られる（端末は新しい順に持つ）。履歴は新しい順
  // 好きな物と交換の権利は記録に入れず交換待ちにする（サーバーの import_local_project と同じ、#706）
  assert.deepEqual(h.items.map((x) => [x.prize_name, x.roll_number]), [[p2.name, 4], [p2.name, 3], [p1.name, 2], [p0.name, 1]])
  assert.deepEqual((await api.pityGrants(pid, sid)).map((g) => [g.target_id, g.status]), [[tid, 'pending']])
  const prog = await api.progress(pid, sid, tid)
  assert.equal(prog.rolls, 4) // 有料の連数（配ポスは数えない）
  assert.equal(prog.pt_spent, 1500)
  // 受け取りページ: 当たりの景品が名前のテキストで出る（サーバーの with_text_prizes）
  const t = (await api.listTargets(pid)).find((x) => x.id === tid)!
  const page = await api.dlPage(t.dl_url!.split('/').pop()!)
  assert.deepEqual(page.text_entries.map((x) => x.original_name).sort(), [p0.name, p1.name, p2.name].sort())
})

test('消した景品の結果は記録から外し、有料の連数は累計に移す（localImportBody / importRecords と同じ形）', async () => {
  const { ws, a } = ws2()
  const [p0, p1] = a.prizes
  ws.draws.unshift(draw(a.local_id, 'l1', [p0.local_id, p1.local_id], { at: at(1) }))
  ws.draws.unshift(draw(a.local_id, 'l2', [p1.local_id], { at: at(2) }))
  a.prizes = a.prizes.filter((p) => p.local_id !== p1.local_id) // 引いた後に景品を消した
  const r = await api.importLocal(ws)
  const pid = r.project_id, sid = r.gacha_set_ids[a.local_id]
  const h = await api.history(pid, { gacha_set_id: sid })
  assert.deepEqual(h.items.map((x) => x.prize_name), [p0.name])
  assert.equal((await api.progress(pid, sid, r.target_ids.l1)).rolls, 2)
  const l2 = await api.progress(pid, sid, r.target_ids.l2)
  assert.equal(l2.rolls, 1)
  assert.equal(l2.pt_spent, 300) // 記録ごと無くなった回の pt も累計へ
})

test('記録から消えた分の累計（tallies）も数えに入り、引切の残りと抽選済みの印に効く', async () => {
  const ws = emptyWorkspace()
  const g = fromTemplate('real')
  g.draw_mode = 'exhaustible_target'
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'あお' })
  ws.tallies = { [g.local_id]: { l1: { rolls: 7, paid: 6, pt: 3000, haipos: 1, prizes: { [g.prizes[0].local_id]: 1 } } } }
  const r = await api.importLocal(ws)
  const pid = r.project_id, sid = r.gacha_set_ids[g.local_id], tid = r.target_ids.l1
  const set = await api.getSet(pid, sid)
  assert.equal(set.has_rolls, true) // 開始値だけのガチャも抽選済み（roll_store.sets_with_rolls）
  assert.equal(set.roll_count, 0) // 表示の連数には足さない
  const prog = await api.progress(pid, sid, tid)
  assert.equal(prog.rolls, 6)
  assert.equal(prog.pt_spent, 3000)
  assert.deepEqual(prog.owned_prize_ids, [set.prizes[0].id])
  assert.equal(prog.remaining, g.prizes.length - 1)
  // 引いた後は確率に効く欄を変えられない
  await assert.rejects(api.addPrize(pid, sid, { name: 'X', weight: 1 }), (e: { status: number }) => e.status === 400)
})

test('取り込んだガチャを消すと累計も消える', async () => {
  const ws = emptyWorkspace()
  const g = fromTemplate('real')
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'あお' })
  ws.tallies = { [g.local_id]: { l1: { rolls: 2, paid: 2, pt: 1000, haipos: 0, prizes: {} } } }
  const r = await api.importLocal(ws)
  const sid = String(r.gacha_set_ids[g.local_id])
  const saved = () => JSON.parse(store.get('gachabox-demo:server:v2')!).tallies ?? {}
  assert.ok(sid in saved())
  await api.deleteSet(r.project_id, r.gacha_set_ids[g.local_id])
  assert.ok(!(sid in saved()))
})
