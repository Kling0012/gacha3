// #614 一度引いたガチャでは、レアリティの並びを変えられない（サーバーの update_tag と同じく断る）。
// 画面（SetEdit）の「上へ」「下へ」は、まだ直せるガチャ（can_edit）の時だけ出す。名前・色は今まで通り直せる。
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { ApiError } from '../src/api/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

const MSG = '既にガチャ実行履歴があるため、レアリティの並びは変更できません。複製して調整してください'

async function setup() {
  const s = await api.createSet(10, { name: '並び', tags: [] })
  const r = await api.createTag(10, { name: 'R', color: '#00f', sort_order: 1, gacha_set_id: s.id })
  const sr = await api.createTag(10, { name: 'SR', color: '#f0f', sort_order: 2, gacha_set_id: s.id })
  await api.addPrize(10, s.id, { name: 'A', weight: 1, tag_id: r.id })
  const t = await api.createTarget(10, '試す人')
  return { s, r, sr, t }
}

test('デモ: 引いた後のガチャでは、レアリティの並びの変更を断る', async () => {
  const { s, r, sr, t } = await setup()
  await api.roll(10, s.id, { target_id: t.id, count: 1 })
  for (const [tag, order] of [[r, 5], [sr, 0]] as const) {
    await assert.rejects(api.updateTag(10, tag.id, { sort_order: order }), (e: unknown) => e instanceof ApiError && e.status === 400 && e.message === MSG)
  }
  const orders = Object.fromEntries((await api.listTags(10, s.id)).map((x) => [x.id, x.sort_order]))
  assert.deepEqual(orders, { [r.id]: 1, [sr.id]: 2 })
  // 名前・色と、同じ並びの送り直しは通る
  const u = await api.updateTag(10, sr.id, { name: 'SR+', color: '#123456', sort_order: 2 })
  assert.equal(u.name, 'SR+')
})

test('デモ: まだ引いていないガチャは並べ替えられる', async () => {
  const { s, r } = await setup()
  assert.equal((await api.updateTag(10, r.id, { sort_order: 3 })).sort_order, 3)
  assert.equal((await api.listTags(10, s.id)).find((x) => x.id === r.id)!.sort_order, 3)
})

test('SetEdit の「上へ」「下へ」は、直せるガチャの時だけ出す', () => {
  const src = readFileSync(new URL('../src/views/account/SetEdit.vue', import.meta.url), 'utf8')
  for (const dir of ['上へ', '下へ']) {
    const btn = src.split('\n').find((l) => l.includes(`\`\${t.name} を${dir}\``))
    assert.ok(btn, `${dir} のボタンが見つからない`)
    assert.match(btn!, /<button v-if="g\.can_edit"/, `${dir} のボタンが引いた後も出る`)
  }
})
