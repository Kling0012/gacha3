import { test } from 'node:test'
import assert from 'node:assert/strict'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { nextTick, ref } from 'vue'
import { build, type Rollup } from 'vite'
import vue from '@vitejs/plugin-vue'
import { isFocusableTarget, useFocusReturn } from '../src/composables/focusReturn.ts'

interface MockEl {
  tagName: string
  id?: string
  isConnected: boolean
  disabled?: boolean
  open?: boolean
  attrs: Record<string, string>
  parentElement: MockEl | null
  children: MockEl[]
  focusCalls: Array<FocusOptions | undefined>
  focus: (opts?: FocusOptions) => void
  contains: (other: unknown) => boolean
  getAttribute: (name: string) => string | null
  closest: (selector: string) => MockEl | null
}

function makeEnv() {
  const body = createMockEl('BODY')
  const doc: { activeElement: MockEl | null; body: MockEl; getElementById: (id: string) => MockEl | null } = {
    activeElement: body,
    body,
    getElementById(id: string) {
      const walk = (node: MockEl): MockEl | null => {
        if (node.id === id && node.isConnected) return node
        for (const c of node.children) {
          const hit = walk(c)
          if (hit) return hit
        }
        return null
      }
      return walk(body)
    },
  }
  function createMockEl(tagName: string, opts: { id?: string; disabled?: boolean; open?: boolean; attrs?: Record<string, string>; connected?: boolean } = {}): MockEl {
    const el: MockEl = {
      tagName: tagName.toUpperCase(),
      id: opts.id,
      isConnected: opts.connected ?? true,
      disabled: opts.disabled ?? false,
      open: opts.open,
      attrs: opts.attrs ?? {},
      parentElement: null,
      children: [],
      focusCalls: [],
      focus(focusOpts?: FocusOptions) {
        el.focusCalls.push(focusOpts)
        doc.activeElement = el
      },
      contains(other: unknown) {
        if (other === el) return true
        return el.children.some((c) => c.contains(other))
      },
      getAttribute(name: string) {
        return name in el.attrs ? el.attrs[name] : null
      },
      closest(selector: string) {
        const parts = selector.split(',').map((s) => s.trim())
        let cur: MockEl | null = el
        while (cur) {
          for (const p of parts) {
            if (p === 'summary' && cur.tagName === 'SUMMARY') return cur
            if (p === '[disabled]' && (cur.disabled || 'disabled' in cur.attrs)) return cur
            if (p === '[inert]' && 'inert' in cur.attrs) return cur
            if (p === '[hidden]' && 'hidden' in cur.attrs) return cur
          }
          cur = cur.parentElement
        }
        return null
      },
    }
    return el
  }
  function append(parent: MockEl, child: MockEl) {
    child.parentElement = parent
    parent.children.push(child)
    return child
  }
  function detach(child: MockEl) {
    if (child.parentElement) {
      const i = child.parentElement.children.indexOf(child)
      if (i >= 0) child.parentElement.children.splice(i, 1)
      child.parentElement = null
    }
    const markDisconnected = (n: MockEl) => {
      n.isConnected = false
      for (const c of n.children) markDisconnected(c)
    }
    markDisconnected(child)
    if (doc.activeElement && child.contains(doc.activeElement)) {
      doc.activeElement = body
    }
  }
  return { doc, body, createMockEl, append, detach }
}

async function withMockDoc<T>(doc: unknown, fn: () => Promise<T>): Promise<T> {
  const prev = (globalThis as Record<string, unknown>).document
  ;(globalThis as Record<string, unknown>).document = doc
  try {
    return await fn()
  } finally {
    if (prev === undefined) delete (globalThis as Record<string, unknown>).document
    else (globalThis as Record<string, unknown>).document = prev
  }
}

test('useFocusReturn: restores focus to primary target after nextTick with preventScroll: false', async () => {
  const { doc, body, createMockEl, append, detach } = makeEnv()
  const trigger = append(body, createMockEl('BUTTON', { id: 'trigger' }))
  const panel = append(body, createMockEl('DIV', { id: 'panel' }))
  const itemBtn = append(panel, createMockEl('BUTTON'))
  itemBtn.focus()

  await withMockDoc(doc, async () => {
    const triggerRef = ref(trigger as unknown as HTMLElement)
    const panelRef = ref(panel as unknown as HTMLElement)
    const { restoreFocus } = useFocusReturn(triggerRef, { panel: panelRef })

    const p = restoreFocus()
    detach(panel)
    assert.equal(doc.activeElement, body)
    const ok = await p
    assert.equal(ok, true)
    assert.equal(doc.activeElement, trigger)
    assert.deepEqual(trigger.focusCalls, [{ preventScroll: false }])
  })
})

