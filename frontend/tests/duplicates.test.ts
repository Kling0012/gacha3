// 被り（当たり − 当たりの景品の種類、ハズレは数えない）。サーバーと同じ数え方をデモ（ローカルモード）でもする（#373）
import { test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

test('デモ: メンバーごとの被りの合計がガチャの被りになる（ハズレは数えない）', async () => {
  await api.login({ email: 'demo@example.com', password: 'password1234' })
  const pid = (await api.myProjects())[0].id
  const perSet = new Map<number, number>()
  for (const t of await api.listTargets(pid)) {
    const hist = await api.dlHistory(t.dl_url!.split('/dl/')[1])
    for (const s of hist.sets) {
      assert.equal(s.duplicates, s.wins - s.distinct_prizes)
      assert.ok(s.duplicates >= 0 && s.distinct_prizes <= s.wins)
      perSet.set(s.gacha_set_id, (perSet.get(s.gacha_set_id) ?? 0) + s.duplicates)
    }
  }
  const sets = await api.listSets(pid)
  assert.ok(sets.some((s) => s.duplicate_count > 0), 'デモに被りのあるガチャが無い')
  for (const s of sets) assert.equal(s.duplicate_count, perSet.get(s.id) ?? 0)
})
