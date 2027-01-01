// FilePicker.vue のサーバー側ページング・デバウンス検索・古い応答破棄・ページ/検索をまたぐ複数選択を確かめる
import { fileURLToPath, pathToFileURL } from 'node:url'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { before, test } from 'node:test'
import assert from 'node:assert/strict'
import { build, type Rollup } from 'vite'
import vue from '@vitejs/plugin-vue'

const ROOT = fileURLToPath(new URL('../', import.meta.url))
const ENTRY = `
export { default as FilePicker } from '/src/components/account/FilePicker.vue'
export { apiReady } from '/src/api/index.ts'
export { createRenderer, h, ref } from 'vue'
`

type El = { tag: string; props: Record<string, any>; children: El[]; parent: El | null; text: string; [k: string]: any }
const el = (tag: string, text = ''): El => ({ tag, text, props: {}, children: [], parent: null, options: [], addEventListener() {}, removeEventListener() {}, focus() {} })
const detach = (c: El) => { const k = c.parent?.children; if (k) k.splice(k.indexOf(c), 1); c.parent = null }
const all = (n: El): El[] => [n, ...n.children.flatMap(all)]
const textOf = (n: El): string => (n.tag === '#comment' ? '' : n.text + n.children.map(textOf).join(''))
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms))

let m: any
let impl: any
before(async () => {
  const noop = () => {}
  Object.assign(globalThis, {
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    document: { activeElement: null, createElement: () => ({}), querySelector: () => null, getElementById: () => null, addEventListener: noop, removeEventListener: noop },
    window: { addEventListener: noop, removeEventListener: noop },
  })
  const out = await build({
    configFile: false, root: ROOT, logLevel: 'error',
    define: { 'process.env.NODE_ENV': '"production"', 'import.meta.env.VITE_SITE': '""' },
    plugins: [
      { name: 'entry', resolveId: (id) => (id === 'virtual:filepicker' ? '\0filepicker' : null), load: (id) => (id === '\0filepicker' ? ENTRY : null) },
      vue({ template: { compilerOptions: { hoistStatic: false } } }),
    ],
    build: { write: false, minify: false, modulePreload: false, rollupOptions: { input: 'virtual:filepicker', preserveEntrySignatures: 'strict', output: { format: 'es', inlineDynamicImports: true } } },
  }) as Rollup.RollupOutput
  const dir = mkdtempSync(join(tmpdir(), 'filepicker-'))
  const file = join(dir, 'bundle.mjs')
  writeFileSync(file, out.output[0].code)
  m = await import(pathToFileURL(file).href)
  rmSync(dir, { recursive: true })
  impl = await m.apiReady()
})

const makeFile = (id: number, name = `file-${id}.png`) => ({
  id, project_id: 1, filename: `s-${id}`, original_name: name, file_size: 1024,
  mime_type: 'image/png', uploaded_by: 1, file_type: 'file' as const, text_content: null, stock_quantity: null, created_at: '',
})

function mountPicker(props: Record<string, unknown>, onPickMany?: (fs: any[]) => void) {
  const root = el('root')
  const app = m.createRenderer({
    createElement: (tag: string) => el(tag),
    createText: (t: string) => el('#text', t),
    createComment: () => el('#comment'),
    setText: (n: El, t: string) => { n.text = t },
    setElementText: (n: El, t: string) => { n.children = []; n.text = t },
    insert: (c: El, p: El, anchor?: El | null) => { detach(c); c.parent = p; p.children.splice(anchor ? p.children.indexOf(anchor) : p.children.length, 0, c) },
    remove: detach,
    parentNode: (n: El) => n.parent,
    nextSibling: (n: El) => n.parent?.children[n.parent.children.indexOf(n) + 1] ?? null,
    patchProp: (n: El, key: string, _prev: unknown, next: unknown) => { n.props[key] = next },
  }).createApp({ render: () => m.h(m.FilePicker, { pid: 1, label: 'ファイル選択', ...props, onPickMany }) })
  app.mount(root)
  const find = (f: (n: El) => boolean) => all(root).filter(f)
  return { app, root, find, text: () => textOf(root) }
}

