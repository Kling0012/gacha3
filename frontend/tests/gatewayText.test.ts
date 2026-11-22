import { test } from 'node:test'
import assert from 'node:assert/strict'
import { gatewayText } from '../src/domain/gatewayText.ts'

test('Bot の状態: 接続中・止まっている・トークン', () => {
  const now = 1000
  assert.deepEqual(gatewayText({ state: 'online', user: 'gachabot', guilds: 2, at: 990 }, now), { text: 'gachabot が接続中 · サーバー 2', ok: true })
  assert.equal(gatewayText(null, now).text, 'Bot は止まっています')
  assert.equal(gatewayText({ state: 'online', user: 'x', guilds: 1, at: 500 }, now).text, 'Bot は止まっています')
  assert.equal(gatewayText({ state: 'bad_token', user: null, guilds: 0, at: 990 }, now).text, 'トークンが正しくありません')
  assert.equal(gatewayText({ state: 'no_token', user: null, guilds: 0, at: 990 }, now).ok, false)
})
