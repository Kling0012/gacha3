import { test } from 'node:test'
import assert from 'node:assert/strict'
import { roll, toDraw, shareText, RollError } from '../src/domain/draw.ts'
import { emptyWorkspace, fromTemplate } from '../src/domain/templates.ts'
import type { Gacha, Workspace } from '../src/domain/types.ts'

function seeded(seed: number) {
  return () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296 }
}
function setup(g: Gacha): Workspace {
  const ws = emptyWorkspace()
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'A' })
  return ws
}

test('pt 指定は換算した連数を引く', () => {
  const g = fromTemplate('digital')
  g.pt.bundles = [{ pt: 3000, rolls: 11 }] // 新しいガチャのまとめ買いは空（配信者が足す）
  const ws = setup(g)
  const o = roll(ws, g, 'l1', { mode: 'pt', pt: 3300 }, seeded(1))
  assert.equal(o.paid_rolls, 12)
  assert.equal(o.pt_spent, 3300)
  assert.equal(o.pt_leftover, 0)
  assert.equal(o.results.length, 12)
})

test('確定枠: 11 連以上なら SR 以上が 1 個以上', () => {
  const g = fromTemplate('digital')
  const ws = setup(g)
  for (let s = 1; s < 50; s++) {
    const o = roll(ws, g, 'l1', { mode: 'count', count: 11 }, seeded(s))
    const sr = o.results.filter((r) => ['t-ssr', 't-sr'].includes(g.prizes.find((p) => p.local_id === r.prize_local_id)!.tag_local_id!))
    assert.ok(sr.length >= 1)
    assert.equal(o.results.length, 11)
  }
})

test('配ポス特典は 1 人 1 ガチャ 1 回', () => {
  const g = fromTemplate('digital')
  const ws = setup(g)
  const o = roll(ws, g, 'l1', { mode: 'pt', pt: 300, haipos: true }, seeded(2))
  assert.equal(o.haipos_rolls, 1)
  assert.equal(o.results.length, 2)
  ws.draws.push(toDraw(o, g.local_id, 'l1', 'd1'))
  assert.throws(() => roll(ws, g, 'l1', { mode: 'haipos' }), (e: unknown) => e instanceof RollError && /使用済み/.test(e.message))
})

test('コンプは当たりを 1 個ずつ、天井に数えない', () => {
  const g = fromTemplate('digital')
  g.pity_rules = [{ type: 'total_count', n: 5, quantity: 1, reward: { kind: 'tag_at_least', tag_local_id: 't-ssr' } }]
  const ws = setup(g)
  const c = roll(ws, g, 'l1', { mode: 'comp' })
  assert.equal(c.results.length, g.prizes.length)
  assert.equal(c.pt_spent, 30000)
  ws.draws.push(toDraw(c, g.local_id, 'l1', 'd1'))
  const o = roll(ws, g, 'l1', { mode: 'count', count: 4 }, seeded(3))
  assert.equal(o.results.filter((r) => r.is_pity).length, 0)
  ws.draws.push(toDraw(o, g.local_id, 'l1', 'd2'))
  const o2 = roll(ws, g, 'l1', { mode: 'count', count: 1 }, seeded(4))
  assert.equal(o2.results.filter((r) => r.is_pity).length, 1)
})

test('n 連ごと: 累計が n の倍数を越えるたびに足す', () => {
  const g = fromTemplate('yami')
  g.pity_rules = [{ type: 'every_n', n: 10, quantity: 1, reward: { kind: 'tag_at_least', tag_local_id: 't-ssr' } }]
  const ws = setup(g)
  const o = roll(ws, g, 'l1', { mode: 'count', count: 25 }, seeded(5))
  assert.equal(o.results.filter((r) => r.is_pity).length, 2)
  assert.equal(o.results.length, 27)
})

test('pt 天井と交換は持ち越し（prize なし）', () => {
  const g = fromTemplate('digital')
  g.pity_rules = [{ type: 'total_pt', n: 3000, quantity: 1, reward: { kind: 'choice' } }]
  const ws = setup(g)
  const o = roll(ws, g, 'l1', { mode: 'pt', pt: 3000 }, seeded(6))
  const p = o.results.filter((r) => r.is_pity)
  assert.equal(p.length, 1)
  assert.equal(p[0].prize_local_id, null)
})

test('在庫切れの景品は出ない', () => {
  const g = fromTemplate('real')
  const ws = setup(g)
  const o = roll(ws, g, 'l1', { mode: 'count', count: 200 }, seeded(7))
  const acsta = g.prizes[0].local_id
  assert.ok(o.results.filter((r) => r.prize_local_id === acsta).length <= 3)
})

test('X 用の文は 140 字に収める', () => {
  const names = Array.from({ length: 40 }, (_, i) => `とても長い景品の名前その${i}`)
  const t = shareText('リスナーA', 'デジタルガチャ', 40, names, 'https://example.test/dl/abc')
  assert.ok([...t].length <= 140, t)
  assert.match(t, /ほか \d+ 件/)
  assert.equal(shareText('A', 'G', 2, ['x', 'x'], null), 'Aさん G 2連 の結果: x×2')
})

test('連数で引くと pt は一番安い組み合わせで記録（値段が無ければ 0）', () => {
  const g = fromTemplate('digital')
  g.pt.bundles = [{ pt: 3000, rolls: 11 }]
  const ws = setup(g)
  assert.equal(roll(ws, g, 'l1', { mode: 'count', count: 12 }, seeded(3)).pt_spent, 3300)
  assert.equal(roll(ws, g, 'l1', { mode: 'count', count: 10 }, seeded(3)).pt_spent, 3000)
  g.pt.pt_per_roll = null
  assert.equal(roll(ws, g, 'l1', { mode: 'count', count: 12 }, seeded(3)).pt_spent, 0)
})

test('確定枠: 配ポスの無料分は既定では連数に入れない、ルールで入れられる', () => {
  const g = fromTemplate('digital')
  g.pt.haipos_free_rolls = 1
  // SSR はふだん出ない（重み 0）。出たら確定枠のおかげ
  for (const p of g.prizes) if (p.tag_local_id === 't-ssr') p.weight = 0
  g.pity_rules = [{ type: 'per_draw', n: 3, quantity: 1, reward: { kind: 'tag_at_least', tag_local_id: 't-ssr' } }]
  const ssr = (o: ReturnType<typeof roll>) => o.results.filter((r) => g.prizes.find((p) => p.local_id === r.prize_local_id)?.tag_local_id === 't-ssr').length
  assert.equal(ssr(roll(setup(g), g, 'l1', { mode: 'count', count: 2, haipos: true }, seeded(4))), 0)
  g.pity_rules[0].include_haipos = true
  assert.equal(ssr(roll(setup(g), g, 'l1', { mode: 'count', count: 2, haipos: true }, seeded(4))), 1)
})
