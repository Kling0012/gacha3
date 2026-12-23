import { fileURLToPath, pathToFileURL } from 'node:url'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { before, test } from 'node:test'
import assert from 'node:assert/strict'
import { build, type Rollup } from 'vite'
import vue from '@vitejs/plugin-vue'
import { canClearPtPerRoll, parseStrictInt, validateRequiredName } from '../src/domain/validate.ts'

test('parseStrictInt: 整数だけを受け付け、文字・小数・範囲外を null に丸めず拒否する', () => {
  assert.deepEqual(parseStrictInt('100', { allowEmpty: true, min: 1 }), { ok: true, value: 100 })
  assert.deepEqual(parseStrictInt('  ', { allowEmpty: true, min: 1 }), { ok: true, value: null })
  assert.deepEqual(parseStrictInt('0', { allowEmpty: true, min: 0 }), { ok: true, value: 0 })
  for (const bad of ['abc', '-5', '0', '1.5', '1e2', '100pt', 'NaN']) {
    const r = parseStrictInt(bad, { allowEmpty: true, min: 1 })
    assert.equal(r.ok, false, `expected reject for "${bad}"`)
  }
  assert.equal(parseStrictInt('', { allowEmpty: false, min: 0 }).ok, false)
  assert.equal(parseStrictInt('-1', { allowEmpty: true, min: 0 }).ok, false)
})

test('canClearPtPerRoll: まとめ買いまたは pt 天井がある時は 1 回の pt を空にできない', () => {
  assert.equal(canClearPtPerRoll(0, false), null)
  assert.ok(canClearPtPerRoll(1, false))
  assert.ok(canClearPtPerRoll(0, true))
  assert.ok(canClearPtPerRoll(2, true))
})

test('validateRequiredName: 空白のみの名前を拒否する', () => {
  assert.deepEqual(validateRequiredName('  SSR  ', 'レアリティの名前'), { ok: true, value: 'SSR' })
  assert.equal(validateRequiredName('', '景品の名前').ok, false)
  assert.equal(validateRequiredName('   ', 'ガチャの名前').ok, false)
})

test('SetEdit / GachaEdit / ProjectSection に window.confirm が残っていない', () => {
  for (const rel of ['views/account/SetEdit.vue', 'views/GachaEdit.vue', 'views/project/ProjectSection.vue']) {
    const src = readFileSync(new URL(`../src/${rel}`, import.meta.url), 'utf8')
    assert.doesNotMatch(src, /\b(?:window\.)?confirm\(/, `${rel} に confirm() が残っています`)
    assert.match(src, /<ConfirmSheet\b/, `${rel} が ConfirmSheet を使っていません`)
  }
})

// ---- 画面コンポーネントの結合テスト（SetEdit / GachaEdit / ProjectSection）
const ROOT = fileURLToPath(new URL('../', import.meta.url))
const ENTRY = `
export { default as SetEdit } from '/src/views/account/SetEdit.vue'
export { default as GachaEdit } from '/src/views/GachaEdit.vue'
export { default as ProjectSection } from '/src/views/project/ProjectSection.vue'
export { apiReady } from '/src/api/index.ts'
export { ws } from '/src/store/workspace.ts'
export { createRenderer, h } from 'vue'
export { createRouter, createMemoryHistory } from 'vue-router'
`
type El = { tag: string; props: Record<string, any>; children: El[]; parent: El | null; text: string; open?: boolean; showModal?: () => void; close?: () => void; classList?: any; style?: any; [k: string]: any }
const el = (tag: string, text = ''): El => ({
  tag, text, props: {}, children: [], parent: null, options: [], open: false,
  classList: { add() {}, remove() {}, contains: () => false },
  style: { transform: '', transition: '', setProperty() {}, removeProperty() {} },
  showModal() { this.open = true },
  close() { this.open = false },
  getRootNode() { return null },
  addEventListener() {}, removeEventListener() {}, focus() {},
})
const detach = (c: El) => { const k = c.parent?.children; if (k) k.splice(k.indexOf(c), 1); c.parent = null }
const all = (n: El): El[] => [n, ...n.children.flatMap(all)]
const textOf = (n: El): string => (n.tag === '#comment' ? '' : n.text + n.children.map(textOf).join(''))
const tick = () => new Promise((r) => setTimeout(r, 15))

let m: any
let impl: any

before(async () => {
  const noop = () => {}
  Object.assign(globalThis, {
    localStorage: { getItem: () => null, setItem: noop, removeItem: noop },
    matchMedia: () => ({ matches: false }),
    document: { activeElement: null, createElement: () => ({}), querySelector: () => null, getElementById: () => null, addEventListener: noop, removeEventListener: noop },
    window: { addEventListener: noop, removeEventListener: noop },
  })
  const out = await build({
    configFile: false, root: ROOT, logLevel: 'error',
    define: { 'process.env.NODE_ENV': '"production"', 'import.meta.env.VITE_SITE': '""' },
    plugins: [
      { name: 'entry', resolveId: (id) => (id === 'virtual:va' ? '\0va' : null), load: (id) => (id === '\0va' ? ENTRY : null) },
      vue({ template: { compilerOptions: { hoistStatic: false } } }),
    ],
    build: { write: false, minify: false, modulePreload: false, rollupOptions: { input: 'virtual:va', preserveEntrySignatures: 'strict', output: { format: 'es', inlineDynamicImports: true } } },
  }) as Rollup.RollupOutput
  const dir = mkdtempSync(join(tmpdir(), 'va-'))
  const file = join(dir, 'bundle.mjs')
  writeFileSync(file, out.output[0].code)
  m = await import(pathToFileURL(file).href)
  rmSync(dir, { recursive: true })
  impl = await m.apiReady()
})

function mountComponent(comp: any, props: Record<string, any>, initialPath = '/') {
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
  }).createApp({ render: () => m.h(comp, props) })
  app.use(router)
  app.component('RouterLink', { setup: (_: unknown, { slots }: any) => () => m.h('a', slots.default?.()) })
  app.mount(root)
  const find = (f: (n: El) => boolean) => all(root).filter(f)
  const byId = (id: string) => find((n) => n.props.id === id)[0]
  const field = (label: string) => find((n) => n.tag === 'label' && textOf(n).startsWith(label)).flatMap(all).filter((n) => n.tag === 'input' || n.tag === 'select' || n.tag === 'textarea')
  return { app, router, root, find, byId, field }
}

