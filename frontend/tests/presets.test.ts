import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createFromPreset, PRESETS, presetPlan, rulesFor } from '../src/domain/presets.ts'

test('プリセット: 端末の雛形と同じ 4 つ（空のガチャは「新しく作る」）', () => {
  assert.deepEqual(PRESETS.map((p) => p.id), ['yami', 'digital', 'real', 'role'])
  assert.ok(PRESETS.every((p) => p.prizes > 0))
  assert.deepEqual(PRESETS.map((p) => [p.name, p.price]), [['闇ガチャ', '1回 10pt'], ['デジタルガチャ', '1回 300pt'], ['リアグガチャ', '1回 500pt'], ['役職ガチャ', '1回 100pt']])
})

test('プリセット: 無いレアリティだけ作り、ある物は名前で使う', () => {
  const none = presetPlan('digital', [])
  assert.deepEqual(none.createTags.map((t) => [t.name, t.sort_order]), [['SSR', 3], ['SR', 2], ['R', 1], ['N', 0]])
  const some = presetPlan('digital', [{ name: 'ssr', sort_order: 10 }, { name: 'N', sort_order: 4 }])
  assert.deepEqual(some.createTags.map((t) => [t.name, t.sort_order]), [['SR', 9], ['R', 8]])
  const all = presetPlan('yami', [{ name: 'SSR', sort_order: 3 }, { name: 'SR', sort_order: 2 }, { name: 'R', sort_order: 1 }])
  assert.deepEqual(all.createTags, [])
})

test('プリセット: 重みは整数で比率を保つ・ハズレはレアリティ無し・役職ガチャだけテキスト', () => {
  const role = presetPlan('role', [])
  assert.deepEqual(role.prizes.map((p) => p.weight), [30, 120, 175, 175, 250, 250])
  assert.ok(role.prizes.every((p) => p.text))
  const yami = presetPlan('yami', [])
  const lose = yami.prizes.find((p) => p.is_lose)!
  assert.equal(lose.tag, null)
  assert.equal(lose.lose_message, '残念…また来てね')
  assert.ok(yami.prizes.every((p) => !p.text))
  assert.equal(yami.pt_per_roll, 10)
})

test('プリセット: 天井の決まりを作った後のレアリティの id に直す', () => {
  const plan = presetPlan('digital', [])
  assert.deepEqual(rulesFor(plan, [{ id: 7, name: 'SR' }]), [{ type: 'per_draw', n: 11, quantity: 1, reward: { kind: 'tag_at_least', tag_id: 7 } }])
  assert.deepEqual(rulesFor(plan, []), [])
})

function fake(failAt = -1) {
  const tags: { id: number; name: string; sort_order: number; color: string | null }[] = [{ id: 1, name: 'SSR', sort_order: 3, color: null }]
  const calls: string[] = []
  let n = 100, added = 0
  const api = {
    listTags: async () => tags.map((t) => ({ ...t, project_id: 1, probability: null, created_at: '' })),
    createTag: async (_pid: number, b: { name: string; sort_order: number; color?: string | null }) => { tags.push({ id: ++n, name: b.name, sort_order: b.sort_order, color: b.color ?? null }); calls.push(`tag:${b.name}`); return {} as never },
    createSet: async (_pid: number, b: Record<string, unknown>) => { calls.push(`set:${b.name}:${b.pt_per_roll}:${(b.pity_rules as unknown[] | undefined)?.length ?? 0}`); return { id: 50 } as never },
    addPrize: async (_pid: number, _sid: number, b: { name?: string; placeholder?: boolean; tag_id?: number | null }) => {
      if (added++ === failAt) throw new Error('x')
      calls.push(`prize:${b.name}:${b.placeholder ? 'p' : 't'}:${b.tag_id ?? '-'}`); return {} as never
    },
    deleteSet: async () => { calls.push('delete'); return undefined as never },
    getSet: async () => ({ id: 50, name: 'ok' }) as never,
  }
  return { api, calls }
}

test('プリセットから作る: レアリティ→ガチャ→景品の仮置き', async () => {
  const { api, calls } = fake()
  await createFromPreset(api as never, 1, 'digital', { name: ' ' })
  assert.deepEqual(calls.slice(0, 4), ['tag:SR', 'tag:R', 'tag:N', 'set:デジタルガチャ:300:1'])
  assert.equal(calls[4], 'prize:ボイス「ただいま」:p:1')
  assert.equal(calls.length, 4 + 6)
})

test('プリセットから作る: 景品の途中で失敗したら作りかけのガチャを消す', async () => {
  const { api, calls } = fake(2)
  await assert.rejects(createFromPreset(api as never, 1, 'role', { name: '肩書き' }))
  assert.equal(calls.at(-1), 'delete')
  assert.ok(calls.includes('set:肩書き:100:0'))
})
