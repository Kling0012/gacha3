// デモ（mock.ts）の景品の表示順（#275）: 本物の API と同じ形・同じ断り方
import { test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')
await api.login({ email: 'demo@example.com', password: 'password1234' })
const pid = (await api.myProjects())[0].id
const [a, b] = (await api.listSets(pid)).filter((s) => s.prizes.length > 1)
const ids = (s: { prizes: { id: number }[] }) => s.prizes.map((p) => p.id)
const status = (code: number) => (e: { status?: number }) => e.status === code

test('並べ替えた順でガチャを返し、読み直しても同じ順', async () => {
  assert.equal(typeof api.reorderPrizes, 'function')
  const want = ids(a).reverse()
  assert.deepEqual(ids(await api.reorderPrizes(pid, a.id, want)), want)
  assert.deepEqual(ids(await api.getSet(pid, a.id)), want)
})

test('過不足のある並びは 422、他のガチャの景品は 404 で、並びは変えない', async () => {
  const now = ids(await api.getSet(pid, a.id))
  await assert.rejects(api.reorderPrizes(pid, a.id, now.slice(1)), status(422))
  await assert.rejects(api.reorderPrizes(pid, a.id, [...now, now[0]]), status(422))
  await assert.rejects(api.reorderPrizes(pid, a.id, [...now.slice(1), ids(b)[0]]), status(404))
  assert.deepEqual(ids(await api.getSet(pid, a.id)), now)
})
