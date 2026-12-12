// デモの抽選をサーバーと合わせる: コンプの対象外を渡さない、ピックアップの倍率を重みに入れる（#515）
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
  const s = await api.createSet(10, { name: 'コンプ', comp_pt: 1000, pickup_rate: 500 })
  const a = await api.addPrize(10, s.id, { name: 'A', weight: 1 })
  const b = await api.addPrize(10, s.id, { name: 'B', weight: 1 })
  const t = await api.createTarget(10, '試す人')
  return { s, a, b, t }
}

test('コンプの対象外の景品はデモのコンプでも渡さない', async () => {
  const { s, a, b, t } = await setup()
  await api.updatePrize(10, s.id, a.id, { comp_eligible: false })
  const r = await api.testRoll(10, s.id, { target_id: t.id, comp: true })
  assert.deepEqual(r.items.map((x) => x.prize_id), [b.id])
})