test('FilePicker: 初回は page=1, page_size=50, include_summary=false, include_text_content=false で 1 回だけ呼び、さらに表示で page=2 を追記し、検索をまたいで複数選択できる', async () => {
  const calls: any[] = []
  const dataset = Array.from({ length: 75 }, (_, i) => makeFile(i + 1, i === 60 ? 'special-item.png' : `prize-${i + 1}.png`))
  const picked: any[][] = []

  impl.listFiles = async (_pid: number, q: any = {}) => {
    calls.push(q)
    const ex = new Set(q.exclude_ids ?? [])
    let items = dataset.filter((f) => !ex.has(f.id))
    if (q.search) items = items.filter((f) => f.original_name.toLowerCase().includes(q.search.toLowerCase()))
    const page = q.page ?? 1, size = q.page_size ?? 50
    return {
      items: items.slice((page - 1) * size, page * size),
      total: items.length,
      page,
      page_size: size,
      pages: Math.ceil(items.length / size),
      summary: null,
    }
  }

  const v = mountPicker({ multiple: true, exclude: [1, 2] }, (fs) => picked.push(fs))
  await wait(20)

  // 初回リクエストは 1 回だけ、仕様通りのパラメータ
  assert.equal(calls.length, 1)
  assert.deepEqual(calls[0], {
    search: undefined,
    exclude_ids: [1, 2],
    page: 1,
    page_size: 50,
    include_summary: false,
    include_text_content: false,
  })
  // 75 - 2 = 73 件のうち 50 件表示、残り 23 件
  assert.equal(v.find((n) => n.tag === 'li').length, 50)
  assert.match(v.text(), /残り 23 件/)

  // 1 ページ目で prize-3.png を選択
  const checkboxes = () => v.find((n) => n.tag === 'input' && n.props.type === 'checkbox')
  // checkboxes()[0] は「表示中をすべて選択」、[1] が最初のアイテム (id=3)
  checkboxes()[1].props.onChange({})
  await wait(10)
  assert.match(v.text(), /選んだ 1 件を追加/)

  // 「さらに表示」で page=2 を読み込み追記
  const moreBtn = v.find((n) => n.tag === 'button' && textOf(n).includes('さらに表示'))[0]
  assert.ok(moreBtn)
  moreBtn.props.onClick({})
  await wait(20)
  assert.equal(calls.length, 2)
  assert.equal(calls[1].page, 2)
  assert.equal(v.find((n) => n.tag === 'li').length, 73)

  // 検索欄に入力（250ms デバウンス）して special-item.png (id=61) を追加選択
  const searchInput = v.find((n) => n.tag === 'input' && n.props.type === 'search')[0]
  assert.ok(searchInput)
  searchInput.props['onUpdate:modelValue']('special')
  await wait(300)
  assert.equal(calls.length, 3)
  assert.equal(calls[2].search, 'special')
  assert.equal(calls[2].page, 1)
  assert.equal(v.find((n) => n.tag === 'li').length, 1)
  // total=1 でも検索語があるので検索欄は消えない
  assert.equal(v.find((n) => n.tag === 'input' && n.props.type === 'search').length, 1)

  // special-item.png をチェックすると、1 ページ目で選んだ id=3 も保持されて 2 件になる
  checkboxes()[1].props.onChange({})
  await wait(10)
  assert.match(v.text(), /選んだ 2 件を追加/)

  const addBtn = v.find((n) => n.tag === 'button' && textOf(n).includes('選んだ 2 件を追加'))[0]
  addBtn.props.onClick({})
  await wait(10)
  assert.equal(picked.length, 1)
  assert.deepEqual(picked[0].map((f: any) => f.id), [3, 61])

  v.app.unmount()
})

test('FilePicker: 遅れて返った古い検索応答は無視する', async () => {
  const resolvers: Array<() => void> = []
  impl.listFiles = (_pid: number, q: any = {}) => new Promise((resolve) => {
    const item = makeFile(q.search === 'second' ? 200 : q.search === 'first' ? 100 : 1, q.search ? `hit-${q.search}.png` : 'initial.png')
    const finish = () => resolve({ items: [item], total: 20, page: 1, page_size: 50, pages: 1, summary: null })
    if (q.search === 'first') resolvers.push(finish)
    else finish()
  })

  const v = mountPicker({})
  await wait(20)
  const searchInput = v.find((n) => n.tag === 'input' && n.props.type === 'search')[0]
  searchInput.props['onUpdate:modelValue']('first')
  await wait(280)
  searchInput.props['onUpdate:modelValue']('second')
  await wait(280)
  // second が先に反映
  assert.match(v.text(), /hit-second\.png/)
  // 遅れて first が返っても上書きしない
  resolvers.forEach((r) => r())
  await wait(20)
  assert.match(v.text(), /hit-second\.png/)
  assert.doesNotMatch(v.text(), /hit-first\.png/)

  v.app.unmount()
})
