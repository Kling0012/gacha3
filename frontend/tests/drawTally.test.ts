// 引いた記録は 1000 件で古い物から消える。天井・配ポス・在庫の数えが戻らないよう、消えた分の累計を別に持つ（#124-4）。
// 今のブラウザに保存されているデータ（累計を持たない）はそのまま読める。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { exhaustibleLeft, listenerState, nextPities, roll, toDraw, type Rng } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import { addDraw, exportJson, importJson, removeGacha, ws } from '../src/store/workspace.ts'
import { MAX_DRAWS, type Draw, type Gacha, type Workspace } from '../src/domain/types.ts'

const first: Rng = () => 0 // いつも引ける景品の先頭
let seq = 0
function mkGacha(mode: Gacha['draw_mode'], id = 'g1'): Gacha {
  const p = (local_id: string, is_lose = false) => ({ local_id, name: local_id, tag_local_id: null, weight: 1, is_lose, lose_message: null, stock_quantity: null as number | null })
  return {
    local_id: id, name: '試す', draw_mode: mode, probability_mode: 'weight', pity_count: null, pity_rules: [],
    pt: { pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: null }, prizes: [p('pA'), p('pB'), p('pL', true)],
  }
}
function reset(mode: Gacha['draw_mode'] = 'repeatable', id = 'g1'): Gacha {
  Object.assign(ws, emptyWorkspace())
  const g = mkGacha(mode, id)
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'A' }, { local_id: 'l2', name: 'B' })
  return g
}
/** 記録 1 件（有料の連数は 1 連ごとに 1 件にまとめてよいので、ここでは 1 件 = 1 連として作る） */
function line(l: string, x: { paid?: number; haipos?: number; pt?: number; prizes: string[] }, gid = 'g1'): Draw {
  const at = new Date(Date.UTC(2026, 0, 1, 0, 0, seq++)).toISOString()
  return { local_id: `d${seq}`, gacha_local_id: gid, listener_local_id: l, kind: 'count', pt_spent: x.pt ?? (x.paid ?? 0) * 300, paid_rolls: x.paid ?? 0, haipos_rolls: x.haipos ?? 0, at, results: x.prizes.map((prize_local_id) => ({ prize_local_id, is_pity: false })) }
}
const plain = (w: Workspace): Workspace => JSON.parse(JSON.stringify(w))

test('1000 件を超えて古い記録が消えても、天井の累計・pt・配ポスは戻らない', () => {
  const g = reset()
  g.pt.haipos_free_rolls = 1
  g.pity_rules = [{ type: 'total_count', n: 1100, quantity: 1, reward: { kind: 'prize', prize_local_id: 'pB' } }]
  addDraw(line('l1', { haipos: 1, prizes: ['pA'] })) // いちばん古い記録: 配ポス
  for (let i = 0; i < 1199; i++) addDraw(line('l1', { paid: 1, prizes: ['pB'] }))
  assert.equal(ws.draws.length, MAX_DRAWS)
  assert.ok(ws.draws.every((d) => d.haipos_rolls === 0)) // 配ポスの記録はもう残っていない
  const st = listenerState(ws, g.local_id, 'l1')
  assert.equal(st.rolls, 1200)
  assert.equal(st.pt, 1199 * 300)
  assert.equal(st.haiposUsed, true)
  // 1100 連の回数天井はもう越えている
  assert.equal(nextPities(ws, g, 'l1').some((p) => p.label === '回数天井'), false)
})

test('保存して読み直しても同じ数え', () => {
  const g = reset()
  for (let i = 0; i < 1205; i++) addDraw(line(i % 2 ? 'l1' : 'l2', { paid: 1, prizes: ['pA'] }))
  const before = listenerState(ws, g.local_id, 'l1')
  assert.equal(before.rolls, 602)
  assert.deepEqual(listenerState(plain(ws), g.local_id, 'l1'), before)
  assert.equal(importJson(exportJson()), null)
  assert.deepEqual(listenerState(ws, g.local_id, 'l1'), before)
})

test('在庫で出なくなった景品が、記録が消えたことでまた出ることはない', () => {
  const g = reset()
  g.prizes[0]!.stock_quantity = 3
  for (let i = 0; i < 3; i++) addDraw(line('l1', { paid: 1, prizes: ['pA'] }))
  for (let i = 0; i < 1000; i++) addDraw(line('l2', { paid: 1, prizes: ['pB'] }))
  assert.equal(ws.draws.some((d) => d.listener_local_id === 'l1'), false) // A さんの 3 件は消えた
  const o = roll(ws, g, 'l2', { mode: 'count', count: 1 }, first)
  assert.equal(o.results[0]!.prize_local_id, 'pB')
})

