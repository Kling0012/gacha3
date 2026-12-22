import { test } from 'node:test'
import assert from 'node:assert/strict'
import { effectScope, shallowRef } from 'vue'
import { backdropFor, isBackdropClick, moreSides, sheetDismiss, sheetResist } from '../src/domain/sheet.ts'
import { useSheet } from '../src/composables/sheet.ts'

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

test('暗い幕のクリック判定: dialog 自身の枠外だけ true、子要素や (0, 0) のキーボード操作は false', () => {
  const dlg = {}
  const rect = { left: 100, right: 500, top: 200, bottom: 800 }
  assert.equal(isBackdropClick({ target: dlg, clientX: 50, clientY: 300, detail: 1 }, dlg, rect), true)
  assert.equal(isBackdropClick({ target: dlg, clientX: 250, clientY: 100, detail: 1 }, dlg, rect), true)
  assert.equal(isBackdropClick({ target: dlg, clientX: 250, clientY: 300, detail: 1 }, dlg, rect), false)
  assert.equal(isBackdropClick({ target: {}, clientX: 50, clientY: 300, detail: 1 }, dlg, rect), false)
  assert.equal(isBackdropClick({ target: dlg, clientX: 0, clientY: 0, detail: 0 }, dlg, rect), false)
  assert.equal(isBackdropClick({ target: dlg, clientX: 0, clientY: 0, detail: 1 }, dlg, rect), true)
})

function mockDialog() {
  const classes = new Set<string>()
  const listeners = new Map<string, Set<(e: unknown) => void>>()
  let closeCount = 0
  const d = {
    open: false,
    style: { transform: '', transition: '', removeProperty() {}, setProperty() {} },
    classList: {
      add(c: string) { classes.add(c) },
      remove(c: string) { classes.delete(c) },
      contains(c: string) { return classes.has(c) },
    },
    showModal() { d.open = true },
    close() { d.open = false; closeCount++ },
    getBoundingClientRect() { return { left: 100, right: 500, top: 200, bottom: 800 } },
    addEventListener(type: string, fn: (e: unknown) => void) {
      if (!listeners.has(type)) listeners.set(type, new Set())
      listeners.get(type)!.add(fn)
    },
    removeEventListener(type: string, fn: (e: unknown) => void) {
      listeners.get(type)?.delete(fn)
    },
    dispatch(type: string, e: unknown) {
      for (const fn of listeners.get(type) ?? []) fn(e)
    },
    get closeCount() { return closeCount },
    get clickListenerCount() { return listeners.get('click')?.size ?? 0 },
  }
  return d
}

test('useSheet: immediate 指定で同期的に閉じ、暗い幕クリックと unmount で後始末する', () => {
  const prevMatchMedia = globalThis.matchMedia
  globalThis.matchMedia = (() => ({ matches: false })) as unknown as typeof matchMedia
  try {
    const scope = effectScope()
    const d = mockDialog()
    const dlgRef = shallowRef<HTMLDialogElement | undefined>(d as unknown as HTMLDialogElement)
    const sh = scope.run(() => useSheet(dlgRef))!

    assert.equal(d.clickListenerCount, 1)
    sh.open()
    assert.equal(d.open, true)

    // immediate: true は待たずに同期的に close() する
    sh.close({ immediate: true })
    assert.equal(d.open, false)
    assert.equal(d.closeCount, 1)

    // 暗い幕クリックでアニメーション付き close() が始まり、内側のクリックでは閉じない
    sh.open()
    d.dispatch('click', { target: d, clientX: 250, clientY: 300, detail: 1 })
    assert.equal(d.classList.contains('closing'), false)
    d.dispatch('click', { target: d, clientX: 50, clientY: 100, detail: 1 })
    assert.equal(d.classList.contains('closing'), true)
    assert.equal(d.open, true)

    // アニメーション中でも immediate: true ならタイマーを止めて即座に閉じる
    sh.close({ immediate: true })
    assert.equal(d.open, false)
    assert.equal(d.classList.contains('closing'), false)
    assert.equal(d.closeCount, 2)

    // unmount (scope.stop) でクリックリスナーとタイマーが片付く
    sh.open()
    sh.close()
    assert.equal(d.classList.contains('closing'), true)
    scope.stop()
    assert.equal(d.clickListenerCount, 0)
  } finally {
    globalThis.matchMedia = prevMatchMedia
  }
})