test('useFocusReturn: resolves ordered fallbacks when primary is unmounted, disabled, or inside closed details', async () => {
  const { doc, body, createMockEl, append } = makeEnv()
  const disconnected = createMockEl('BUTTON', { connected: false })
  const disabledBtn = append(body, createMockEl('BUTTON', { disabled: true }))
  const ariaDisabledBtn = append(body, createMockEl('BUTTON', { attrs: { 'aria-disabled': 'true' } }))
  const closedDetails = append(body, createMockEl('DETAILS', { open: false }))
  const closedSummary = append(closedDetails, createMockEl('SUMMARY'))
  const hiddenInsideDetails = append(closedDetails, createMockEl('BUTTON'))
  const validFallback = append(body, createMockEl('BUTTON', { id: 'ok' }))

  assert.equal(isFocusableTarget(disconnected as unknown as HTMLElement), false)
  assert.equal(isFocusableTarget(disabledBtn as unknown as HTMLElement), false)
  assert.equal(isFocusableTarget(ariaDisabledBtn as unknown as HTMLElement), false)
  assert.equal(isFocusableTarget(hiddenInsideDetails as unknown as HTMLElement), false)
  assert.equal(isFocusableTarget(closedSummary as unknown as HTMLElement), true)

  doc.activeElement = body
  await withMockDoc(doc, async () => {
    const { restoreFocus } = useFocusReturn(
      () => disconnected as unknown as HTMLElement,
      [
        () => null,
        () => disabledBtn as unknown as HTMLElement,
        () => ariaDisabledBtn as unknown as HTMLElement,
        () => hiddenInsideDetails as unknown as HTMLElement,
        () => validFallback as unknown as HTMLElement,
      ],
    )
    const ok = await restoreFocus()
    assert.equal(ok, true)
    assert.equal(doc.activeElement, validFallback)
  })
})

test('useFocusReturn: skips restoration when focus moved outside the closing panel before unmount', async () => {
  const { doc, body, createMockEl, append } = makeEnv()
  const trigger = append(body, createMockEl('BUTTON'))
  const panel = append(body, createMockEl('DIV'))
  const outsideInput = append(body, createMockEl('INPUT'))
  outsideInput.focus()

  await withMockDoc(doc, async () => {
    const { restoreFocus } = useFocusReturn(
      () => trigger as unknown as HTMLElement,
      { panel: () => panel as unknown as HTMLElement },
    )
    const ok = await restoreFocus()
    assert.equal(ok, false)
    assert.equal(doc.activeElement, outsideInput)
    assert.equal(trigger.focusCalls.length, 0)
  })
})

test('useFocusReturn: restores focus when activeElement is null or document.body', async () => {
  const { doc, body, createMockEl, append } = makeEnv()
  const trigger = append(body, createMockEl('BUTTON'))
  const panel = append(body, createMockEl('DIV'))

  await withMockDoc(doc, async () => {
    const { restoreFocus } = useFocusReturn(
      () => trigger as unknown as HTMLElement,
      { panel: () => panel as unknown as HTMLElement },
    )

    doc.activeElement = null
    assert.equal(await restoreFocus(), true)
    assert.equal(doc.activeElement, trigger)

    doc.activeElement = body
    assert.equal(await restoreFocus(), true)
    assert.equal(doc.activeElement, trigger)
  })
})

