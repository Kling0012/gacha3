// #586 「SR 以上」の天井を保存した後にレアリティを上に足す・並べ替えると、サーバーに残る天井の対象（tag_ids）が古いまま。
// サーバーの抽選（gacha_engine.apply_pity_rules）は tag_ids だけで「SR 以上」を見るので、新しい UR は「SR 以上」に入らない。
// 直せる間（can_edit）は、レアリティを足す・動かす・消した後に天井を送り直して、今の並びの tag_ids にする。
// 抽選した後（can_edit でない）はサーバーが天井の変更を断るので送らない（決まりの判断として残す）。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import type { GachaSet, PrizeTag, ServerPityRule } from '../src/api/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { http } = await import('../src/api/http.ts')
const { pityToResync } = await import('../src/components/account/util.ts')

// 小さな偽のサーバー: 送られた天井の決まりをそのまま持つ（サーバーの update_gacha_set と同じく tag_ids を作り直さない）
const tags = [
  { id: 1, project_id: 3, gacha_set_id: 7, name: 'N', color: null, probability: null, sort_order: 0, created_at: '' },
  { id: 2, project_id: 3, gacha_set_id: 7, name: 'R', color: null, probability: null, sort_order: 1, created_at: '' },
  { id: 3, project_id: 3, gacha_set_id: 7, name: 'SR', color: null, probability: null, sort_order: 2, created_at: '' },
  { id: 4, project_id: 3, gacha_set_id: 7, name: 'SSR', color: null, probability: null, sort_order: 3, created_at: '' },
]
const set: Record<string, unknown> = { id: 7, project_id: 3, name: 'G', draw_mode: 'repeatable', probability_mode: 'weight', status: 'draft', prizes: [], pity_rules: [], pity_count: null, can_edit: true }
globalThis.fetch = (async (u: string, init?: RequestInit) => {
  const url = String(u), method = init?.method ?? 'GET'
  const body = init?.body ? JSON.parse(String(init.body)) : null
  let out: unknown = {}
  if (url.includes('/tags') && method === 'GET') out = { items: tags }
  else if (url.endsWith('/tags') && method === 'POST') { const t = { id: 10 + tags.length, project_id: 3, created_at: '', probability: null, ...body }; tags.push(t); out = t }
  else if (url.includes('/gacha-sets/7') && method === 'PATCH') { Object.assign(set, body); out = set }
  else if (url.includes('/gacha-sets/7')) out = set
  return new Response(JSON.stringify(out), { status: 200, headers: { 'Content-Type': 'application/json' } })
}) as typeof fetch

test('「SR 以上」の確定枠を保存してから一番上に UR を足し、送り直すと、サーバーの天井の対象にも UR が入る', async () => {
  await http.updateSet(3, 7, { pity_rules: [{ type: 'per_draw', n: 10, quantity: 1, reward: { kind: 'tag_at_least', tag_id: 3 } }] })
  assert.deepEqual([...(set.pity_rules as { tag_ids: number[] }[])[0].tag_ids].sort(), [3, 4])
  // SetEdit の addRarity と同じ: 一番上の並びでレアリティを作る
  const ur = await http.createTag(3, { name: 'UR', color: '#f00', sort_order: 4, gacha_set_id: 7 })
  const g = await http.getSet(3, 7)
  // SetEdit の tagCall の後と同じ: 送り直す天井があれば送る
  const rules = pityToResync(g, await http.listTags(3, 7))
  assert.ok(rules, '直せるガチャの「〜以上」の天井は送り直す')
  await http.updateSet(3, 7, { pity_rules: rules })
  assert.ok((set.pity_rules as { tag_ids: number[] }[])[0].tag_ids.includes(ur.id), 'UR が「SR 以上」に入っていない（サーバーは UR を対象外として扱う）')
  assert.deepEqual((await http.getSet(3, 7)).pity_rules[0].reward, { kind: 'tag_at_least', tag_id: 3 }) // 画面は「SR 以上」のまま
})

const tag = (id: number, sort_order: number): PrizeTag => ({ id, project_id: 1, gacha_set_id: 1, name: `t${id}`, color: null, probability: null, sort_order, created_at: '' })
const at = (tag_id: number): ServerPityRule => ({ type: 'every_n', n: 10, quantity: 1, reward: { kind: 'tag_at_least', tag_id } })
const g = (x: Partial<GachaSet>) => ({ can_edit: true, pity_rules: [at(1)], ...x }) as Pick<GachaSet, 'can_edit' | 'pity_rules'>

test('送り直すのは、直せるガチャに「〜以上」の天井がある時だけ', () => {
  const ts = [tag(1, 0), tag(2, 1)]
  assert.deepEqual(pityToResync(g({}), ts), [at(1)])
  // 抽選した後はサーバーが天井の変更を断るので送らない
  assert.equal(pityToResync(g({ can_edit: false }), ts), null)
  // 「〜以上」が無ければ tag_ids は無いので送らない
  assert.equal(pityToResync(g({ pity_rules: [{ type: 'every_n', n: 10, quantity: 1, reward: { kind: 'prize', prize_id: 5 } }] }), ts), null)
  assert.equal(pityToResync(g({ pity_rules: [] }), ts), null)
})

test('「〜以上」の元のレアリティが消えていれば送らない（対象が空になって天井が効かなくなるため）', () => {
  assert.equal(pityToResync(g({ pity_rules: [at(9)] }), [tag(1, 0)]), null)
})

test('SetEdit はレアリティを足す・動かす・消した後に天井を送り直す（色・名前の変更では送らない）', () => {
  const src = readFileSync(new URL('../src/views/account/SetEdit.vue', import.meta.url), 'utf8')
  for (const fn of ['addRarity', 'moveTag', 'delTag']) {
    const body = src.slice(src.indexOf(`function ${fn}(`), src.indexOf('\n}\n', src.indexOf(`function ${fn}(`)))
    assert.match(body, /tagCall\([\s\S]*, true\)/, `${fn} は天井を送り直す`)
  }
  assert.match(src, /pityToResync\(/)
  assert.doesNotMatch(src, /api\.updateTag\(pid, t\.id, \{ (color|name):[^\n]*, true\)/)
})
