import { test } from 'node:test'
import assert from 'node:assert/strict'
import { chunkPlan, retryable } from '../src/domain/chunks.ts'

test('分割: 受け取り済みは送らず、最後のかけらは残りの大きさ', () => {
  const s = { upload_id: 'u', chunk_size: 10, total_chunks: 3, received: [1] }
  assert.deepEqual(chunkPlan(25, s), [{ index: 0, start: 0, end: 10 }, { index: 2, start: 20, end: 25 }])
})
test('やり直すのは通信の失敗・5xx・429 だけ', () => {
  assert.deepEqual([0, 500, 502, 429, 400, 413, 403].map(retryable), [true, true, true, true, false, false, false])
})