test('useFocusReturn: watchClose restores focus on boolean and nullable ID transitions when focus is in panel', async () => {
  const { doc, body, createMockEl, append, detach } = makeEnv()
  const trigger = append(body, createMockEl('BUTTON'))
  const panel = append(body, createMockEl('DIV'))
  const panelBtn = append(panel, createMockEl('BUTTON'))
  const outsideBtn = append(body, createMockEl('BUTTON'))

  await withMockDoc(doc, async () => {
    const open = ref(true)
    const activeId = ref<number | null>(10)
    const { watchClose } = useFocusReturn(
      () => trigger as unknown as HTMLElement,
      { panel: () => panel as unknown as HTMLElement },
    )
    const stopBool = watchClose(open)
    const stopId = watchClose(activeId)

    // Focus outside panel -> closing should not steal focus
    outsideBtn.focus()
    open.value = false
    await nextTick()
    await nextTick()
    assert.equal(doc.activeElement, outsideBtn)

    // Re-open and focus inside panel -> closing restores focus to trigger
    open.value = true
    await nextTick()
    panelBtn.focus()
    open.value = false
    await nextTick()
    await nextTick()
    assert.equal(doc.activeElement, trigger)

    // Nullable ID transition 10 -> 20 (still open) does not steal focus from panelBtn
    panelBtn.focus()
    activeId.value = 20
    await nextTick()
    await nextTick()
    assert.equal(doc.activeElement, panelBtn)

    // Nullable ID transition 20 -> null while focused in panel restores focus
    activeId.value = null
    detach(panel)
    await nextTick()
    await nextTick()
    assert.equal(doc.activeElement, trigger)

    stopBool()
    stopId()
  })
})

