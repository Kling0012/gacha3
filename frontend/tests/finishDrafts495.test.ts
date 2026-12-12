// ガチャを終える時に下書きを終えない（#495）。デモの偽サーバーもサーバーと同じ動きにする
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

test('ガチャをすべて終了: 下書きは下書きのまま、元に戻す対象にも入らない', async () => {
  const s = await api.createSet(10, { name: '下書き' })
  const r = await api.finishProject(10)
  assert.ok(!r.gacha_set_ids.includes(s.id))
  assert.equal((await api.getSet(10, s.id)).status, 'draft')
})

test('このガチャを終了: 下書きは断る', async () => {
  const s = await api.createSet(10, { name: '下書き' })
  await assert.rejects(api.finishSet(10, s.id), (e: unknown) => (e as { status?: number }).status === 400)
  assert.equal((await api.getSet(10, s.id)).status, 'draft')
})

test('画面の「このガチャを終了」は有効なガチャにだけ出す', () => {
  const src = readFileSync(new URL('../src/views/account/SetEdit.vue', import.meta.url), 'utf8')
  assert.match(src, /<button v-if="g\.status === 'active'" class="btn" type="button" @click="finish">このガチャを終了<\/button>/)
})
