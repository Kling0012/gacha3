import { test } from 'node:test'
import assert from 'node:assert/strict'
import { addEach, toggle } from '../src/domain/pickMany.ts'

test('選ぶ・外す', () => {
  assert.deepEqual(toggle([], 3), [3])
  assert.deepEqual(toggle([3, 5], 3), [5])
})
test('まとめて足す: 失敗しても残りは足し、失敗した名前を返す', async () => {
  const done: number[] = []
  const r = await addEach([{ id: 1, name: 'a' }, { id: 2, name: 'b' }, { id: 3, name: 'c' }], async (id) => { if (id === 2) throw new Error('x'); done.push(id) })
  assert.deepEqual(r, { ok: 2, failed: ['b'] })
  assert.deepEqual(done, [1, 3])
})
