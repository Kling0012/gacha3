import { test } from 'node:test'
import assert from 'node:assert/strict'
import { discordRow } from '../src/domain/discordRow.ts'

test('Bot の無いサイトでは設定に Discord を出さない', () => {
  assert.equal(discordRow(null), null)
  assert.equal(discordRow({ enabled: false, guild: null, invite_url: null, can_create: false }), null)
})
test('つないでいない／つないだ配信者は 1 行', () => {
  assert.deepEqual(discordRow({ enabled: true, guild: null, invite_url: 'x', can_create: false }), { val: 'つないでいない', linked: false })
  assert.deepEqual(discordRow({ enabled: true, guild: { id: '1', name: '特典サーバー' }, invite_url: null, can_create: true }), { val: '特典サーバー', linked: true })
})