test('引切で引いた景品が、記録が消えたことでまた引けることはない', () => {
  const g = reset('exhaustible_set')
  addDraw(line('l1', { paid: 1, prizes: ['pA'] }))
  const other = mkGacha('repeatable', 'g2') // 別のガチャの記録が 1000 件たまって、上の 1 件が消える
  ws.gachas.push(other)
  for (let i = 0; i < 1000; i++) addDraw(line('l2', { paid: 1, prizes: ['pB'] }, other.local_id))
  assert.equal(ws.draws.some((d) => d.gacha_local_id === g.local_id), false)
  assert.equal(exhaustibleLeft(ws, g, 'l2'), 2)
  assert.equal(roll(ws, g, 'l2', { mode: 'count', count: 1 }, first).results[0]!.prize_local_id, 'pB')
})

test('累計を持たない前の形の保存はそのまま読める（残っている記録からだけ数える）', () => {
  const g = reset()
  for (let i = 0; i < 1003; i++) addDraw(line('l1', { paid: 1, prizes: ['pA'] }))
  const saved = plain(ws)
  delete saved.tallies
  assert.equal(listenerState(saved, g.local_id, 'l1').rolls, 1000)
  const broken = plain(ws)
  broken.tallies = '壊れている' as unknown as Workspace['tallies']
  assert.equal(listenerState(broken, g.local_id, 'l1').rolls, 1000)
})

test('前の形のファイルを読み込んだら、前の中身の累計は残さない。ガチャを消したらその累計も消す', () => {
  const g = reset()
  for (let i = 0; i < 1003; i++) addDraw(line('l1', { paid: 1, prizes: ['pA'] }))
  assert.ok(Object.keys(ws.tallies ?? {}).length === 1)
  assert.equal(importJson(JSON.stringify({ format: 'gacha3-local', version: 1, exported_at: '', name: '', tags: [], gachas: [], listeners: [], draws: [] })), null)
  assert.equal(JSON.stringify(ws.tallies), '{}')
  removeGacha(g.local_id)
  assert.equal(JSON.stringify(ws.tallies), '{}')
})

test('配ポスの無料分は天井の累計に入れず、確定枠で置き換えた有料の行は入れる（#124）', () => {
  const g = reset()
  g.pt.haipos_free_rolls = 2
  g.pity_rules = [
    { type: 'per_draw', n: 3, quantity: 1, reward: { kind: 'prize', prize_local_id: 'pB' } },
    { type: 'total_count', n: 5, quantity: 1, reward: { kind: 'prize', prize_local_id: 'pB' } },
  ]
  const o = roll(ws, g, 'l1', { mode: 'count', count: 3, haipos: true }, first)
  assert.deepEqual(o.results.map((r) => r.pity_rule_index ?? null), [null, null, 0, null, null]) // 3 連目を置き換えた。配ポスの 2 連は後ろ
  addDraw(toDraw(o, g.local_id, 'l1', 'x1'))
  assert.equal(listenerState(ws, g.local_id, 'l1').paid, 3)
  assert.deepEqual(nextPities(ws, g, 'l1'), [{ label: '回数天井', left: 2, unit: '連' }])
  const next = roll(ws, g, 'l1', { mode: 'count', count: 2 }, first) // 有料で 5 連目に届く
  assert.deepEqual(next.results.filter((r) => r.is_pity).map((r) => r.pity_rule_index), [1])
})

test('記録が消えても有料の連数の累計は残り、配ポスの分は入らない', () => {
  const g = reset()
  g.pt.haipos_free_rolls = 1
  addDraw(line('l1', { haipos: 1, prizes: ['pA'] }))
  for (let i = 0; i < 1199; i++) addDraw(line('l1', { paid: 1, prizes: ['pB'] }))
  assert.equal(ws.tallies?.g1?.l1?.paid, 199) // 消えた 200 件のうち配ポスの 1 件を除く
  assert.equal(listenerState(ws, g.local_id, 'l1').paid, 1199)
  assert.equal(listenerState(plain(ws), g.local_id, 'l1').paid, 1199)
})

test('有料の連数を持たない保存の累計（#225 の形）は、連数をそのまま有料として数える', () => {
  const g = reset()
  ws.tallies = { g1: { l1: { rolls: 1000, pt: 0, haipos: 1, prizes: { pA: 1000 } } } }
  addDraw(line('l1', { paid: 2, prizes: ['pA', 'pA'] }))
  assert.equal(listenerState(ws, g.local_id, 'l1').paid, 1002)
})

test('#225 の形の累計に古い記録が足されても、有料の累計は戻らない', () => {
  const g = reset()
  ws.tallies = { g1: { l1: { rolls: 500, pt: 0, haipos: 0, prizes: {} } } }
  for (let i = 0; i < MAX_DRAWS; i++) addDraw(line('l1', { paid: 1, prizes: ['pA'] }))
  assert.equal(listenerState(ws, g.local_id, 'l1').paid, 1500)
  addDraw(line('l1', { paid: 1, prizes: ['pA'] })) // いちばん古い 1 件が累計へ移る
  assert.equal(listenerState(ws, g.local_id, 'l1').paid, 1501)
})
