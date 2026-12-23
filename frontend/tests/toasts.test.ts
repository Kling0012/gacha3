import { test } from 'node:test'
import assert from 'node:assert/strict'
import { dismissBySwipe, resist, stackLayout } from '../src/domain/toasts.ts'
import { dismiss, resumeAll, runToastAction, toast, toasts } from '../src/toast.ts'

test('重ねたときは奥ほど小さく、4 つ目からは見せない', () => {
  assert.deepEqual(stackLayout([40, 40, 40, 40], false).map((p) => [p.y, p.opacity]), [[0, 1], [-10, 1], [-20, 1], [-30, 0]])
  assert.equal(stackLayout([40, 40], false)[1].scale, 0.95)
})
test('広げると高さ＋8px ずつ並ぶ', () => {
  assert.deepEqual(stackLayout([40, 56, 40], true).map((p) => p.y), [0, -48, -112])
})
test('下へ払う: 長くても短く速くても消える、遅く少しなら戻る。上は抵抗', () => {
  assert.equal(dismissBySwipe(50, 1000), true)
  assert.equal(dismissBySwipe(12, 60), true)
  assert.equal(dismissBySwipe(12, 400), false)
  assert.ok(resist(-100) > -20)
})
test('操作付きトーストは自動消滅せず、通常トーストは 4 秒タイマーを持つ', () => {
  while (toasts.length) dismiss(toasts[0].id)
  let ran = 0
  toast('取り消しました', { label: '戻す', run: () => { ran++ } })
  const actionable = toasts[0]
  assert.equal(actionable.tm, undefined)
  assert.equal(actionable.left, 0)
  resumeAll()
  assert.equal(actionable.tm, undefined)

  toast('保存しました')
  const status = toasts[0]
  assert.equal(status.left, 4000)
  assert.notEqual(status.tm, undefined)

  runToastAction(actionable.id)
  assert.equal(ran, 1)
  assert.equal(toasts.some((t) => t.id === actionable.id), false)

  while (toasts.length) dismiss(toasts[0].id)
})
