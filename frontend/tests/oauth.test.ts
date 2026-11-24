import { test } from 'node:test'
import assert from 'node:assert/strict'
import { OAUTH_MESSAGE, oauthMessage } from '../src/domain/oauth.ts'

test('戻った理由の文言', () => {
  assert.match(oauthMessage('exists'), /ログインしてから/)
  assert.equal(oauthMessage('nope'), '')
  assert.equal(oauthMessage(undefined), '')
  assert.ok(!Object.values(OAUTH_MESSAGE).some((s) => /[（(]/.test(s)))
})
