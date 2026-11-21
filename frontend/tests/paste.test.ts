import { test } from 'node:test'
import assert from 'node:assert/strict'
import { parsePaste, PASTE_MAX } from '../src/domain/paste.ts'

test('parsePaste: 空行・空白・頭の記号・重複・既存を除く', () => {
  const r = parsePaste('  特攻隊長 \n\n・推しの盾\n- 深夜組\n特攻隊長\n初見さん係\r\n', ['初見さん係'])
  assert.deepEqual(r, { names: ['特攻隊長', '推しの盾', '深夜組'], over: 0 })
})

test('parsePaste: 上限を超えた分は数だけ返す', () => {
  const r = parsePaste(Array.from({ length: PASTE_MAX + 5 }, (_, i) => `役${i}`).join('\n'))
  assert.equal(r.names.length, PASTE_MAX)
  assert.equal(r.over, 5)
})
