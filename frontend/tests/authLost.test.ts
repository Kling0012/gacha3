import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { loginTo, promptable, renewable } from '../src/domain/auth.ts'

test('認証切れ: リフレッシュで取り戻す口と、取り戻さない口（資格情報を送る口）', () => {
  for (const p of ['/api/projects', '/api/auth/me', '/api/auth/passkeys', '/api/auth/identities', '/api/auth/admin/users', '/api/auth/invitations', '/api/plan', '/api/design-images/3'])
    assert.equal(renewable(p), true, p)
  for (const p of ['/api/auth/refresh', '/api/auth/login', '/api/auth/register', '/api/auth/logout', '/api/auth/registration', '/api/auth/forgot-password', '/api/auth/reset-password', '/api/auth/invite/validate?token=x', '/api/auth/passkey/login/verify', '/api/auth/oauth/pending/verify'])
    assert.equal(renewable(p), false, p)
})

test('認証切れ: ログインを促すのは操作の 401 だけ（me の 401 は未ログインの確認）', () => {
  assert.equal(promptable('/api/projects'), true)
  assert.equal(promptable('/api/auth/passkeys'), true)
  assert.equal(promptable('/api/auth/me'), false)
  assert.equal(promptable('/api/auth/login'), false)
})

test('認証切れ: ログインの後に元の画面へ戻る', () => {
  assert.deepEqual(loginTo('/p'), { path: '/login', query: { next: '/p' } })
  assert.deepEqual(loginTo('/p/3/run?x=1'), { path: '/login', query: { next: '/p/3/run?x=1' } })
})

test('ログインが要るページは全部 meta.auth を持つ', () => {
  const src = readFileSync(new URL('../src/router.ts', import.meta.url), 'utf8')
  const routes = src.split(/\n(?=\s*\{ path: ')/).filter((b) => /^\s*\{ path: '/.test(b) && b.includes('component:'))
  const need = /^\s*\{ path: '\/(p(\/|')|settings\/|design'|plan'|discord(\/|')|listeners|files'|history'|schedule'|admin)/
  const marked = routes.filter((b) => need.test(b))
  assert.ok(marked.length >= 18, String(marked.length))
  for (const b of marked) assert.match(b, /meta: \{ auth: true/, b.split('\n')[0])
  for (const b of routes.filter((r) => !need.test(r))) assert.doesNotMatch(b, /auth: true/, b.split('\n')[0])
})
