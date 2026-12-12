// #541: 端末のガチャで引いた後に景品を消すと、取り込みが「引いた記録に存在しない景品参照があります」で全部断られる
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { localImportBody } from '../src/api/http.ts'
import { roll, toDraw } from '../src/domain/draw.ts'
import { tallyOf } from '../src/domain/tally.ts'
import { emptyWorkspace, fromTemplate } from '../src/domain/templates.ts'
import type { Draw, Gacha, Workspace } from '../src/domain/types.ts'

// サーバー（services/project.py import_local_project）と同じ確かめ: 記録・累計の景品はそのガチャの景品
function serverRefuses(body: ReturnType<typeof localImportBody>): string | null {
  const ids = new Map(body.gachas.map((g) => [g.local_id, new Set(g.prizes.map((p) => p.local_id))]))
  for (const d of body.draws) for (const r of d.results) if (r.prize_local_id != null && !ids.get(d.gacha_local_id)!.has(r.prize_local_id)) return '引いた記録に存在しない景品参照があります'
  for (const [gid, by] of Object.entries(body.tallies ?? {})) for (const t of Object.values(by)) if (Object.keys(t.prizes).some((p) => !ids.get(gid)!.has(p))) return '累計に存在しない景品参照があります'
  return null
}

// GachaEdit.vue の removePrize と同じ消し方
function removePrize(g: Gacha, id: string) {
  g.prizes = g.prizes.filter((p) => p.local_id !== id)
  g.pity_rules = g.pity_rules.filter((r) => !(r.reward.kind === 'prize' && r.reward.prize_local_id === id))
}

// サーバーの数え（count_paid）: 記録の有料の位置の数 ＋ 開始値の paid。pt は記録の pt ＋ 開始値の pt
function serverCounts(body: ReturnType<typeof localImportBody>, gid: string, lid: string) {
  let paid = 0, pt = 0, haipos = false
  for (const d of body.draws) {
    if (d.gacha_local_id !== gid || d.listener_local_id !== lid) continue
    paid += d.results.filter((r, i) => r.prize_local_id != null && i < d.paid_rolls).length
    if (d.results.some((r) => r.prize_local_id != null)) pt += d.pt_spent
    if (d.haipos_rolls > 0) haipos = true
  }
  const t = body.tallies?.[gid]?.[lid]
  if (t) { paid += t.paid; pt += t.pt + (t.comp_pt ?? 0); haipos ||= t.haipos > 0 }
  return { paid, pt, haipos }
}

test('引いた後に端末で出た景品を消しても、取り込みの本文はサーバーに断られない', () => {
  const ws = emptyWorkspace()
  const g = fromTemplate('yami')
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'あお' })
  const o = roll(ws, g, 'l1', { mode: 'count', count: 30 })
  ws.draws.unshift(toDraw(o, g.local_id, 'l1', 'd1'))
  const before = tallyOf(ws, g.local_id, 'l1')
  removePrize(g, ws.draws[0].results[0].prize_local_id!)
  const body = localImportBody(ws)
  assert.equal(serverRefuses(body), null)
  // 有料・配ポスの連数が送る results の数を越えない
  for (const d of body.draws) assert.ok(d.paid_rolls + d.haipos_rolls <= d.results.length)
  // 天井の累計（有料の連数）と pt は消す前と同じ
  const after = serverCounts(body, g.local_id, 'l1')
  assert.equal(after.paid, before.paid)
  assert.equal(after.pt, before.pt)
})

test('消した景品の結果は記録から外し、有料・配ポスの連数と pt は累計へ移す', () => {
  const ws = emptyWorkspace()
  const g = fromTemplate('yami')
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'あお' })
  const [a, b] = g.prizes.map((p) => p.local_id)
  const at = '2026-12-01T00:00:00.000Z'
  const d1: Draw = { local_id: 'd1', gacha_local_id: g.local_id, listener_local_id: 'l1', kind: 'count', pt_spent: 20, paid_rolls: 2, haipos_rolls: 1, at,
    results: [{ prize_local_id: a, is_pity: false }, { prize_local_id: b, is_pity: false }, { prize_local_id: b, is_pity: false }, { prize_local_id: b, is_pity: true }, { prize_local_id: null, is_pity: true }] }
  const d2: Draw = { local_id: 'd2', gacha_local_id: g.local_id, listener_local_id: 'l1', kind: 'count', pt_spent: 10, paid_rolls: 1, haipos_rolls: 0, at, results: [{ prize_local_id: b, is_pity: false }] }
  ws.draws.push(d1, d2)
  removePrize(g, b)
  const body = localImportBody(ws)
  assert.equal(serverRefuses(body), null)
  // 中身が無くなった記録は送らない。残る記録は消した景品の結果だけを外す（好きな物と交換の権利は残す）
  assert.deepEqual(body.draws.map((d) => d.local_id), ['d1'])
  assert.deepEqual(body.draws[0].results, [{ prize_local_id: a, is_pity: false }, { prize_local_id: null, is_pity: true }])
  assert.equal(body.draws[0].paid_rolls, 1)
  assert.equal(body.draws[0].haipos_rolls, 0)
  assert.equal(body.draws[0].pt_spent, 20)
  // 外した有料 2 連（d1 の 1・d2 の 1）、配ポスを使った 1 回、d2 の pt は累計（開始値）へ。消した景品の個数は送らない
  assert.deepEqual(body.tallies, { [g.local_id]: { l1: { paid: 2, pt: 10, haipos: 1, prizes: {} } } })
  // 元の記録（端末の保存）は変えない
  assert.equal(ws.draws[0].results.length, 5)
  assert.equal(ws.draws[0].paid_rolls, 2)
})

test('消した景品が無ければ、本文は今まで通り（累計の欄も足さない）', () => {
  const ws = emptyWorkspace()
  const g = fromTemplate('yami')
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'あお' })
  ws.draws.unshift(toDraw(roll(ws, g, 'l1', { mode: 'count', count: 5 }), g.local_id, 'l1', 'd1'))
  const body = localImportBody(ws)
  assert.equal('tallies' in body, false)
  assert.deepEqual(body.draws[0].results, ws.draws[0].results.map((r) => ({ prize_local_id: r.prize_local_id, is_pity: r.is_pity })))
})

test('コンプの記録の景品を全部消したら、コンプの pt を累計へ移す', () => {
  const ws = emptyWorkspace()
  const g = fromTemplate('yami')
  ws.gachas.push(g)
  ws.listeners.push({ local_id: 'l1', name: 'あお' })
  const [a] = g.prizes.map((p) => p.local_id)
  ws.draws.push({ local_id: 'd1', gacha_local_id: g.local_id, listener_local_id: 'l1', kind: 'comp', pt_spent: 500, paid_rolls: 0, haipos_rolls: 0, at: '2026-12-01T00:00:00.000Z', results: [{ prize_local_id: a, is_pity: false }] })
  removePrize(g, a)
  const body = localImportBody(ws)
  assert.deepEqual(body.draws, [])
  assert.deepEqual(body.tallies, { [g.local_id]: { l1: { paid: 0, pt: 0, haipos: 0, comp_pt: 500, prizes: {} } } })
})