test('SetEdit: 不正な数値入力は role=alert を出し null を送らず、保存済み値を保つ', async () => {
  const patches: unknown[] = []
  const set = {
    id: 1, project_id: 1, name: 'テストガチャ', description: null, draw_mode: 'repeatable', probability_mode: 'weight', status: 'active', source_set_id: null,
    pity_enabled: false, pity_count: null, created_at: '',
    prizes: [{ id: 1, gacha_set_id: 1, name: '壁紙', description: null, weight: 10, is_lose: false, lose_message: null, file_id: null, tag_id: 7, created_at: '', calculated_probability: 100 }],
    roll_count: 0, duplicate_count: 0, has_rolls: false, can_edit: true,
    pt_per_roll: 300, bundles: [{ rolls: 10, pt: 2800 }], comp_pt: 5000, haipos_free_rolls: 3,
    pity_rules: [{ type: 'total_pt', n: 3000, quantity: 1, reward: { kind: 'choice' } }],
    show_rates: false, pickup_rate: 200, sort_order: 0, last_rolled_at: null,
  }
  Object.assign(impl, {
    getSet: async () => structuredClone(set),
    getProject: async () => ({ id: 1, name: 'イベント' }),
    listTags: async () => [{ id: 7, project_id: 1, gacha_set_id: 1, name: 'SSR', color: '#f00', sort_order: 1, probability: null, created_at: '' }],
    listFiles: async () => ({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }),
    listPrizeOverrides: async () => [],
    updateSet: async (_p: number, _s: number, body: object) => { patches.push(body); return { ...structuredClone(set), ...body } },
    updatePrize: async (_p: number, _s: number, _id: number, body: object) => { patches.push(body) },
    updateTag: async (_p: number, _id: number, body: object) => { patches.push(body) },
    discordState: async () => ({ enabled: false, guild: null, invite_url: null, can_create: false, guilds: [] }),
  })
  const v = mountComponent(m.SetEdit, { pid: 1, sid: 1 })
  await tick()

  // 1 回 pt に abc / -5 / 空欄（まとめ買い・pt 天井あり）
  const [ppr] = v.field('1 回')
  for (const bad of ['abc', '-5', '']) {
    ppr.props.onChange({ target: { value: bad } })
    await tick()
    const errEl = v.byId('ge-ppr-err')
    assert.equal(errEl?.props.role, 'alert')
    assert.ok(textOf(errEl).trim().length > 0, `1 回 pt="${bad}" でエラー表示`)
  }
  // 配ポス特典・コンプに abc / -5
  const [haipos] = v.field('1 人 1 回の無料回数')
  haipos.props.onChange({ target: { value: 'abc' } })
  await tick()
  assert.equal(v.byId('ge-haipos-err')?.props.role, 'alert')
  assert.ok(textOf(v.byId('ge-haipos-err')).trim().length > 0)

  const [comp] = v.field('全種類の当たりを 1 個ずつ')
  comp.props.onChange({ target: { value: '-5' } })
  await tick()
  assert.equal(v.byId('ge-comp-err')?.props.role, 'alert')
  assert.ok(textOf(v.byId('ge-comp-err')).trim().length > 0)

  assert.deepEqual(patches, [], '不正入力で patch を送らない')

  // 必須名（ガチャ名・景品名・レアリティ名）を空にすると元に戻して role=alert
  const [gname] = v.field('ガチャの名前')
  const gTarget = { value: '   ' }
  gname.props.onChange({ target: gTarget })
  await tick()
  assert.equal(gTarget.value, 'テストガチャ')
  assert.equal(v.byId('ge-name-err')?.props.role, 'alert')
  assert.ok(textOf(v.byId('ge-name-err')).trim().length > 0)

  // 景品行を開いて名前を空にする
  const rowBtn = v.find((n) => n.props.class === 'ge-row')[0]
  rowBtn.props.onClick({})
  await tick()
  const [pname] = v.field('名前')
  const pTarget = { value: '' }
  pname.props.onChange({ target: pTarget })
  await tick()
  assert.equal(pTarget.value, '壁紙')
  assert.equal(v.byId('pe-name-err-1')?.props.role, 'alert')
  assert.ok(textOf(v.byId('pe-name-err-1')).trim().length > 0)

  // レアリティ名を空にする
  const tagInput = v.find((n) => n.tag === 'input' && n.props['aria-label'] === 'レアリティの名前 SSR')[0]
  const tTarget = { value: '' }
  tagInput.props.onChange({ target: tTarget })
  await tick()
  assert.equal(tTarget.value, 'SSR')
  assert.equal(v.byId('ge-tag-err')?.props.role, 'alert')
  assert.ok(textOf(v.byId('ge-tag-err')).trim().length > 0)

  // 天井・まとめ買いのエラー段落が role="alert" と有効な aria-describedby を持つ
  assert.equal(v.byId('pt-0')?.props.role, 'alert')
  assert.equal(v.byId('bd-0')?.props.role, 'alert')

  // 有効な保存で aria-live="polite" の保存ステータスが更新される
  const okTarget = { value: '新しいガチャ名' }
  gname.props.onChange({ target: okTarget })
  await tick()
  assert.deepEqual(patches, [{ name: '新しいガチャ名' }])
  const live = v.find((n) => n.props['aria-live'] === 'polite')[0]
  assert.match(textOf(live), /保存しました/)

  v.app.unmount()
})

