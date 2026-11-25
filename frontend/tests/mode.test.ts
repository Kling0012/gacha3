import { test } from 'node:test'
import assert from 'node:assert/strict'
import { homeOf, modeOf, viewerEntry } from '../src/domain/mode.ts'

test('記録が無い人は配信者', () => {
  assert.equal(modeOf({ last_mode: null }), 'streamer')
  assert.equal(modeOf(null), 'streamer')
  assert.equal(modeOf({ last_mode: 'viewer' }), 'viewer')
  assert.equal(homeOf('viewer'), '/me')
  assert.equal(homeOf('streamer'), '/p')
})

test('受け取りから来たら参加者', () => {
  assert.equal(viewerEntry('/me'), true)
  assert.equal(viewerEntry('/dl/abc'), true)
  assert.equal(viewerEntry('/s/abc'), true)
  assert.equal(viewerEntry('/p'), false)
  assert.equal(viewerEntry('/media'), false)
  assert.equal(viewerEntry(undefined), false)
})

test('ログイン済みでホームを開いた時の行き先', async () => {
  const { signedInHome } = await import('../src/domain/mode.ts')
  assert.equal(signedInHome({ last_mode: null }, false), '/p')
  assert.equal(signedInHome({ last_mode: 'viewer' }, false), '/p')
  assert.equal(signedInHome({ last_mode: 'streamer' }, true), '/p')
  assert.equal(signedInHome({ last_mode: 'viewer' }, true), '/me')
})
