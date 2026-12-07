// 同じ設定・同じ乱数列なら、端末とサーバーで天井の発動回が同じ（#124）。
// 対応表 tests/fixtures/pity-parity.json はサーバーの試験（backend/tests/test_pity_parity_124.py）と共有する。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { roll, toDraw } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha, PityType } from '../src/domain/types.ts'

interface Case {
  name: string
  rng: number[]
  pity_count: number | null
  haipos: number | null
  prizes: { id: string; weight: number }[]
  rules: { type: PityType; n: number; quantity: number; prize: string }[]
  steps: { count: number; haipos?: boolean }[]
  expect: { fired: number[]; all: boolean }[]
}

const { cases } = JSON.parse(readFileSync(new URL('./fixtures/pity-parity.json', import.meta.url), 'utf8')) as { cases: Case[] }

for (const c of cases) {
  test(c.name, () => {
    const g: Gacha = {
      local_id: 'g1', name: c.name, draw_mode: 'repeatable', probability_mode: 'weight', pity_count: c.pity_count,
      pity_rules: c.rules.map((r) => ({ type: r.type, n: r.n, quantity: r.quantity, reward: { kind: 'prize', prize_local_id: r.prize } })),
      pt: { pt_per_roll: null, bundles: [], comp_pt: null, haipos_free_rolls: c.haipos },
      prizes: c.prizes.map((p) => ({ local_id: p.id, name: p.id, tag_local_id: null, weight: p.weight, is_lose: false, lose_message: null, stock_quantity: null })),
    }
    const ws = emptyWorkspace()
    ws.gachas.push(g)
    ws.listeners.push({ local_id: 'l1', name: 'A' })
    let i = 0
    const rng = () => c.rng[i++ % c.rng.length]!
    const got = c.steps.map((s, k) => {
      const o = roll(ws, g, 'l1', { mode: 'count', count: s.count, haipos: s.haipos }, rng)
      ws.draws.unshift(toDraw(o, g.local_id, 'l1', `d${k}`))
      return {
        fired: o.results.filter((r) => r.is_pity && (r.pity_rule_index ?? -1) >= 0).map((r) => r.pity_rule_index!).sort((a, b) => a - b),
        all: o.results.some((r) => r.pity_rule_index === -1),
      }
    })
    assert.deepEqual(got, c.expect)
  })
}
