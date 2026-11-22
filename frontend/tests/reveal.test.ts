import { test } from 'node:test'
import assert from 'node:assert/strict'
import { revealVars, topSort } from '../src/domain/reveal.ts'

test('結果の出方: 均一でない間、5 行目以降は同時、先頭が一番大きく動く', () => {
  assert.deepEqual([0, 1, 2, 3, 4, 9].map((i) => revealVars(i)['--d']), ['0ms', '35ms', '60ms', '80ms', '95ms', '95ms'])
  assert.equal(revealVars(0)['--y'], '10px')
  assert.equal(revealVars(3)['--y'], '6px')
})
test('光るのは一番上のレアリティだけ、1 段しかなければ光らない', () => {
  assert.equal(topSort([-3, -1, -3, -2]), -3)
  assert.equal(topSort([-1, -1]), null)
  assert.equal(topSort([]), null)
})
