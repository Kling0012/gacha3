// #450: パスワードの再設定の応答は既にログイン済み（Cookie と user）。もう一度ログインを送らない。
import { test } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { http } = await import('../src/api/http.ts')

const body = { email: 'user@example.com', code: '123456', new_password: 'password1234' }

test('#450 再設定: 応答の user を返し、ログインを送り直さない', async () => {
  const calls: string[] = []
  const orig = globalThis.fetch
  globalThis.fetch = (async (u: string) => {
    calls.push(String(u))
    return new Response(JSON.stringify({ access_token: 'example-token', token_type: 'bearer', user: { id: 7, email: body.email, username: 'u' } }), { status: 200 })
  }) as typeof fetch
  try {
    const u = await http.resetPassword(body)
    assert.equal(u.id, 7)
    assert.equal(u.email, body.email)
  } finally { globalThis.fetch = orig }
  assert.deepEqual(calls, ['/api/auth/reset-password'])
})

test('#450 再設定: 失敗した時もログインを送らない（上限で 429 にしない）', async () => {
  const calls: string[] = []
  const orig = globalThis.fetch
  globalThis.fetch = (async (u: string) => {
    calls.push(String(u))
    return new Response(JSON.stringify({ detail: '無効な認証コードです' }), { status: 400 })
  }) as typeof fetch
  try {
    await assert.rejects(http.resetPassword(body), /無効な認証コードです/)
  } finally { globalThis.fetch = orig }
  assert.deepEqual(calls, ['/api/auth/reset-password'])
})