test('component focus return: RateExamples and ListenerPicker keep focus off document.body', async () => {
  const ROOT = fileURLToPath(new URL('../', import.meta.url))
  const ENTRY = `
export { default as RateExamples } from '/src/components/RateExamples.vue'
export { default as ListenerPicker } from '/src/components/ListenerPicker.vue'
export { createRenderer, h, nextTick } from 'vue'
`
  const out = await build({
    configFile: false,
    root: ROOT,
    logLevel: 'error',
    define: { 'process.env.NODE_ENV': '"production"', 'import.meta.env.VITE_SITE': '""' },
    plugins: [
      {
        name: 'entry',
        resolveId: (id) => (id === 'virtual:focus-return-test' ? '\0focus-return-test' : null),
        load: (id) => (id === '\0focus-return-test' ? ENTRY : null),
      },
      vue({ template: { compilerOptions: { hoistStatic: false } } }),
    ],
    build: {
      write: false,
      minify: false,
      modulePreload: false,
      rollupOptions: {
        input: 'virtual:focus-return-test',
        preserveEntrySignatures: 'strict',
        output: { format: 'es', inlineDynamicImports: true },
      },
    },
  }) as Rollup.RollupOutput

  const dir = mkdtempSync(join(tmpdir(), 'focus-return-'))
  const file = join(dir, 'bundle.mjs')
  writeFileSync(file, out.output[0].code)
  const m = await import(pathToFileURL(file).href)
  rmSync(dir, { recursive: true })

  type Node = {
    tag: string
    tagName: string
    props: Record<string, any>
    children: Node[]
    parent: Node | null
    parentElement: Node | null
    text: string
    isConnected: boolean
    disabled?: boolean
    addEventListener: () => void
    removeEventListener: () => void
    focus: (opts?: FocusOptions) => void
    contains: (other: unknown) => boolean
    getAttribute: (name: string) => string | null
    closest: (selector: string) => Node | null
  }

  const bodyNode: Node = {
    tag: 'body',
    tagName: 'BODY',
    props: {},
    children: [],
    parent: null,
    parentElement: null,
    text: '',
    isConnected: true,
    addEventListener() {},
    removeEventListener() {},
    focus() { mockDoc.activeElement = bodyNode },
    contains(other) { return other === bodyNode || bodyNode.children.some((c) => c.contains(other)) },
    getAttribute() { return null },
    closest() { return null },
  }
  const mockDoc: any = {
    body: bodyNode,
    activeElement: bodyNode,
    getElementById(id: string) {
      const find = (n: Node): Node | null => {
        if (n.props.id === id && n.isConnected) return n
        for (const c of n.children) {
          const hit = find(c)
          if (hit) return hit
        }
        return null
      }
      return find(bodyNode)
    },
  }

  const mkNode = (tag: string, text = ''): Node => {
    const n: Node = {
      tag,
      tagName: tag.toUpperCase(),
      props: {},
      children: [],
      parent: null,
      parentElement: null,
      text,
      isConnected: false,
      addEventListener() {},
      removeEventListener() {},
      focus() { mockDoc.activeElement = n },
      contains(other) { return other === n || n.children.some((c) => c.contains(other)) },
      getAttribute(name) { return n.props[name] != null ? String(n.props[name]) : null },
      closest() { return null },
    }
    return n
  }
  const setConnected = (n: Node, val: boolean) => {
    n.isConnected = val
    for (const c of n.children) setConnected(c, val)
  }
  const detachNode = (c: Node) => {
    const k = c.parent?.children
    if (k) {
      const idx = k.indexOf(c)
      if (idx >= 0) k.splice(idx, 1)
    }
    c.parent = null
    c.parentElement = null
    setConnected(c, false)
    if (mockDoc.activeElement && c.contains(mockDoc.activeElement)) {
      mockDoc.activeElement = bodyNode
    }
  }
  const allNodes = (n: Node): Node[] => [n, ...n.children.flatMap(allNodes)]
  const textOf = (n: Node): string => (n.tag === '#comment' ? '' : n.text + n.children.map(textOf).join(''))
  const renderer = m.createRenderer({
    createElement: (tag: string) => mkNode(tag),
    createText: (t: string) => mkNode('#text', t),
    createComment: () => mkNode('#comment'),
    setText: (n: Node, t: string) => { n.text = t },
    setElementText: (n: Node, t: string) => { n.children = []; n.text = t },
    insert: (c: Node, p: Node, anchor?: Node | null) => {
      detachNode(c)
      c.parent = p
      c.parentElement = p
      p.children.splice(anchor ? p.children.indexOf(anchor) : p.children.length, 0, c)
      setConnected(c, p.isConnected)
    },
    remove: detachNode,
    parentNode: (n: Node) => n.parent,
    nextSibling: (n: Node) => n.parent?.children[n.parent.children.indexOf(n) + 1] ?? null,
    patchProp: (n: Node, key: string, _prev: unknown, next: unknown) => {
      n.props[key] = next
      if (key === 'disabled') n.disabled = Boolean(next)
    },
  })

  await withMockDoc(mockDoc, async () => {
    // 1. RateExamples
    const rexRoot = mkNode('div')
    bodyNode.children.push(rexRoot)
    rexRoot.parent = bodyNode
    rexRoot.parentElement = bodyNode
    setConnected(rexRoot, true)
    const rexApp = renderer.createApp({
      render: () => m.h(m.RateExamples, { rows: [{ key: 'ssr', name: 'SSR', pct: 5 }, { key: 'r', name: 'R', pct: 95 }] }),
    })
    rexApp.mount(rexRoot)
    await m.nextTick()

    const toggleBtn = allNodes(rexRoot).find((n) => n.tag === 'button' && textOf(n).includes('おすすめの例'))!
    assert.ok(toggleBtn)
    toggleBtn.focus()
    toggleBtn.props.onClick({})
    await m.nextTick()
    assert.equal(toggleBtn.props['aria-expanded'], true)

    const applyBtn = allNodes(rexRoot).find((n) => n.tag === 'button' && textOf(n).trim() === '入れる')!
    assert.ok(applyBtn)
    applyBtn.focus()
    applyBtn.props.onClick({})
    await m.nextTick()
    await m.nextTick()
    assert.equal(toggleBtn.props['aria-expanded'], false)
    assert.equal(mockDoc.activeElement, toggleBtn)
    rexApp.unmount()

    // 2. ListenerPicker (search match chip and Discord candidate chip)
    const lpRoot = mkNode('div')
    bodyNode.children.push(lpRoot)
    lpRoot.parent = bodyNode
    lpRoot.parentElement = bodyNode
    setConnected(lpRoot, true)
    const queryRef = ref('ali')
    const selectedRef = ref<string | number | null>(null)
    const lpApp = renderer.createApp({
      render: () =>
        m.h(m.ListenerPicker, {
          items: [{ id: 1, name: 'Alice' }, { id: 2, name: 'Alicia' }],
          names: ['Alina'],
          query: queryRef.value,
          'onUpdate:query': (v: string) => { queryRef.value = v },
          selected: selectedRef.value,
          'onUpdate:selected': (v: string | number | null) => { selectedRef.value = v },
        }),
    })
    lpApp.mount(lpRoot)
    await m.nextTick()

    const searchInput = allNodes(lpRoot).find((n) => n.tag === 'input')!
    const aliceChip = allNodes(lpRoot).find((n) => n.tag === 'button' && textOf(n).trim() === 'Alice')!
    assert.ok(searchInput && aliceChip)
    aliceChip.focus()
    aliceChip.props.onClick({})
    await m.nextTick()
    await m.nextTick()
    assert.equal(selectedRef.value, 1)
    assert.equal(mockDoc.activeElement, searchInput)

    // Now test Discord candidate chip
    queryRef.value = 'ali'
    selectedRef.value = null
    await m.nextTick()
    const discordChip = allNodes(lpRoot).find((n) => n.tag === 'button' && textOf(n).trim() === 'Alina')!
    assert.ok(discordChip)
    discordChip.focus()
    discordChip.props.onClick({})
    await m.nextTick()
    await m.nextTick()
    assert.equal(queryRef.value, 'Alina')
    assert.equal(mockDoc.activeElement, searchInput)
    lpApp.unmount()
  })
})

