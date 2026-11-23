// 端末の「1 人ごと」の引き方で、在庫は全員の合計で効く（#124-2）。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { exhaustibleLeft, roll, toDraw, type Rng } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha, Workspace } from '../src/domain/types.ts'

function mk(mode: Gacha['draw_mode'], stock: number | null = null): Gacha {
  const p = (local_id: string, weight: number, is_lose = false, stock_quantity: number | null = null) => ({ local_id, name: local_id, tag_local_id: null, weight, is_lose, lose_message: null, stock_quantity })
  return {
    local_id: 'g1', name: '試す', draw_mode: mode, probability_mode: 'weight', pity_count: null, pity_rules: [],
    pt: { pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: null },
    prizes: [p('pA', 1, false, stock), p('pB', 1), p('pL', 1, true)],
  }
}
function wsWith(g: Gacha, n: number): Workspace {
  const ws = emptyWorkspace()
  ws.gachas.push(g)
  for (let i = 1; i <= n; i++) ws.listeners.push({ local_id: `l${i}`, name: `人${i}` })
  return ws
}
const first: Rng = () => 0 // いつも引ける景品の先頭
function draw(ws: Workspace, g: Gacha, l: string, count: number) {
  const o = roll(ws, g, l, { mode: 'count', count }, first)
  ws.draws.unshift(toDraw(o, g.local_id, l, `d-${l}-${ws.draws.length}`))
  return o.results.map((r) => r.prize_local_id)
}

test('1 人ごと: 在庫は全員の合計で効く。まだ引いていない人にも出ない', () => {
  const g = mk('exhaustible_target', 2)
  const ws = wsWith(g, 3)
  assert.deepEqual(draw(ws, g, 'l1', 1), ['pA'])
  assert.deepEqual(draw(ws, g, 'l2', 1), ['pA'])
  // 3 人目はまだ A を引いていないが、在庫 2 は他の 2 人で尽きたので、次の B が出る
  assert.deepEqual(draw(ws, g, 'l3', 1), ['pB'])
})

test('1 人ごと: 残り回数も在庫が尽きた景品を数えない', () => {
  const g = mk('exhaustible_target', 1)
  const ws = wsWith(g, 2)
  draw(ws, g, 'l1', 1)
  assert.equal(exhaustibleLeft(ws, g, 'l2'), 2) // B とハズレ。A は在庫切れ
  assert.equal(exhaustibleLeft(ws, g, null), 2)
})

test('在庫が無ければ 1 人ごとは今までどおり: その人が引いていない景品は引ける', () => {
  const g = mk('exhaustible_target')
  const ws = wsWith(g, 2)
  draw(ws, g, 'l1', 1)
  assert.deepEqual(draw(ws, g, 'l2', 1), ['pA'])
  assert.equal(exhaustibleLeft(ws, g, 'l2'), 2)
})

test('重複あり・セットの引切: 在庫の数え方は今まで通り', () => {
  const r = mk('repeatable', 1)
  const w1 = wsWith(r, 2)
  assert.deepEqual(draw(w1, r, 'l1', 2), ['pA', 'pB'])
  assert.deepEqual(draw(w1, r, 'l2', 2), ['pB', 'pB']) // A は在庫切れ。重複ありなので B は何度でも
  const s = mk('exhaustible_set')
  const w2 = wsWith(s, 2)
  assert.deepEqual(draw(w2, s, 'l1', 1), ['pA'])
  assert.deepEqual(draw(w2, s, 'l2', 1), ['pB'])
  assert.equal(exhaustibleLeft(w2, s, 'l2'), 1)
})
