import { test } from 'node:test'
import assert from 'node:assert/strict'
import { drawLabel } from '../src/domain/runLabel.ts'

test('まだいない名前なら主ボタンが「追加して抽選」、テストモードなら追加しない（D16）', () => {
  assert.equal(drawLabel('みかん', false), '「みかん」を追加して抽選')
  assert.equal(drawLabel('みかん', true), '追加せずにテスト抽選')
  assert.equal(drawLabel('', false), '抽選する')
  assert.equal(drawLabel('', true), 'テスト抽選')
})
