import { test } from 'node:test'
import assert from 'node:assert/strict'
import { middleName } from '../src/domain/middle.ts'

test('短い名前はそのまま、長い名前は真ん中を省いて拡張子と末尾を残す', () => {
  assert.equal(middleName('voice_a.mp3'), 'voice_a.mp3')
  const a = middleName('20261121_1周年記念ボイス_みかん_ロング_最終版_v3_本当に最終.mp3')
  const b = middleName('20261121_1周年記念ボイス_みかん_ショート_最終版_v3_本当に最終2.mp3')
  assert.equal([...a].length, 28)
  assert.ok(a.startsWith('20261121_1周年') && a.endsWith('最終.mp3') && a.includes('…'))
  assert.notEqual(a, b)
  assert.ok(middleName('拡張子のないとても長いテキストの名前ですがここまで長いと省かれます').includes('…'))
})
