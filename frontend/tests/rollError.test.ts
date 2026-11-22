import { test } from 'node:test'
import assert from 'node:assert/strict'
import { afterRollError } from '../src/domain/rollError.ts'

test('配ポスつきの 409 は配ポスを外して理由を出す、他はそのまま', () => {
  assert.deepEqual(afterRollError(409, true, 'この人は配ポス特典をもう使っています'), { dropHaipos: true, text: 'この人は配ポス特典をもう使っています。配ポスを外しました' })
  assert.deepEqual(afterRollError(409, false, 'x'), { dropHaipos: false, text: 'x' })
  assert.deepEqual(afterRollError(400, true, 'y'), { dropHaipos: false, text: 'y' })
})