test('GachaEdit: 不正数値・空の必須名を拒否し、天井・まとめ買いエラーに role=alert と aria-describedby がある', async () => {
  m.ws.tags = [
    { local_id: 't-ssr', name: 'SSR', color: '#f00', probability: 5, sort_order: 2 },
    { local_id: 't-r', name: 'R', color: '#00f', probability: 95, sort_order: 1 },
  ]
  m.ws.gachas = [{
    local_id: 'g-1', name: 'ローカルガチャ', draw_mode: 'repeatable',
    prizes: [{ local_id: 'p-1', name: 'アクスタ', tag_local_id: 't-ssr', weight: 100, is_lose: false, lose_message: null, stock_quantity: 5 }],
    pt: { pt_per_roll: 300, bundles: [{ rolls: 10, pt: 2800 }], haipos_free_rolls: 2, comp_pt: 5000 },
    pity_count: 50,
    pity_rules: [{ type: 'total_pt', n: 3000, quantity: 1, reward: { kind: 'choice' } }],
  }]
  const v = mountComponent(m.GachaEdit, { id: 'g-1' })
  await tick()

  const [ppr] = v.field('1 回')
  ppr.props.onChange({ target: { value: 'abc' } })
  await tick()
  assert.equal(m.ws.gachas[0].pt.pt_per_roll, 300)
  assert.equal(v.byId('ge-ppr-err')?.props.role, 'alert')
  assert.ok(textOf(v.byId('ge-ppr-err')).trim().length > 0)

  // まとめ買いがあるので空欄も拒否
  ppr.props.onChange({ target: { value: '' } })
  await tick()
  assert.equal(m.ws.gachas[0].pt.pt_per_roll, 300)
  assert.ok(textOf(v.byId('ge-ppr-err')).includes('まとめ買い'))

  // ガチャ名を空にすると元に戻る
  const [gname] = v.field('ガチャの名前')
  const gTarget = { value: '  ' }
  gname.props.onChange({ target: gTarget })
  await tick()
  assert.equal(gTarget.value, 'ローカルガチャ')
  assert.equal(m.ws.gachas[0].name, 'ローカルガチャ')
  assert.equal(v.byId('ge-name-err')?.props.role, 'alert')

  // 天井・まとめ買いのエラー段落が role="alert" と aria-describedby を持つ
  assert.equal(v.byId('pt-all')?.props.role, 'alert')
  assert.equal(v.byId('pt-0')?.props.role, 'alert')
  assert.equal(v.byId('bd-0')?.props.role, 'alert')
  assert.ok(v.find((n) => n.tag === 'input' && n.props['aria-describedby'] === 'pt-all').length > 0)
  assert.ok(v.find((n) => n.tag === 'input' && n.props['aria-describedby'] === 'pt-0').length > 0)
  assert.ok(v.find((n) => n.tag === 'input' && n.props['aria-describedby'] === 'bd-0').length > 0)

  v.app.unmount()
})

