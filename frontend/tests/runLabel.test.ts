import { test } from 'node:test'
import assert from 'node:assert/strict'
import { drawLabel } from '../src/domain/runLabel.ts'

test('まだいない名前なら主ボタンが「作って引く」、試しなら作らない（D16）', () => {
  assert.equal(drawLabel('みかん', false), '「みかん」を作って引く')
  assert.equal(drawLabel('みかん', true), '作らずに試しで引く')
  assert.equal(drawLabel('', false), '引く')
  assert.equal(drawLabel('', true), '試しで引く')
})
