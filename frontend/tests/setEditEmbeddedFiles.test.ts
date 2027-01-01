// SetEdit.vue が listFiles を呼ばずに埋め込み prize.file でファイル名・在庫バッジ・在庫変更・MenuImage の画像判定を行うことを確かめる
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
export { default as SetEdit } from '/src/views/account/SetEdit.vue'
export { apiReady } from '/src/api/index.ts'
export { createRenderer, h } from 'vue'
export { createRouter, createMemoryHistory } from 'vue-router'
`

type El = { tag: string; props: Record<string, any>; children: El[]; parent: El | null; text: string; [k: string]: any }
const el = (tag: string, text = ''): El => ({ tag, text, props: {}, children: [], parent: null, options: [], addEventListener() {}, removeEventListener() {}, focus() {} })
const detach = (c: El) => { const k = c.parent?.children; if (k) k.splice(k.indexOf(c), 1); c.parent = null }
const all = (n: El): El[] => [n, ...n.children.flatMap(all)]
const textOf = (n: El): string => (n.tag === '#comment' ? '' : n.text + n.children.map(textOf).join(''))
const tick = () => new Promise((r) => setTimeout(r, 20))

let m: any
let impl: any
before(async () => {
  const noop = () => {}
  const fakeCtx = {
    fillStyle: '', strokeStyle: '', font: '', textAlign: '', textBaseline: '', lineWidth: 1,
    fillRect: noop, strokeRect: noop, beginPath: noop, roundRect: noop, fill: noop, stroke: noop,
    clip: noop, save: noop, restore: noop, drawImage: noop, fillText: noop,
    measureText: (t: string) => ({ width: t.length * 10 }),
  }
  const fakeCanvas = {
    width: 0, height: 0,
    getContext: () => fakeCtx,
    toBlob: (cb: (b: Blob) => void) => cb(new Blob(['png'], { type: 'image/png' })),
  }
  Object.assign(globalThis, {
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    document: {
      activeElement: null,
      createElement: (tag: string) => (tag === 'canvas' ? { ...fakeCanvas } : {}),
      querySelector: () => null,
      getElementById: () => null,
      addEventListener: noop,
      removeEventListener: noop,
    },
    window: { addEventListener: noop, removeEventListener: noop },
    createImageBitmap: async () => ({ width: 64, height: 64 }),
  })
  if (typeof URL.createObjectURL !== 'function') (URL as any).createObjectURL = () => 'blob:preview'
  if (typeof URL.revokeObjectURL !== 'function') (URL as any).revokeObjectURL = noop

  const out = await build({
    configFile: false, root: ROOT, logLevel: 'error',
    define: { 'process.env.NODE_ENV': '"production"', 'import.meta.env.VITE_SITE': '""' },
    plugins: [
      { name: 'entry', resolveId: (id) => (id === 'virtual:setedit-embed' ? '\0setedit-embed' : null), load: (id) => (id === '\0setedit-embed' ? ENTRY : null) },
      vue({ template: { compilerOptions: { hoistStatic: false } } }),
    ],
    build: { write: false, minify: false, modulePreload: false, rollupOptions: { input: 'virtual:setedit-embed', preserveEntrySignatures: 'strict', output: { format: 'es', inlineDynamicImports: true } } },
  }) as Rollup.RollupOutput
  const dir = mkdtempSync(join(tmpdir(), 'setedit-embed-'))
  const file = join(dir, 'bundle.mjs')
  writeFileSync(file, out.output[0].code)
  m = await import(pathToFileURL(file).href)
  rmSync(dir, { recursive: true })
  impl = await m.apiReady()
})

test('SetEdit: listFiles を 0 回でファイル名・在庫切れバッジ・在庫編集・MenuImage プレビューが動く', async () => {
  let listFilesCalls = 0
  const fileContentCalls: number[] = []
  const stockUpdates: unknown[] = []

  const set = {
    id: 1, project_id: 1, name: '夏ガチャ', description: null, draw_mode: 'repeatable', probability_mode: 'weight', status: 'active', source_set_id: null,
    pity_enabled: false, pity_count: null, created_at: '',
    prizes: [
      {
        id: 1, gacha_set_id: 1, name: 'アクリルキーホルダー', description: null, weight: 50, is_lose: false, lose_message: null,
        file_id: 101, tag_id: 7, created_at: '', calculated_probability: 50,
        file: { id: 101, original_name: 'akkey.png', file_size: 2048, stock_quantity: 0, mime_type: 'image/png' },
      },
      {
        id: 2, gacha_set_id: 1, name: '限定ボイス', description: null, weight: 50, is_lose: false, lose_message: null,
        file_id: 102, tag_id: 7, created_at: '', calculated_probability: 50,
        file: { id: 102, original_name: 'voice.mp3', file_size: 4096, stock_quantity: 3, mime_type: 'audio/mpeg' },
      },
    ],
    roll_count: 0, duplicate_count: 0, has_rolls: false, can_edit: true,
    pt_per_roll: 100, bundles: [], comp_pt: null, haipos_free_rolls: null, pity_rules: [],
    pity_counts_free: false, show_rates: false, pickup_rate: 200, discord_new_only: false, sort_order: 0, last_rolled_at: null,
  }

  Object.assign(impl, {
    getSet: async () => structuredClone(set),
    getProject: async () => ({ id: 1, name: '夏イベント' }),
    listTags: async () => [{ id: 7, project_id: 1, gacha_set_id: 1, name: 'SSR', color: '#f00', sort_order: 1, probability: null, created_at: '' }],
    listFiles: async () => { listFilesCalls++; return { items: [], total: 0, page: 1, page_size: 50, pages: 0, summary: null } },
    listPrizeOverrides: async () => [],
    discordState: async () => ({ enabled: false, guild: null, invite_url: null, can_create: false, guilds: [] }),
    fileContent: async (fid: number) => { fileContentCalls.push(fid); return new Blob(['img'], { type: 'image/png' }) },
    updateFileStock: async (_pid: number, fid: number, stock: number | null) => {
      stockUpdates.push([fid, stock])
      return {
        id: fid, project_id: 1, filename: 'akkey.png', original_name: 'akkey.png', file_size: 2048,
        mime_type: 'image/png', uploaded_by: 1, file_type: 'file', text_content: null, stock_quantity: stock, created_at: '',
      }
    },
  })

  const router = m.createRouter({ history: m.createMemoryHistory(), routes: [{ path: '/:x(.*)*', component: { render: () => null } }] })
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
  }).createApp({ render: () => m.h(m.SetEdit, { pid: 1, sid: 1 }) })
  app.use(router)
  app.component('RouterLink', { setup: (_: unknown, { slots }: any) => () => m.h('a', slots.default?.()) })
  app.mount(root)
  await tick()

  // 1. listFiles は一度も呼ばれない
  assert.equal(listFilesCalls, 0)

  // 2. ファイル名・在庫・在庫切れバッジ・在庫切れ件数が埋め込みデータから出る
  const initialText = textOf(root)
  assert.match(initialText, /akkey\.png · 在庫 在庫切れ/)
  assert.match(initialText, /voice\.mp3 · 在庫 3/)
  assert.match(initialText, /在庫切れ 1/)

  // 3. 在庫を 0 -> 5 に変更すると即座に反映され、在庫切れ件数が 0 になる
  const find = (f: (n: El) => boolean) => all(root).filter(f)
  const stockInput = find((n) => n.tag === 'input' && n.props['aria-label'] === 'アクリルキーホルダー の在庫')[0]
  assert.ok(stockInput)
  stockInput.props.onChange({ target: { value: '5' } })
  await tick()
  assert.deepEqual(stockUpdates, [[101, 5]])
  const afterStockText = textOf(root)
  assert.match(afterStockText, /akkey\.png · 在庫 5/)
  assert.match(afterStockText, /在庫切れ 0/)

  // 4. MenuImage を開くと mime_type が image/png のファイル 101 だけ fileContent が呼ばれる（audio/mpeg の 102 は呼ばれない）
  const menuDetails = find((n) => n.tag === 'details' && textOf(n).includes('お品書き'))[0]
  assert.ok(menuDetails)
  menuDetails.props.onToggle({ target: { open: true } })
  await tick()
  assert.deepEqual(fileContentCalls, [101])
  assert.equal(listFilesCalls, 0)

  app.unmount()
})
