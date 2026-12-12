// 受け取りページの画像の削除が失敗した時は、一覧から消さずにエラーを出す（#516）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { paid } from '../src/api/paid.ts'
import { ApiError } from '../src/api/types.ts'

async function withFetch(res: () => Response, fn: () => Promise<void>) {
  const orig = globalThis.fetch
  globalThis.fetch = (async () => res()) as typeof fetch
  try { await fn() } finally { globalThis.fetch = orig }
}

test('削除できた時（204）は本文を読まずに終わる', async () => {
  await withFetch(() => new Response(null, { status: 204 }), async () => {
    assert.equal(await paid.deleteDesignImage(1), undefined)
  })
})

test('削除できなかった時は ApiError を投げる', async () => {
  await withFetch(() => new Response('{"detail":"画像が見つかりません"}', { status: 404 }), async () => {
    await assert.rejects(paid.deleteDesignImage(1), (e) => e instanceof ApiError && e.status === 404 && e.message === '画像が見つかりません')
  })
})

test('通信できない時も ApiError を投げる', async () => {
  const orig = globalThis.fetch
  globalThis.fetch = (async () => { throw new TypeError('network') }) as typeof fetch
  try { await assert.rejects(paid.deleteDesignImage(1), (e) => e instanceof ApiError && e.status === 0) } finally { globalThis.fetch = orig }
})

test('画面は削除が失敗したら一覧から消さずにエラーを出す', () => {
  const v = readFileSync(new URL('../src/views/account/Design.vue', import.meta.url), 'utf8')
  const fn = v.slice(v.indexOf('async function removeImage'), v.indexOf('</script>'))
  assert.match(fn, /try \{ await paid\.deleteDesignImage\(id\) \} catch \(e\) \{ toast\([^)]*\); return \}/)
  assert.ok(fn.indexOf('deleteDesignImage') < fn.indexOf('images.value = images.value.filter'))
})