test('component focus return: ProjectList, TargetDetail, and SetEdit restore focus on inline unmount', async () => {
  const ROOT = fileURLToPath(new URL('../', import.meta.url))
  const ENTRY = `
export { default as ProjectList } from '/src/views/account/ProjectList.vue'
export { default as TargetDetail } from '/src/views/account/TargetDetail.vue'
export { default as SetEdit } from '/src/views/account/SetEdit.vue'
export { apiReady } from '/src/api/index.ts'
export { createRenderer, h, nextTick } from 'vue'
export { createRouter, createMemoryHistory } from 'vue-router'
`
  const out = await build({
    configFile: false,
    root: ROOT,
    logLevel: 'error',
    define: { 'process.env.NODE_ENV': '"production"', 'import.meta.env.VITE_SITE': '""' },
    plugins: [
      {
        name: 'entry',
        resolveId: (id) => (id === 'virtual:focus-views-test' ? '\0focus-views-test' : null),
        load: (id) => (id === '\0focus-views-test' ? ENTRY : null),
      },
      vue({ template: { compilerOptions: { hoistStatic: false } } }),
    ],
    build: {
      write: false,
      minify: false,
      modulePreload: false,
      rollupOptions: {
        input: 'virtual:focus-views-test',
        preserveEntrySignatures: 'strict',
        output: { format: 'es', inlineDynamicImports: true },
      },
    },
  }) as Rollup.RollupOutput

  const dir = mkdtempSync(join(tmpdir(), 'focus-views-'))
  const file = join(dir, 'bundle.mjs')
  writeFileSync(file, out.output[0].code)

  const noop = () => {}
  type Node = {
    tag: string
    tagName: string
    props: Record<string, any>
    children: Node[]
    parent: Node | null
    parentElement: Node | null
    text: string
    isConnected: boolean
    disabled?: boolean
    open?: boolean
    options: unknown[]
    addEventListener: () => void
    removeEventListener: () => void
    focus: (opts?: FocusOptions) => void
    contains: (other: unknown) => boolean
    getAttribute: (name: string) => string | null
    closest: (selector: string) => Node | null
  }
  const bodyNode: Node = {
    tag: 'body', tagName: 'BODY', props: {}, children: [], parent: null, parentElement: null, text: '',
    isConnected: true, options: [], addEventListener: noop, removeEventListener: noop,
    focus() { mockDoc.activeElement = bodyNode },
    contains(other) { return other === bodyNode || bodyNode.children.some((c) => c.contains(other)) },
    getAttribute() { return null },
    closest() { return null },
  }
  const mockDoc: any = {
    body: bodyNode,
    activeElement: bodyNode,
    createElement: () => ({}),
    querySelector: () => null,
    addEventListener: noop,
    removeEventListener: noop,
    getElementById(id: string) {
      const find = (n: Node): Node | null => {
        if (n.props.id === id && n.isConnected) return n
        for (const c of n.children) {
          const hit = find(c)
          if (hit) return hit
        }
        return null
      }
      return find(bodyNode)
    },
  }

  const prevLs = (globalThis as Record<string, unknown>).localStorage
  const prevWin = (globalThis as Record<string, unknown>).window
  const prevFetch = (globalThis as Record<string, unknown>).fetch
  ;(globalThis as Record<string, unknown>).localStorage = { getItem: () => null, setItem: noop, removeItem: noop }
  ;(globalThis as Record<string, unknown>).window = { addEventListener: noop, removeEventListener: noop }
  ;(globalThis as Record<string, unknown>).fetch = async () =>
    new Response(JSON.stringify({ open: true }), { status: 200, headers: { 'content-type': 'application/json' } })

  try {
    await withMockDoc(mockDoc, async () => {
      const m = await import(pathToFileURL(file).href)
      rmSync(dir, { recursive: true })
      const impl = await m.apiReady()

      const mkNode = (tag: string, text = ''): Node => {
        const n: Node = {
          tag, tagName: tag.toUpperCase(), props: {}, children: [], parent: null, parentElement: null, text,
          isConnected: false, options: [], addEventListener: noop, removeEventListener: noop,
          focus() { mockDoc.activeElement = n },
          contains(other) { return other === n || n.children.some((c) => c.contains(other)) },
          getAttribute(name) { return n.props[name] != null ? String(n.props[name]) : null },
          closest(selector: string) {
            const parts = selector.split(',').map((s) => s.trim())
            let cur: Node | null = n
            while (cur) {
              for (const p of parts) {
                if (p === 'summary' && cur.tagName === 'SUMMARY') return cur
                if (p === '[disabled]' && cur.disabled) return cur
              }
              cur = cur.parentElement
            }
            return null
          },
        }
        return n
      }
      const setConnected = (n: Node, val: boolean) => {
        n.isConnected = val
        for (const c of n.children) setConnected(c, val)
      }
      const detachNode = (c: Node) => {
        const k = c.parent?.children
        if (k) {
          const idx = k.indexOf(c)
          if (idx >= 0) k.splice(idx, 1)
        }
        c.parent = null
        c.parentElement = null
        setConnected(c, false)
        if (mockDoc.activeElement && c.contains(mockDoc.activeElement)) {
          mockDoc.activeElement = bodyNode
        }
      }
      const allNodes = (n: Node): Node[] => [n, ...n.children.flatMap(allNodes)]
      const textOf = (n: Node): string => (n.tag === '#comment' ? '' : n.text + n.children.map(textOf).join(''))
      const tick = () => new Promise((r) => setTimeout(r, 10))
      const renderer = m.createRenderer({
        createElement: (tag: string) => mkNode(tag),
        createText: (t: string) => mkNode('#text', t),
        createComment: () => mkNode('#comment'),
        setText: (n: Node, t: string) => { n.text = t },
        setElementText: (n: Node, t: string) => { n.children = []; n.text = t },
        insert: (c: Node, p: Node, anchor?: Node | null) => {
          detachNode(c)
          c.parent = p
          c.parentElement = p
          p.children.splice(anchor ? p.children.indexOf(anchor) : p.children.length, 0, c)
          setConnected(c, p.isConnected)
        },
        remove: detachNode,
        parentNode: (n: Node) => n.parent,
        nextSibling: (n: Node) => n.parent?.children[n.parent.children.indexOf(n) + 1] ?? null,
        patchProp: (n: Node, key: string, _prev: unknown, next: unknown) => {
          n.props[key] = next
          if (key === 'disabled') n.disabled = Boolean(next)
          if (key === 'open') n.open = Boolean(next)
        },
      })
      const mountView = (comp: any, props: Record<string, unknown> = {}) => {
        const router = m.createRouter({ history: m.createMemoryHistory(), routes: [{ path: '/:x(.*)*', component: { render: () => null } }] })
        const root = mkNode('div')
        bodyNode.children.push(root)
        root.parent = bodyNode
        root.parentElement = bodyNode
        setConnected(root, true)
        const app = renderer.createApp({ render: () => m.h(comp, props) })
        app.use(router)
        app.component('RouterLink', { setup: (_: unknown, { slots }: any) => () => m.h('a', slots.default?.()) })
        app.mount(root)
        return { root, app }
      }

      // 1. ProjectList: cancelling inline create form restores focus to 新しいイベント button
      Object.assign(impl, {
        myProjectsPage: async () => ({ projects: [], total: 0, status_counts: { active: 0, archived: 0 } }),
      })
      const pl = mountView(m.ProjectList)
      await tick()
      const newEvBtn = allNodes(pl.root).find((n) => n.tag === 'button' && textOf(n).includes('新しいイベント'))!
      assert.ok(newEvBtn)
      assert.equal(newEvBtn.props['aria-controls'], 'ev-create-form')
      newEvBtn.focus()
      newEvBtn.props.onClick({})
      await tick()
      const cancelBtn = allNodes(pl.root).find((n) => n.tag === 'button' && textOf(n).trim() === 'キャンセル')!
      assert.ok(cancelBtn)
      cancelBtn.focus()
      cancelBtn.props.onClick({})
      await tick()
      assert.equal(mockDoc.activeElement, newEvBtn)
      pl.app.unmount()

      // 2. TargetDetail: selecting files in #cm-pick restores focus to 個別に景品を追加
      const fileItem = { id: 101, original_name: 'bonus.png', file_size: 1024, mime_type: 'image/png', file_type: 'file', text_content: null, stock_quantity: null }
      const fileItem2 = { id: 102, original_name: 'extra.png', file_size: 2048, mime_type: 'image/png', file_type: 'file', text_content: null, stock_quantity: null }
      Object.assign(impl, {
        listTargets: async () => [{ id: 5, name: 'Alice', dl_token: 'tok', share_url: 'https://example.com/tok', prize_count: 0, total_pt_spent: 0 }],
        dlPage: async () => ({ files: [], text_entries: [], common_files: [], common_text_entries: [] }),
        tagColors: () => ({}),
        listFiles: async () => ({ items: [fileItem, fileItem2], total: 2, page: 1, page_size: 200, pages: 1 }),
        addCommonFile: async () => {},
      })
      const td = mountView(m.TargetDetail, { pid: 1, tid: 5 })
      await tick()
      const addCommonBtn = allNodes(td.root).find((n) => n.tag === 'button' && textOf(n).includes('個別に景品を追加'))!
      assert.ok(addCommonBtn)
      addCommonBtn.focus()
      addCommonBtn.props.onClick({})
      await tick()
      const cmPick = mockDoc.getElementById('cm-pick')!
      assert.ok(cmPick)
      const cmSelectAll = allNodes(cmPick).find((n) => n.tag === 'input' && n.props.type === 'checkbox')!
      assert.ok(cmSelectAll)
      cmSelectAll.props.onChange({ target: { checked: true } })
      await tick()
      const cmAddManyBtn = allNodes(cmPick).find((n) => n.tag === 'button' && textOf(n).includes('件を追加'))!
      assert.ok(cmAddManyBtn)
      cmAddManyBtn.focus()
      cmAddManyBtn.props.onClick({})
      await tick()
      assert.equal(mockDoc.activeElement, addCommonBtn)
      td.app.unmount()

      // 3. SetEdit: attach, addFiles, and deletePrize restore focus
      const prizeA = { id: 1, gacha_set_id: 1, name: '景品A', description: null, weight: 10, is_lose: false, lose_message: null, file_id: null as number | null, tag_id: 7, created_at: '', calculated_probability: 50 }
      const prizeB = { id: 2, gacha_set_id: 1, name: '景品B', description: null, weight: 10, is_lose: false, lose_message: null, file_id: null as number | null, tag_id: 7, created_at: '', calculated_probability: 50 }
      let prizes = [structuredClone(prizeA), structuredClone(prizeB)]
      const makeSet = () => ({
        id: 1, project_id: 1, name: 'ガチャ', description: null, draw_mode: 'repeatable', probability_mode: 'weight', status: 'active', source_set_id: null,
        pity_enabled: false, pity_count: null, created_at: '', prizes: structuredClone(prizes), roll_count: 0, duplicate_count: 0, has_rolls: false, can_edit: true,
        pt_per_roll: 100, bundles: [], comp_pt: null, haipos_free_rolls: null, pity_rules: [],
        show_rates: false, pickup_rate: 200, sort_order: 0, last_rolled_at: null,
      })
      Object.assign(impl, {
        getSet: async () => makeSet(),
        getProject: async () => ({ id: 1, name: 'イベント' }),
        listTags: async () => [{ id: 7, project_id: 1, gacha_set_id: 1, name: 'SSR', color: '#f00', sort_order: 1, probability: null, created_at: '' }],
        listFiles: async () => ({ items: [fileItem, fileItem2], total: 2, page: 1, page_size: 200, pages: 1 }),
        listPrizeOverrides: async () => [],
        listTargets: async () => [],
        getDesign: async () => null,
        discordState: async () => ({ enabled: false, guild: null, invite_url: null, can_create: false, guilds: [] }),
        updatePrize: async (_p: number, _s: number, id: number, body: any) => {
          const hit = prizes.find((x) => x.id === id)
          if (hit && 'file_id' in body) hit.file_id = body.file_id
        },
        addPrize: async () => {
          const next = { ...structuredClone(prizeA), id: 3, name: 'bonus.png', file_id: 101 }
          prizes.push(next)
          return next
        },
        removePrize: async (_p: number, _s: number, id: number) => {
          prizes = prizes.filter((x) => x.id !== id)
        },
      })
      const se = mountView(m.SetEdit, { pid: 1, sid: 1 })
      await tick()

      // 3a. attach(): open prize 1, open per-row FilePicker, pick file -> focus returns to pk-btn-1
      const row1Btn = mockDoc.getElementById('pr-btn-1')!
      assert.ok(row1Btn)
      row1Btn.props.onClick({})
      await tick()
      const fileBtn1 = mockDoc.getElementById('pk-btn-1')!
      assert.ok(fileBtn1)
      fileBtn1.focus()
      fileBtn1.props.onClick({})
      await tick()
      const rowFileOpt = allNodes(mockDoc.getElementById('pk-1')!).find((n) => n.tag === 'button' && textOf(n).includes('bonus.png'))!
      assert.ok(rowFileOpt)
      rowFileOpt.focus()
      rowFileOpt.props.onClick({})
      await tick()
      assert.equal(mockDoc.activeElement, mockDoc.getElementById('pk-btn-1'))

      // 3b. addFiles(): open 景品を追加 -> ファイルから追加 -> select file & add -> focus returns to ファイルから追加
      const addPrizeBtnTop = allNodes(se.root).find((n) => n.tag === 'button' && textOf(n).includes('景品を追加'))!
      addPrizeBtnTop.props.onClick({})
      await tick()
      const addFileBtn = allNodes(se.root).find((n) => n.tag === 'button' && textOf(n).includes('ファイルから追加'))!
      assert.ok(addFileBtn)
      addFileBtn.focus()
      addFileBtn.props.onClick({})
      await tick()
      const pkNew = mockDoc.getElementById('pk-new')!
      assert.ok(pkNew)
      const selectAllCb = allNodes(pkNew).find((n) => n.tag === 'input' && n.props.type === 'checkbox')!
      assert.ok(selectAllCb)
      selectAllCb.props.onChange({ target: { checked: true } })
      await tick()
      const addManyBtn = allNodes(pkNew).find((n) => n.tag === 'button' && textOf(n).includes('件を追加'))!
      assert.ok(addManyBtn)
      addManyBtn.focus()
      addManyBtn.props.onClick({})
      await tick()
      assert.equal(mockDoc.activeElement, addFileBtn)

      // 3c. deletePrize(): delete prize 1 -> focus moves to adjacent prize 2 row button (pr-btn-2)
      const delBtn1 = allNodes(mockDoc.getElementById('pe-1')!).find((n) => n.tag === 'button' && textOf(n).includes('削除'))!
      assert.ok(delBtn1)
      delBtn1.focus()
      delBtn1.props.onClick({})
      await tick()
      assert.equal(mockDoc.activeElement, mockDoc.getElementById('pr-btn-2'))

      // 3d. deletePrize() remaining prizes until empty -> focus moves to 景品を追加 button
      for (const id of [2, 3]) {
        const rb = mockDoc.getElementById(`pr-btn-${id}`)
        if (!rb) continue
        rb.props.onClick({})
        await tick()
        const db = allNodes(mockDoc.getElementById(`pe-${id}`)!).find((n) => n.tag === 'button' && textOf(n).includes('削除'))!
        db.focus()
        db.props.onClick({})
        await tick()
      }
      const addPrizeBtn = allNodes(se.root).find((n) => n.tag === 'button' && textOf(n).includes('景品を追加'))!
      assert.equal(mockDoc.activeElement, addPrizeBtn)

      se.app.unmount()
    })
  } finally {
    if (prevLs === undefined) delete (globalThis as Record<string, unknown>).localStorage
    else (globalThis as Record<string, unknown>).localStorage = prevLs
    if (prevWin === undefined) delete (globalThis as Record<string, unknown>).window
    else (globalThis as Record<string, unknown>).window = prevWin
    if (prevFetch === undefined) delete (globalThis as Record<string, unknown>).fetch
    else (globalThis as Record<string, unknown>).fetch = prevFetch
  }
})
