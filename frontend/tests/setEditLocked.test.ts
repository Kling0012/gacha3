// 引いた記録のあるガチャ（can_edit = false）では、サーバーが必ず断る確率の入力を出さない（#294）。
// SetEdit.vue を vite で組み立て、DOM の代わりの小さな描画先に載せて、実際に押して・打って確かめる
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
export { toasts } from '/src/toast.ts'
export { createRenderer, h } from 'vue'
export { createRouter, createMemoryHistory } from 'vue-router'
`
type El = { tag: string; props: Record<string, any>; children: El[]; parent: El | null; text: string; [k: string]: any }
const el = (tag: string, text = ''): El => ({ tag, text, props: {}, children: [], parent: null, options: [], addEventListener() {}, removeEventListener() {}, focus() {} })
const detach = (c: El) => { const k = c.parent?.children; if (k) k.splice(k.indexOf(c), 1); c.parent = null }
const all = (n: El): El[] => [n, ...n.children.flatMap(all)]
const textOf = (n: El): string => (n.tag === '#comment' ? '' : n.text + n.children.map(textOf).join(''))
const tick = () => new Promise((r) => setTimeout(r, 10))

let m: any
let impl: any
before(async () => {
  // 組み立てた物が読み込みの時に触るブラウザの口だけを置く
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
      { name: 'entry', resolveId: (id) => (id === 'virtual:setedit' ? '\0setedit' : null), load: (id) => (id === '\0setedit' ? ENTRY : null) },
      vue({ template: { compilerOptions: { hoistStatic: false } } }),
    ],
    build: { write: false, minify: false, modulePreload: false, rollupOptions: { input: 'virtual:setedit', preserveEntrySignatures: 'strict', output: { format: 'es', inlineDynamicImports: true } } },
  }) as Rollup.RollupOutput
  const dir = mkdtempSync(join(tmpdir(), 'setedit-'))
  const file = join(dir, 'bundle.mjs')
  writeFileSync(file, out.output[0].code)
  m = await import(pathToFileURL(file).href)
  rmSync(dir, { recursive: true })
  impl = await m.apiReady()
})

const prize = (id: number, name: string, tag_id: number | null, is_lose = false) => ({ id, gacha_set_id: 1, name, description: null, weight: 10 * id, is_lose, lose_message: is_lose ? '残念' : null, file_id: null, tag_id, created_at: '', calculated_probability: 50 })

// 連携した Discord のサーバー。空なら Bot を使わない配信者
let guilds: unknown[] = []

/** SetEdit を開き、景品の行と「排出率をまとめて変更」を開いた状態にする */
async function open(can_edit: boolean, extra: Record<string, unknown> = {}, stubs: Record<string, unknown> = {}) {
  const saved: unknown[] = []
  const set = {
    id: 1, project_id: 1, name: 'ガチャ', description: null, draw_mode: 'repeatable', probability_mode: 'weight', status: 'active', source_set_id: null,
    pity_enabled: true, pity_count: 50, created_at: '', prizes: [prize(1, '壁紙', 7), prize(2, 'ハズレ券', null, true)], roll_count: can_edit ? 0 : 3, duplicate_count: 0, has_rolls: !can_edit, can_edit,
    pt_per_roll: 100, bundles: [], comp_pt: null, haipos_free_rolls: null, pity_rules: [{ type: 'total_count', n: 100, quantity: 2, reward: { kind: 'tag_at_least', tag_id: 7 } }],
    show_rates: false, pickup_rate: 200, sort_order: 0, last_rolled_at: null, ...extra,
  }
  Object.assign(impl, {
    getSet: async () => structuredClone(set),
    getProject: async () => ({ id: 1, name: 'イベント' }),
    listTags: async () => [{ id: 7, project_id: 1, gacha_set_id: 1, name: 'SSR', color: '#f00', sort_order: 1, probability: null, created_at: '' }],
    listFiles: async () => ({ items: [], total: 0, page: 1, page_size: 200, pages: 1 }),
    updatePrize: async (...a: unknown[]) => { saved.push(a.slice(2)) },
    listPrizeOverrides: async () => [],
    updateSet: async (_p: number, _s: number, body: object) => { saved.push(body); return { ...structuredClone(set), ...body } },
    discordState: async () => ({ enabled: true, guild: null, invite_url: null, can_create: false, guilds: guilds }),
    ...stubs,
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
  const find = (f: (n: El) => boolean) => all(root).filter(f)
  const click = async (n: El | undefined) => { n?.props.onClick({}); await tick() }
  await click(find((n) => n.props.class === 'ge-row')[0])
  await click(find((n) => n.tag === 'button' && textOf(n).includes('排出率をまとめて変更'))[0])
  /** 見出しが label の欄の中の入力 */
  const field = (label: string) => find((n) => n.tag === 'label' && textOf(n).startsWith(label)).flatMap(all).filter((n) => n.tag === 'input' || n.tag === 'select')
  const labelled = (re: RegExp) => find((n) => (n.tag === 'input' || n.tag === 'select' || n.tag === 'button') && re.test(n.props['aria-label'] ?? ''))
  const button = (text: string) => find((n) => n.tag === 'button' && textOf(n).trim() === text)
  return { app, saved, find, click, field, labelled, button, text: () => textOf(root) }
}

test('引いた記録のあるガチャ: 確率に効く入力欄を出さず、今の値は読める', async () => {
  const v = await open(false)
  assert.equal(v.field('重み').length, 0, '重み')
  assert.equal(v.field('レアリティ').length, 0, '景品のレアリティ')
  assert.equal(v.labelled(/の確率$/).length, 0, 'レアリティごとの確率')
  assert.equal(v.labelled(/^天井 \d/).length, 0, '天井')
  assert.equal(v.find((n) => n.props.name === 'draw-mode').length, 0, '引き方')
  for (const t of ['排出率をまとめて変更', '天井を追加', '削除']) assert.equal(v.button(t).length, 0, t)
  const text = v.text()
  assert.match(text, /重み10/, '重みの値')
  assert.match(text, /累計 100 連で天井/, '天井の中身')
  assert.match(text, /SSR 以上 ×2/, '天井の景品')
  assert.equal(v.button('複製して調整').length, 1)
  // 確率に効かない欄は今のまま
  assert.equal(v.field('名前').length > 0, true, '景品の名前')
  assert.equal(v.field('ガチャの名前').length, 1)
  v.app.unmount()
})

test('引いた記録の無いガチャ: 今まで通り確率を入力して保存できる', async () => {
  const v = await open(true)
  const [weight] = v.field('重み')
  weight.props.onChange({ target: { value: '25' } })
  await tick()
  assert.deepEqual(v.saved, [[1, { weight: 25 }]])
  assert.equal(v.labelled(/の確率$/).length, 2)
  assert.equal(v.labelled(/^天井 1/).length > 0, true)
  assert.equal(v.find((n) => n.props.name === 'draw-mode').length, 3)
  assert.equal(v.button('天井を追加').length, 1)
  assert.equal(v.button('削除').length, 1)
  assert.equal(v.button('複製して調整').length, 0)
  v.app.unmount()
})

// ピックアップ（#381）とコンプの対象（#382）: 使う人にだけ出す。ピックアップは確率に効くので抽選済みでは出さない
const check = (v: Awaited<ReturnType<typeof open>>, label: string) => v.field(label).filter((n) => n.props.type === 'checkbox')

test('コンプ・ピックアップを使っていなければ、コンプの対象と倍率の欄を出さない', async () => {
  const v = await open(true)
  assert.equal(check(v, 'コンプの対象').length, 0)
  assert.equal(v.field('同じレアリティの中での出やすさ').length, 0)
  check(v, 'ピックアップ')[0].props.onChange({ target: { checked: true } })
  await tick()
  assert.deepEqual(v.saved, [[1, { is_pickup: true }]])
  v.app.unmount()
})

test('ピックアップの景品があれば倍率を選べ、コンプを設定していればコンプの対象を切り替えられる', async () => {
  const v = await open(true, { comp_pt: 9000, prizes: [{ ...prize(1, '壁紙', 7), is_pickup: true }, prize(2, 'ハズレ券', null, true)] })
  const [rate] = v.field('同じレアリティの中での出やすさ')
  assert.deepEqual(rate.children.filter((o: El) => o.tag === 'option').map((o: El) => textOf(o)), ['1.5 倍', '2 倍', '3 倍', '5 倍'])
  check(v, 'コンプの対象')[0].props.onChange({ target: { checked: false } })
  await tick()
  assert.deepEqual(v.saved, [[1, { comp_eligible: false }]])
  v.app.unmount()
})

test('抽選済み: ピックアップは切り替えられないが、コンプの対象は切り替えられる', async () => {
  const v = await open(false, { comp_pt: 9000, prizes: [{ ...prize(1, '壁紙', 7), is_pickup: true }, prize(2, 'ハズレ券', null, true)] })
  assert.equal(check(v, 'ピックアップ').length, 0)
  assert.equal(v.find((n) => n.tag === 'select' && textOf(n).includes('倍')).length, 0)
  assert.equal(check(v, 'コンプの対象').length, 1)
  assert.match(v.text(), /ピックアップ/)
  v.app.unmount()
})

const OWN = [{ id: 9, target_id: 70, target_name: 'あお', file_id: 40, file_name: '差し替え.png', file_type: 'file' }]

test('引いた記録のあるガチャ: メンバーごとのファイルは出して、削除できる（#383）', async () => {
  const removed: unknown[] = []
  const v = await open(false, {}, { listPrizeOverrides: async () => OWN, removePrizeOverride: async (...a: unknown[]) => { removed.push(a) } })
  assert.match(v.text(), /メンバーごとのファイル1 件/)
  await v.click(v.labelled(/^あお さんのファイルを削除$/)[0])
  assert.deepEqual(removed, [[1, 1, 1, 9]])
  v.app.unmount()
})

test('ハズレの景品にはメンバーごとのファイルを出さない（#383）', async () => {
  const v = await open(true)
  assert.match(v.text(), /メンバーごとのファイル/)
  await v.click(v.find((n) => n.props.class === 'ge-row')[1])
  assert.match(v.text(), /確率 50%/) // ハズレの景品の詳細が開いている
  assert.doesNotMatch(v.text(), /メンバーごとのファイル/)
  v.app.unmount()
})

test('景品の削除を元に戻すと、メンバーごとのファイルも戻る（#383）', async () => {
  const set: unknown[] = []
  const v = await open(true, {}, { listPrizeOverrides: async () => OWN, removePrize: async () => {}, addPrize: async () => ({ id: 99 }), setPrizeOverride: async (...a: unknown[]) => { set.push(a) } })
  await v.click(v.button('削除')[0])
  m.toasts.find((t: any) => t.action?.label === '元に戻す').action.run()
  await tick()
  assert.deepEqual(set, [[1, 1, 99, 70, 40]])
  v.app.unmount()
})

const newOnly = (v: Awaited<ReturnType<typeof open>>) => v.find((n) => n.tag === 'label' && textOf(n).trim() === '新しく取った景品だけ送る').flatMap(all).filter((n) => n.tag === 'input')

test('Discord を連携していなければ「新しく取った景品だけ送る」を出さない', async () => {
  guilds = []
  const v = await open(true)
  assert.equal(newOnly(v).length, 0)
  assert.ok(!v.text().includes('個人チャンネルに送る景品'))
  v.app.unmount()
})

test('Discord を連携していれば抽選済みでも切り替えて保存できる', async () => {
  guilds = [{ id: '9', name: 'サーバー' }]
  const v = await open(false, { discord_new_only: false })
  const [box] = newOnly(v)
  assert.ok(box, '切り替え')
  assert.match(v.text(), /個人チャンネルに送る景品すべて/)
  box.props.onChange({ target: { checked: true } })
  await tick()
  assert.deepEqual(v.saved.at(-1), { discord_new_only: true })
  assert.match(v.text(), /個人チャンネルに送る景品新しい景品だけ/)
  guilds = []
  v.app.unmount()
})

// #275: 抽選済みでも確率に効かない欄（表示の並び・ファイルの差し替え）は直せる。在庫が絡む差し替えと使っている等級の削除は出さない
const file = (id: number, stock_quantity: number | null) => ({ id, project_id: 1, filename: `f${id}`, original_name: `ファイル${id}`, file_size: 1024, mime_type: 'image/png', uploaded_by: 1, file_type: 'file', text_content: null, stock_quantity, created_at: '' })
const twoWins = [prize(1, '壁紙', 7), prize(3, 'ポスター', 7), prize(2, 'ハズレ券', null, true)]

test('抽選済み: 同じ等級の中で上へ・下へ並べ替えて、全部の景品の並びを送る', async () => {
  const sent: unknown[] = []
  const v = await open(false, { prizes: twoWins }, { reorderPrizes: async (_p: number, _s: number, ids: number[]) => { sent.push(ids); return { id: 1, prizes: [] } } })
  const [up] = v.labelled(/^壁紙 を上へ$/), [down] = v.labelled(/^壁紙 を下へ$/)
  assert.ok(up && down, '上へ・下へのボタン')
  assert.equal(up.props.disabled, true, '先頭は上へ動かせない')
  await v.click(down)
  assert.deepEqual(sent, [[3, 1, 2]])
  v.app.unmount()
})

test('景品が 1 つだけの等級には並べ替えのボタンを出さない', async () => {
  const v = await open(true)
  assert.equal(v.labelled(/を(上|下)へ$/).filter((n) => /壁紙/.test(n.props['aria-label'])).length, 0)
  v.app.unmount()
})

async function swap(stocks: [number | null, number | null]) {
  const v = await open(false, { prizes: [{ ...prize(1, '壁紙', 7), file_id: 40, file: file(40, stocks[0]) }, prize(2, 'ハズレ券', null, true)] },
    { listFiles: async () => ({ items: [file(40, stocks[0]), file(41, stocks[1])], total: 2, page: 1, page_size: 50, pages: 1, summary: null }) })
  await v.click(v.button('変更')[0])
  assert.equal(v.button('ファイルを解除').length, 0, '抽選済みはファイルを解除できない')
  await v.click(v.find((n) => n.tag === 'button' && n.props.class === 'item pick' && textOf(n).includes('ファイル41'))[0])
  return v
}

test('抽選済み: 在庫を持たないファイル同士は差し替えを送る', async () => {
  const v = await swap([null, null])
  assert.deepEqual(v.saved, [[1, { file_id: 41 }]])
  assert.doesNotMatch(v.text(), /在庫を設定したファイルを差し替えられません/)
  v.app.unmount()
})

test('抽選済み: 在庫が絡む差し替えは送らず、案内と「複製して調整」を出す', async () => {
  for (const stocks of [[5, null], [null, 3]] as [number | null, number | null][]) {
    const v = await swap(stocks)
    assert.deepEqual(v.saved, [], String(stocks))
    assert.match(v.text(), /抽選したガチャでは、在庫を設定したファイルを差し替えられません。/)
    assert.equal(v.button('複製して調整').length, 2, '確率の欄と案内の 2 か所')
    v.app.unmount()
  }
})

test('抽選済み: 景品が使っている等級は削除を出さず、使っていない等級は出す', async () => {
  const tags = [{ id: 7, project_id: 1, gacha_set_id: 1, name: 'SSR', color: '#f00', sort_order: 1, probability: null, created_at: '' },
    { id: 8, project_id: 1, gacha_set_id: 1, name: 'UR', color: '#00f', sort_order: 2, probability: null, created_at: '' }]
  const drawn = await open(false, {}, { listTags: async () => tags })
  assert.equal(drawn.labelled(/^SSR を削除$/).length, 0)
  assert.equal(drawn.labelled(/^UR を削除$/).length, 1)
  drawn.app.unmount()
  const fresh = await open(true, {}, { listTags: async () => tags })
  assert.equal(fresh.labelled(/^SSR を削除$/).length, 1)
  fresh.app.unmount()
})
