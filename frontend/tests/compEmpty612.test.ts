// #612 渡せる景品が 1 つも無いコンプは断らずに通すが、端末とデモはサーバーと同じく何も記録しない（中身の無い引きも pt も残さない）。
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { roll, toDraw } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha } from '../src/domain/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

test('端末: 渡す物が 0 個のコンプは断らず、pt は 0（サーバーの応答と同じ）', () => {
  const g = { local_id: 'g1', name: 'G', draw_mode: 'exhaustible_target', probability_mode: 'weight', pity_count: null, pity_rules: [],
    pt: { pt_per_roll: null, bundles: [], comp_pt: 5000, haipos_free_rolls: null },
    prizes: [{ local_id: 'A', name: 'A', tag_local_id: null, weight: 1, is_lose: false, lose_message: null, stock_quantity: null }] } as Gacha
  const ws = emptyWorkspace()
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'A' })
  const first = roll(ws, g, 'l1', { mode: 'comp' })
  assert.equal(first.pt_spent, 5000)
  ws.draws.push(toDraw(first, g.local_id, 'l1', 'd1'))
  const o = roll(ws, g, 'l1', { mode: 'comp' })
  assert.equal(o.results.length, 0)
  assert.equal(o.pt_spent, 0)
})

test('端末の回す画面は、結果が 0 個の引きを記録しない', () => {
  const src = readFileSync(new URL('../src/views/GachaRun.vue', import.meta.url), 'utf8')
  const body = src.slice(src.indexOf('function draw('), src.indexOf('\n}\n', src.indexOf('function draw(')))
  assert.match(body, /const drawId = trial\.value \|\| o\.results\.length === 0 \? null : uid\('d'\)/)
  assert.match(body, /if \(drawId\) addDraw\(/)
})

test('デモ: 渡す物が 0 個のコンプは、引きも使った pt も残さない', async () => {
  const s = await api.createSet(10, { name: 'コンプ', draw_mode: 'exhaustible_target', comp_pt: 5000 })
  await api.addPrize(10, s.id, { name: 'A', weight: 1 })
  const t = await api.createTarget(10, '試す人')
  await api.roll(10, s.id, { target_id: t.id, count: 1 })
  const ptOf = async () => (await api.listTargets(10)).find((x) => x.id === t.id)!.total_pt_spent
  const before = await ptOf()
  const rollsBefore = (await api.getSet(10, s.id)).roll_count
  const r = await api.roll(10, s.id, { target_id: t.id, comp: true })
  assert.equal(r.total_rolls, 0)
  assert.equal(r.draw_id, null)
  assert.equal(r.pt_spent, 0)
  assert.equal(await ptOf(), before, '使った pt がコンプの分だけ増えた')
  assert.equal((await api.getSet(10, s.id)).roll_count, rollsBefore)
  const saved = JSON.parse(store.get('gachabox-demo:server:v2')!) as { draws: { gacha_set_id: number }[] }
  assert.equal(saved.draws.filter((d) => d.gacha_set_id === s.id).length, 1, '中身の無い引きができた')
})
