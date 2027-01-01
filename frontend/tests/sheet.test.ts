import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { ref } from 'vue'
import { backdropFor, moreSides, sheetDismiss, sheetResist } from '../src/domain/sheet.ts'
import { useSheet } from '../src/composables/sheet.ts'

const SRC = fileURLToPath(new URL('../src/', import.meta.url))
const read = (p: string) => readFileSync(SRC + p, 'utf8')

function fakeDialog() {
  const props = new Map<string, string>()
  let closeCalls = 0
  let showModalCalls = 0
  const dlg = {
    open: false,
    offsetHeight: 400,
    style: {
      transform: '',
      transition: '',
      setProperty(k: string, v: string) { props.set(k, v) },
      removeProperty(k: string) { props.delete(k) },
      getPropertyValue(k: string) { return props.get(k) ?? '' },
    },
    showModal() { showModalCalls++; this.open = true },
    close() { closeCalls++; this.open = false },
  }
  return { dlg, get closeCalls() { return closeCalls }, get showModalCalls() { return showModalCalls } }
}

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

test('useSheet: close() は同期で dialog.close() を呼び、onCancel() はネイティブの Esc 閉じを止めない', () => {
  const prevMatchMedia = globalThis.matchMedia
  globalThis.matchMedia = (() => ({ matches: false })) as unknown as typeof matchMedia
  try {
    const f = fakeDialog()
    const sh = useSheet(ref(f.dlg as unknown as HTMLDialogElement))

    sh.open()
    assert.equal(f.dlg.open, true)
    assert.equal(f.showModalCalls, 1)

    // ドラッグ途中でも close() はインラインスタイルを消して同期で閉じる
    f.dlg.style.transform = 'translateY(120px)'
    f.dlg.style.transition = 'none'
    f.dlg.style.setProperty('--bd', '0.7')
    sh.close()
    assert.equal(f.dlg.open, false)
    assert.equal(f.closeCalls, 1)
    assert.equal(f.dlg.style.transform, '')
    assert.equal(f.dlg.style.transition, '')
    assert.equal(f.dlg.style.getPropertyValue('--bd'), '')

    // onCancel() は preventDefault を呼ばず、ドラッグ状態を消すだけ
    sh.open()
    f.dlg.style.transform = 'translateY(60px)'
    f.dlg.style.transition = 'none'
    f.dlg.style.setProperty('--bd', '0.85')
    let prevented = false
    const ev = { preventDefault() { prevented = true } } as Event
    ;(sh.onCancel as (e: Event) => void)(ev)
    assert.equal(prevented, false)
    assert.equal(f.dlg.style.transform, '')
    assert.equal(f.dlg.style.transition, '')
    assert.equal(f.dlg.style.getPropertyValue('--bd'), '')

    // ポインタドラッグで閉じるときも同期で閉じ、インラインスタイルを残さない
    const target = { closest: () => null }
    const currentTarget = { setPointerCapture: () => {} }
    sh.grab.pointerdown({ pointerId: 1, clientY: 100, target, currentTarget } as unknown as PointerEvent)
    sh.grab.pointermove({ pointerId: 1, clientY: 320 } as unknown as PointerEvent)
    assert.equal(f.dlg.style.transform, 'translateY(220px)')
    sh.grab.pointerup({ pointerId: 1 } as unknown as PointerEvent)
    assert.equal(f.dlg.open, false)
    assert.equal(f.dlg.style.transform, '')
    assert.equal(f.dlg.style.transition, '')
    assert.equal(f.dlg.style.getPropertyValue('--bd'), '')
  } finally {
    globalThis.matchMedia = prevMatchMedia
  }
})

test('シートの CSS と呼び出し側: setTimeout・.closing・close 待ちを無くし discrete transition を使う', () => {
  const composable = read('composables/sheet.ts')
  assert.doesNotMatch(composable, /setTimeout/)
  assert.doesNotMatch(composable, /closing/)
  assert.doesNotMatch(composable, /preventDefault/)

  const css = read('style.css')
  assert.doesNotMatch(css, /\.sheet\.closing/)
  assert.match(css, /\.sheet\s*\{[^}]*overlay 300ms,\s*display 300ms;[^}]*transition-behavior:\s*allow-discrete/)
  assert.match(css, /\.sheet::backdrop\s*\{[^}]*overlay 300ms,\s*display 300ms;[^}]*transition-behavior:\s*allow-discrete/)
  assert.match(css, /\.sheet:not\(\[open\]\)[^{]*\{[^}]*pointer-events:\s*none/)
  assert.match(css, /@media\s*\(prefers-reduced-motion:\s*reduce\)[\s\S]*?\.sheet,\s*\.sheet::backdrop\s*\{[^}]*opacity 150ms ease,\s*overlay 150ms,\s*display 150ms !important;\s*transition-behavior:\s*allow-discrete !important/)

  const schedule = read('views/account/Schedule.vue')
  assert.match(schedule, /async function changed\(\)/)
  assert.match(schedule, /await load\(\)/)
  assert.match(schedule, /await nextTick\(\)/)
  assert.match(schedule, /addBtn\.value/)
})
