import { test } from 'node:test'
import assert from 'node:assert/strict'
import { sharedNav } from '../src/domain/sharedNav.ts'

const off = { enabled: false, guild: null, invite_url: null, can_create: false }
test('共通の組: Bot の無いサイトでは Discord を出さない', () => {
  assert.deepEqual(sharedNav(null).map((i) => i.to), ['/listeners', '/files'])
  assert.deepEqual(sharedNav(off).map((i) => i.to), ['/listeners', '/files'])
})
test('共通の組: Bot のあるサイトではつないでいなくても Discord（/discord、pid なし）', () => {
  const items = sharedNav({ ...off, enabled: true, invite_url: 'x' })
  assert.deepEqual(items.map((i) => [i.to, i.label]), [['/listeners', 'リスナー'], ['/files', '景品ファイル'], ['/discord', 'Discord']])
  assert.ok(items[2].match('/discord') && !items[2].match('/p/1/discord'))
  assert.ok(items[0].match('/listeners/3'))
})
