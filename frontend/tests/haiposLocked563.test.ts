// 引いた後のガチャの「配ポス特典」（#563）: サーバー（gacha_engine.update_gacha_set）は free_roll_count の変更を 400 で断る（PRICE_OK に無い）。
// 画面は can_edit で入力欄を隠し、デモも同じ欄を同じ 400 で断る。値段と見せ方は引いた後も変えられる
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

const MSG = '既にガチャ実行履歴があるため編集できません。複製して新しいセットを作成してください。'

test('デモ: 引いた後のガチャで配ポス特典を変えると、サーバーと同じ 400 と文言で断り、値は変わらない', async () => {
  const before = await api.getSet(10, 50)
  assert.equal(before.has_rolls, true)
  await assert.rejects(api.updateSet(10, 50, { haipos_free_rolls: 3 }), (e: { status: number; message: string }) => e.status === 400 && e.message === MSG)
  // 値段と一緒に送っても、断られる欄が混じれば全部断る（サーバーは送った欄の全部が PRICE_OK の時だけ通す）
  await assert.rejects(api.updateSet(10, 50, { pt_per_roll: 400, haipos_free_rolls: 3 }), (e: { status: number }) => e.status === 400)
  const after = await api.getSet(10, 50)
  assert.equal(after.haipos_free_rolls, before.haipos_free_rolls)
  assert.equal(after.pt_per_roll, before.pt_per_roll)
})

test('デモ: 引いた後のガチャで引き方・天井も同じく断る', async () => {
  await assert.rejects(api.updateSet(10, 50, { draw_mode: 'exhaustible_set' }), (e: { status: number }) => e.status === 400)
  await assert.rejects(api.updateSet(10, 50, { pity_enabled: true, pity_count: 5 }), (e: { status: number }) => e.status === 400)
})

test('デモ: 引いた後のガチャでも値段（1 回の pt・まとめ買い・コンプ）と見せ方は変えられる', async () => {
  const s = await api.updateSet(10, 50, { pt_per_roll: 400, comp_pt: 40000, bundles: [{ rolls: 10, pt: 3600 }], name: '名前', description: '説明', show_rates: true, discord_new_only: true })
  assert.equal(s.pt_per_roll, 400)
  assert.equal(s.comp_pt, 40000)
  assert.deepEqual(s.bundles, [{ rolls: 10, pt: 3600 }])
  assert.equal(s.name, '名前')
})

test('デモ: 引く前のガチャなら配ポス特典は変えられる', async () => {
  const c = await api.createSet(10, { name: '新しい' })
  assert.equal(c.has_rolls, false)
  const s = await api.updateSet(10, c.id, { haipos_free_rolls: 3 })
  assert.equal(s.haipos_free_rolls, 3)
})

test('画面: 抽選済み（can_edit=false）のガチャでは配ポス特典の入力欄を出さず、抽選済みの印を出す', () => {
  const src = readFileSync(new URL('../src/views/account/SetEdit.vue', import.meta.url), 'utf8')
  const i = src.indexOf('patch({ haipos_free_rolls')
  assert.ok(i > 0)
  const start = src.lastIndexOf('<details', i)
  const block = src.slice(start, src.indexOf('</details>', i))
  assert.match(src.slice(start, i), /v-if="g\.can_edit"/, '配ポス特典の入力欄が can_edit で隠れていない')
  assert.match(block, /v-else[^>]*>[^<]*1 人 1 回の無料回数[\s\S]*抽選済み/, '抽選済みの時の読むだけの表示が無い')
})
