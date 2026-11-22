// デモ（mock.ts）のダッシュボードの発注原価・利益（B-6、2026-11-22）。原価を入れるまで出ない、率が空なら原価だけ。
import { test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

test('原価を入れるまで出ない → 原価の合計 → 率で売上・利益', async () => {
  await api.login({ email: 'demo@example.com', password: 'password1234' })
  const pid = (await api.myProjects())[0].id
  const set = (await api.listSets(pid)).find((s) => s.draw_mode === 'repeatable' && s.status === 'active' && s.prizes.some((p) => p.file_id != null))!
  const prize = set.prizes.find((p) => p.file_id != null)!
  const t = (await api.listTargets(pid))[0]
  const r = await api.roll(pid, set.id, { target_id: t.id, count: 10 })
  assert.equal((await api.dashboard(pid)).cost, null)

  await api.updateFileCost(pid, prize.file_id!, 200)
  let d = await api.dashboard(pid)
  const got = d.cost!.cost_yen / 200
  assert.ok(got >= (r.items.find((x) => x.prize_id === prize.id)?.count ?? 0))
  assert.deepEqual(d.cost, { cost_yen: got * 200, pt_yen_rate: null, sales_yen: null, profit_yen: null, margin: null })

  await api.updateFileCost(pid, prize.file_id!, 0)
  assert.equal((await api.dashboard(pid)).cost!.cost_yen, 0)  // 0 円も入れた扱い
  await api.updateFileCost(pid, prize.file_id!, 200)
  await api.setPtYenRate(1.5)
  d = await api.dashboard(pid)
  const sales = Math.round(d.pt_total * 1.5)
  assert.equal(d.cost!.sales_yen, sales)
  assert.equal(d.cost!.profit_yen, sales - got * 200)

  await api.updateFileCost(pid, prize.file_id!, null)
  assert.equal((await api.dashboard(pid)).cost, null)
})
