import { test } from 'node:test'
import assert from 'node:assert/strict'
import { roll, exhaustibleLeft } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha, PityRule } from '../src/domain/types.ts'

const prize = (id: string, w: number) => ({ local_id: id, name: id, tag_local_id: null, weight: w, is_lose: false, lose_message: null, stock_quantity: null })
const gacha = (rules: PityRule[] = []): Gacha => ({ local_id: 'g1', name: 'x', draw_mode: 'exhaustible_target', probability_mode: 'weight', pity_count: null, pity_rules: rules,
  pt: { pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: null }, prizes: [prize('A', 1), prize('B', 1), prize('Z', 0)] })
const setup = (g: Gacha) => { const ws = emptyWorkspace(); ws.gachas.push(g); ws.listeners.push({ local_id: 'l1', name: 'A' }); return ws }

test('#514 重み 0 の景品は引切型の残りの回数に数えない', () => {
  const g = gacha()
  assert.equal(exhaustibleLeft(setup(g), g, 'l1'), 2)
})

test('#514 重み 0 の景品は通常の抽選に出ず、引ける分だけ引く', () => {
  const g = gacha()
  const o = roll(setup(g), g, 'l1', { mode: 'count', count: 3 }, () => 0)
  assert.deepEqual(o.results.map((r) => r.prize_local_id).sort(), ['A', 'B'])
  assert.equal(o.pt_spent, 600)
})

test('#514 重み 0 の景品も天井の景品には出る', () => {
  const g = gacha([{ type: 'total_count', n: 2, quantity: 1, reward: { kind: 'prize', prize_local_id: 'Z' } }])
  const o = roll(setup(g), g, 'l1', { mode: 'count', count: 2 }, () => 0)
  const z = o.results.find((r) => r.prize_local_id === 'Z')
  assert.ok(z && z.is_pity)
})
