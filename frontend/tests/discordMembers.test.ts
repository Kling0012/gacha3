import { test } from 'node:test'
import assert from 'node:assert/strict'
import { counts, filterMembers, memberState } from '../src/domain/discordMembers.ts'

const m = (id: number, name: string, ch: string | null, sent: string | null, err: string | null) => ({ id, name, channel_id: ch, channel_name: null, guild_id: null, guild_name: null, last_sent_at: sent, last_error: err })
const L = [m(1, 'みるく', '51', '2026-11-22T00:00:00Z', null), m(2, 'あお 専用', '52', null, '権限がありません'), m(3, 'そら', null, null, null), m(4, 'りん', '53', null, null)]

test('送り先の一覧: 絞り込み', () => {
  assert.deepEqual(filterMembers(L, 'none', '').map((x) => x.id), [3])
  assert.deepEqual(filterMembers(L, 'failed', '').map((x) => x.id), [2])
  assert.deepEqual(filterMembers(L, 'all', 'あお専用').map((x) => x.id), [2])
  assert.deepEqual(counts(L), { all: 4, none: 1, failed: 1 })
})
test('送り先の一覧: 状態', () => {
  assert.deepEqual(L.map(memberState), ['ok', 'failed', 'none', 'unsent'])
})
