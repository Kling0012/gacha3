// 下書きのガチャでテストで引いても公開にしない（#449）
import { test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { http } = await import('../src/api/http.ts')

async function record(run: () => Promise<unknown>) {
  const calls: string[] = []
  const orig = globalThis.fetch
  globalThis.fetch = (async (u: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? 'GET'} ${u}`)
    const body = String(u).endsWith('/7') ? '{"id":7,"status":"draft"}' : '{"items":[],"target_id":1,"target_name":"A","gacha_set_id":7,"gacha_set_name":"G"}'
    return new Response(body, { status: 200 })
  }) as typeof fetch
  try { await run() } finally { globalThis.fetch = orig }
  return calls
}

test('テストで引く: 下書きでも /activate を送らず、/test-roll だけを送る', async () => {
  const calls = await record(() => http.testRoll(3, 7, { target_id: 1, count: 1 }))
  assert.deepEqual(calls, ['POST /api/projects/3/gacha-sets/7/test-roll'])
})

test('本番で引く: 下書きなら今まで通り先に有効にしてから引く', async () => {
  const calls = await record(() => http.roll(3, 7, { target_id: 1, count: 1 }))
  assert.deepEqual(calls, ['GET /api/projects/3/gacha-sets/7', 'POST /api/projects/3/gacha-sets/7/activate', 'POST /api/projects/3/gacha-sets/7/roll'])
})
