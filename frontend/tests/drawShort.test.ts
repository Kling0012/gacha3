// 端末の引切で残りより多く頼んだら、引ける分だけ引いて引けた分だけ記録する（#124-3）。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { listenerState, roll, toDraw, RollError, type Rng, type RollOutcome } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha, Workspace } from '../src/domain/types.ts'

function mk(mode: Gacha['draw_mode'], haipos: number | null = null): Gacha {
  const p = (local_id: string, is_lose = false) => ({ local_id, name: local_id, tag_local_id: null, weight: 1, is_lose, lose_message: null, stock_quantity: null })
  return {
    local_id: 'g1', name: '試す', draw_mode: mode, probability_mode: 'weight', pity_count: null, pity_rules: [],
    pt: { pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: haipos },
    prizes: [p('pA'), p('pB'), p('pL', true)],
  }
}
function wsWith(g: Gacha): Workspace {
  const ws = emptyWorkspace()
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'A' }, { local_id: 'l2', name: 'B' })
  return ws
}
const first: Rng = () => 0
const names = (o: RollOutcome) => o.results.map((r) => r.prize_local_id)

test('10 連と頼んで 3 つしか引けなければ、3 連として記録する', () => {
  const g = mk('exhaustible_target')
  const ws = wsWith(g)
  const o = roll(ws, g, 'l1', { mode: 'count', count: 10 }, first)
  assert.deepEqual(names(o), ['pA', 'pB', 'pL'])
  assert.equal(o.paid_rolls, 3)
  assert.equal(o.pt_spent, 900)
  assert.deepEqual(o.undrawn, { paid: 7, haipos: 0 })
  ws.draws.unshift(toDraw(o, g.local_id, 'l1', 'd1'))
  assert.equal(listenerState(ws, g.local_id, 'l1').rolls, 3)
  assert.equal(listenerState(ws, g.local_id, 'l1').pt, 900)
})

test('不足がないときは記録は頼んだまま', () => {
  const g = mk('exhaustible_target')
  const o = roll(wsWith(g), g, 'l1', { mode: 'count', count: 2 }, first)
  assert.equal(o.paid_rolls, 2)
  assert.equal(o.pt_spent, 600)
  assert.deepEqual(o.undrawn, { paid: 0, haipos: 0 })
})

test('配ポスつき: 有料分で引き切ったら配ポスは使わずに残す', () => {
  const g = mk('exhaustible_target', 1)
  const ws = wsWith(g)
  const o = roll(ws, g, 'l1', { mode: 'count', count: 3, haipos: true }, first)
  assert.deepEqual(names(o), ['pA', 'pB', 'pL'])
  assert.equal(o.paid_rolls, 3)
  assert.equal(o.haipos_rolls, 0)
  assert.equal(o.pt_spent, 900)
  assert.deepEqual(o.undrawn, { paid: 0, haipos: 1 })
  ws.draws.unshift(toDraw(o, g.local_id, 'l1', 'd1'))
  assert.equal(listenerState(ws, g.local_id, 'l1').haiposUsed, false)
})

test('配ポスだけで引くときも引ける分だけ', () => {
  const g = mk('exhaustible_target', 5)
  const o = roll(wsWith(g), g, 'l1', { mode: 'haipos' }, first)
  assert.equal(o.haipos_rolls, 3)
  assert.equal(o.pt_spent, 0)
  assert.deepEqual(o.undrawn, { paid: 0, haipos: 2 })
})

test('pt 指定も引けた分だけ。余った pt は戻る', () => {
  const g = mk('exhaustible_target')
  const o = roll(wsWith(g), g, 'l1', { mode: 'pt', pt: 3000 }, first)
  assert.equal(o.paid_rolls, 3)
  assert.equal(o.pt_spent, 900)
  assert.equal(o.pt_leftover, 2100)
})

test('全部引き切った後は、引けないと知らせる', () => {
  const g = mk('exhaustible_target')
  const ws = wsWith(g)
  const o = roll(ws, g, 'l1', { mode: 'count', count: 10 }, first)
  ws.draws.unshift(toDraw(o, g.local_id, 'l1', 'd1'))
  assert.throws(() => roll(ws, g, 'l1', { mode: 'count', count: 1 }, first), (e: unknown) => e instanceof RollError && e.message === '引ける景品がもうありません')
})

test('重複ありで在庫が全部切れても、引けた分だけ記録する', () => {
  const g = mk('repeatable')
  for (const p of g.prizes) p.stock_quantity = 2
  const o = roll(wsWith(g), g, 'l1', { mode: 'count', count: 10 }, first)
  assert.equal(o.results.length, 6)
  assert.equal(o.paid_rolls, 6)
  assert.equal(o.pt_spent, 1800)
})