test('ProjectSection: アーカイブ失敗でイベント名入力が aria-invalid にならず、自動保存が polite に通知される', async () => {
  const saved: unknown[] = []
  const pj = { id: 1, name: '春イベント', description: '元の説明', is_public: false, allow_search: false, status: 'active' }
  Object.assign(impl, {
    getProject: async () => structuredClone(pj),
    updateProject: async (_pid: number, body: object) => { saved.push(body); Object.assign(pj, body); return structuredClone(pj) },
    archiveProject: async () => { const e = new Error('サーバーエラー') as Error & { status: number }; e.status = 500; throw e },
    discordState: async () => ({ enabled: false, guild: null, invite_url: null, can_create: false, guilds: [] }),
    watchShare: async () => ({ active: false, code: null }),
  })
  const v = mountComponent(m.ProjectSection, { pid: 1, section: 'settings' }, '/p/1/settings')
  await tick()

  // アーカイブ失敗
  const archBtn = v.find((n) => n.tag === 'button' && textOf(n).includes('終了したイベントにする'))[0]
  archBtn.props.onClick({})
  await tick()
  const nameInput = v.field('イベント名')[0]
  assert.equal(nameInput.props['aria-invalid'], false, 'アーカイブ失敗でイベント名入力に aria-invalid が付かない')
  assert.equal(v.byId('pj-action-err')?.props.role, 'alert')
  assert.match(textOf(v.byId('pj-action-err')), /サーバーエラー/)

  // イベント名の自動保存
  nameInput.props['onUpdate:modelValue']('夏イベント')
  nameInput.props.onChange({ target: { value: '夏イベント' } })
  await tick()
  assert.deepEqual(saved, [{ name: '夏イベント' }])
  const live = v.find((n) => n.props['aria-live'] === 'polite')[0]
  assert.match(textOf(live), /保存しました/)

  // イベント名を空欄にすると #pj-err に role=alert が出て aria-invalid=true
  nameInput.props['onUpdate:modelValue']('   ')
  nameInput.props.onChange({ target: { value: '   ' } })
  await tick()
  assert.equal(nameInput.props['aria-invalid'], true)
  assert.equal(v.byId('pj-err')?.props.role, 'alert')
  assert.ok(textOf(v.byId('pj-err')).trim().length > 0)

  v.app.unmount()
})
