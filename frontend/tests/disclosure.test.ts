// 共通の disclosure composable と DisclosureMenu ラッパーの動作・ARIA 属性を検証する
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { nextTick, reactive, ref } from 'vue'
import { useDisclosure } from '../src/composables/disclosure.ts'

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
const tpl = (p: string) => (read(p).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '')

function createMockEnv() {
  const listeners = new Map<string, Set<EventListener>>()
  const outside = {} as Node
  const inside = {} as Node
  let focused = 0
  const triggerEl = {
    focus() { focused += 1 },
  } as unknown as HTMLElement
  const rootEl = {
    contains(n: Node | null) { return n === rootEl as unknown as Node || n === triggerEl as unknown as Node || n === inside },
    querySelector() { return triggerEl },
  } as unknown as HTMLElement

  const doc = {
    activeElement: null as unknown as Element | null,
    addEventListener(type: string, fn: EventListener) {
      let s = listeners.get(type)
      if (!s) { s = new Set(); listeners.set(type, s) }
      s.add(fn)
    },
    removeEventListener(type: string, fn: EventListener) {
      listeners.get(type)?.delete(fn)
    },
    dispatch(type: string, event: Record<string, unknown>) {
      for (const fn of [...(listeners.get(type) ?? [])]) fn(event as unknown as Event)
    },
    listenerCount(type: string) {
      return listeners.get(type)?.size ?? 0
    },
  }

  const prevDoc = globalThis.document
  ;(globalThis as unknown as { document: unknown }).document = doc
  const restore = () => { (globalThis as unknown as { document: unknown }).document = prevDoc }

  return {
    doc,
    rootEl,
    triggerEl,
    inside,
    outside,
    get focused() { return focused },
    restore,
  }
}

test('useDisclosure: 開いている間だけ document リスナーを登録し、focusout で外に出たら閉じる', () => {
  const env = createMockEnv()
  try {
    const root = ref<HTMLElement | undefined>(env.rootEl)
    const trigger = ref<HTMLElement | undefined>(env.triggerEl)
    const d = useDisclosure({ root, trigger })

    assert.equal(d.open.value, false)
    assert.equal(env.doc.listenerCount('pointerdown'), 0)
    assert.equal(env.doc.listenerCount('keydown'), 0)

    d.toggle()
    assert.equal(d.open.value, true)
    assert.equal(env.doc.listenerCount('pointerdown'), 1)
    assert.equal(env.doc.listenerCount('keydown'), 1)

    // 内部への移動は閉じない
    d.onFocusOut({ relatedTarget: env.inside } as unknown as FocusEvent)
    assert.equal(d.open.value, true)

    // relatedTarget === null（チェックボックス切替や無効化など）では閉じない
    d.onFocusOut({ relatedTarget: null } as unknown as FocusEvent)
    assert.equal(d.open.value, true)

    // コンテナ外への移動（Tab-out）は即座に閉じ、リスナーを解除する
    d.onFocusOut({ relatedTarget: env.outside } as unknown as FocusEvent)
    assert.equal(d.open.value, false)
    assert.equal(env.doc.listenerCount('pointerdown'), 0)
    assert.equal(env.doc.listenerCount('keydown'), 0)
  } finally {
    env.restore()
  }
})

test('useDisclosure: Escape は内外どちらからでも閉じ、内部にフォーカスがあった時だけトリガーへ戻す', () => {
  const env = createMockEnv()
  try {
    const root = ref<HTMLElement | undefined>(env.rootEl)
    const trigger = ref<HTMLElement | undefined>(env.triggerEl)
    const d = useDisclosure({ root, trigger })

    // 内部にフォーカスがある状態で Escape -> 閉じてトリガーへ戻す
    d.toggle()
    env.doc.activeElement = env.inside as unknown as Element
    let prevented = 0
    env.doc.dispatch('keydown', { key: 'Escape', preventDefault() { prevented += 1 } })
    assert.equal(d.open.value, false)
    assert.equal(prevented, 1)
    assert.equal(env.focused, 1)

    // 外部にフォーカスがある状態で Escape -> 閉じるがフォーカスは奪わない
    d.toggle()
    env.doc.activeElement = env.outside as unknown as Element
    env.doc.dispatch('keydown', { key: 'Escape', preventDefault() { prevented += 1 } })
    assert.equal(d.open.value, false)
    assert.equal(prevented, 2)
    assert.equal(env.focused, 1)
  } finally {
    env.restore()
  }
})

test('useDisclosure: 外側の pointerdown でクリックを妨げずに閉じ、内側は開いたままにする', () => {
  const env = createMockEnv()
  try {
    const root = ref<HTMLElement | undefined>(env.rootEl)
    const trigger = ref<HTMLElement | undefined>(env.triggerEl)
    const d = useDisclosure({ root, trigger })

    d.toggle()
    let prevented = 0
    env.doc.dispatch('pointerdown', { target: env.inside, preventDefault() { prevented += 1 } })
    assert.equal(d.open.value, true)

    env.doc.dispatch('pointerdown', { target: env.outside, preventDefault() { prevented += 1 } })
    assert.equal(d.open.value, false)
    assert.equal(prevented, 0)
  } finally {
    env.restore()
  }
})

test('useDisclosure: ルート変更で自動的に閉じる', async () => {
  const env = createMockEnv()
  try {
    const root = ref<HTMLElement | undefined>(env.rootEl)
    const trigger = ref<HTMLElement | undefined>(env.triggerEl)
    const route = reactive({ fullPath: '/history' })
    const d = useDisclosure({ root, trigger, route })

    d.toggle()
    assert.equal(d.open.value, true)
    route.fullPath = '/settings/account'
    await nextTick()
    assert.equal(d.open.value, false)
    assert.equal(env.doc.listenerCount('pointerdown'), 0)
  } finally {
    env.restore()
  }
})

test('DisclosureMenu と 3 つのメニュー: aria-haspopup="true" を使わず、ネイティブ button + aria-expanded/aria-controls を使う', () => {
  const dm = tpl('components/DisclosureMenu.vue')
  assert.doesNotMatch(dm, /aria-haspopup/)
  assert.match(dm, /<button[^>]*type="button"[^>]*:aria-expanded="open"[^>]*:aria-controls="panelId"/)
  assert.match(dm, /role="group"/)
  assert.match(dm, /:aria-label="label"/)

  const acct = tpl('components/AccountMenu.vue')
  assert.doesNotMatch(acct, /aria-haspopup/)
  assert.match(acct, /<DisclosureMenu[^>]*class="acct"[^>]*trigger-class="btn quiet acct-btn"[^>]*panel-class="menu"/)

  const draw = tpl('components/account/DrawLog.vue')
  assert.doesNotMatch(draw, /<details[^>]*class="pe-pick"/)
  assert.match(draw, /<DisclosureMenu[^>]*class="pe-pick"[^>]*trigger-class="btn"[^>]*panel-class="pe-menu"/)

  const target = tpl('views/account/TargetDetail.vue')
  assert.doesNotMatch(target, /<details[^>]*class="pe-pick"/)
  assert.match(target, /<DisclosureMenu[^>]*class="pe-pick"[^>]*trigger-class="btn"[^>]*panel-class="pe-menu pe-menu-r"/)
})
