// 使用量の表示: 1GB 以上は GB（2026-11-28 プランの容量を 1GB・3GB・5GB にしたのに合わせる）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { fmtBytes } from '../src/components/account/util.ts'

test('1GB 以上は GB、未満は今まで通り MB・KB', () => {
  assert.equal(fmtBytes(2048), '2KB')
  assert.equal(fmtBytes(100 * 1024 ** 2), '100MB')
  assert.equal(fmtBytes(1023 * 1024 ** 2), '1,023MB')
  assert.equal(fmtBytes(1024 ** 3), '1GB')
  assert.equal(fmtBytes(5 * 1024 ** 3), '5GB')
  assert.equal(fmtBytes(5 * 1024 ** 3 - 1024 ** 2), '5GB')
  assert.equal(fmtBytes(2.5 * 1024 ** 3), '2.5GB')
})
