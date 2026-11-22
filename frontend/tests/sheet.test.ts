import { test } from 'node:test'
import assert from 'node:assert/strict'
import { backdropFor, moreSides, sheetDismiss, sheetResist } from '../src/domain/sheet.ts'

test('シート: 4 割下げるか、速く払えば閉じる', () => {
  assert.equal(sheetDismiss(170, 1000, 400), true)
  assert.equal(sheetDismiss(30, 100, 400), true)
  assert.equal(sheetDismiss(30, 1000, 400), false)
  assert.ok(sheetResist(-200, 400) > -200 && sheetResist(-200, 400) < 0)
  assert.equal(backdropFor(200, 400), 0.5)
  assert.equal(backdropFor(-50, 400), 1)
})
test('規約の小窓: 続きがある側だけ', () => {
  assert.deepEqual(moreSides(0, 600, 150), { top: false, bottom: true })
  assert.deepEqual(moreSides(200, 600, 150), { top: true, bottom: true })
  assert.deepEqual(moreSides(450, 600, 150), { top: true, bottom: false })
})
