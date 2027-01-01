import { test } from 'node:test'
import assert from 'node:assert/strict'
import { OAUTH_MESSAGE, oauthMessage, oauthStartHref, pendingEmailNote, TERMS_REQUIRED } from '../src/domain/oauth.ts'

test('戻った理由の文言', () => {
  assert.match(oauthMessage('exists'), /ログインしてから/)
  assert.match(oauthMessage('closed'), /新規登録は受け付けていません/)
  assert.equal(oauthMessage('nope'), '')
  assert.equal(oauthMessage(undefined), '')
  assert.ok(!Object.values(OAUTH_MESSAGE).some((s) => /[（(]/.test(s)))
})

test('外部ログインの開始: 同意した作成だけ agree_terms を付ける（#306）', () => {
  assert.equal(oauthStartHref('google'), '/api/auth/oauth/google/start')
  assert.equal(oauthStartHref('google', { agreed: false, next: '/plan' }), '/api/auth/oauth/google/start?next=%2Fplan')
  assert.equal(oauthStartHref('google', { agreed: true, invite: 'K7PM' }), '/api/auth/oauth/google/start?invite=K7PM&agree_terms=true')
  // 連携は作成ではないので付けない
  assert.equal(oauthStartHref('discord', { mode: 'link', agreed: true }), '/api/auth/oauth/discord/start?mode=link')
  assert.ok(!/[（(]/.test(TERMS_REQUIRED))
})

test('メールアドレスの登録に来た理由の文言: 確認が済んでいないメールは X と分ける（#425）', () => {
  assert.match(pendingEmailNote('unverified'), /確認が済んでいません/)
  assert.doesNotMatch(pendingEmailNote('unverified'), /^X /)
  assert.match(pendingEmailNote(undefined), /^X からメールアドレスを受け取れませんでした/)
  assert.match(pendingEmailNote(['unverified']), /^X /)
})
