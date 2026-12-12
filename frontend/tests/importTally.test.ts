// 端末からの取り込みで、記録から消えた分の累計も渡す（#228）。
// 対応表 tests/fixtures/import-tally.json はサーバーの試験と共有する。ここでは body が本物の送り口と同じこと、
// expect が同じ ws の端末の数えと同じことを確かめる（サーバーは body を取り込んだ後の数えが expect と同じことを確かめる）。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { localImportBody } from '../src/api/http.ts'
import { exhaustibleLeft, listenerState, roll } from '../src/domain/draw.ts'
import { countOf, tallyOf } from '../src/domain/tally.ts'
import type { Workspace } from '../src/domain/types.ts'

type Row = { paid: number; pt: number; pt_server: number; haipos_used: boolean; owned: string[]; exhaustible_left: number | null }
interface Fixture {
  ws: Workspace
  body: Record<string, unknown> & { draws: Record<string, unknown>[] }
  body_old: Record<string, unknown>
  expect: { stock_left: Record<string, number>; next: { gacha: string; listener: string; count: number; fired: number[] } } & Record<string, Record<string, Row>>
}
const fx = JSON.parse(readFileSync(new URL('./fixtures/import-tally.json', import.meta.url), 'utf8')) as Fixture
const gacha = (id: string) => fx.ws.gachas.find((g) => g.local_id === id)!

test('送る本文は対応表の body と同じ（累計と、記録ごとの有料・配ポスの連数を含む）', () => {
  assert.deepEqual(localImportBody(fx.ws), fx.body)
})

test('累計のコンプの pt は本文の tallies に入り、サーバーの pt（pt_server）に足される', () => {
  const sent = fx.body.tallies as Record<string, Record<string, { comp_pt?: number }>>
  const withComp = Object.entries(sent).flatMap(([gid, by]) => Object.entries(by).filter(([, t]) => (t.comp_pt ?? 0) > 0).map(([lid, t]) => [gid, lid, t.comp_pt!] as const))
  assert.ok(withComp.length > 0)
  for (const [gid, lid, n] of withComp) assert.ok(fx.expect[gid][lid].pt_server >= fx.expect[gid][lid].pt + n)
})

test('前の形の本文は、body から累計と記録ごとの連数を除いた物', () => {
  const { tallies, draws, ...rest } = fx.body
  assert.ok(tallies)
  assert.deepEqual({ ...rest, draws: draws.map(({ paid_rolls: _p, haipos_rolls: _h, ...d }) => d) }, fx.body_old)
})

test('累計が無い・空・消したガチャの分だけのときは tallies の欄を送らない', () => {
  for (const tallies of [undefined, {}, { gX: { l1: { rolls: 3, paid: 3, pt: 0, haipos: 0, prizes: {} } } }]) {
    assert.equal('tallies' in localImportBody({ ...fx.ws, tallies }), false)
  }
})

test('expect は同じ ws の端末の数えと同じ', () => {
  const { stock_left: _s, next: _n, ...per } = fx.expect
  for (const [gid, byListener] of Object.entries(per)) {
    for (const [lid, want] of Object.entries(byListener as Record<string, Row>)) {
      const st = listenerState(fx.ws, gid, lid)
      // サーバーの pt はコンプの pt を含む（comp_pt は残っている記録のコンプ＋累計の comp_pt）
      const got: Row = { paid: st.paid, pt: st.pt, pt_server: st.pt + tallyOf(fx.ws, gid, lid).comp_pt, haipos_used: st.haiposUsed, owned: [...st.owned].sort(), exhaustible_left: exhaustibleLeft(fx.ws, gacha(gid), lid) }
      assert.deepEqual(got, want, `${gid} ${lid}`)
    }
  }
})

test('在庫の残りは全員の出た数（累計を含む）から', () => {
  const left: Record<string, number> = {}
  for (const g of fx.ws.gachas) {
    const all = tallyOf(fx.ws, g.local_id, null).prizes
    for (const p of g.prizes) if (p.stock_quantity != null) left[p.local_id] = p.stock_quantity - countOf(all, p.local_id)
  }
  assert.deepEqual(left, fx.expect.stock_left)
})

test('次に引くと、累計（取り込んだ開始値を含む）で天井が出る', () => {
  const { gacha: gid, listener, count, fired } = fx.expect.next
  const o = roll(fx.ws, gacha(gid), listener, { mode: 'count', count }, () => 0)
  assert.deepEqual(o.results.filter((r) => r.is_pity && (r.pity_rule_index ?? -1) >= 0).map((r) => r.pity_rule_index).sort(), fired)
})

test('端末で消した景品の累計は送らない（サーバーに行き先が無く、取り込み全体が断られる）', () => {
  const ws = structuredClone(fx.ws)
  ws.gachas[0]!.prizes = ws.gachas[0]!.prizes.filter((p) => p.local_id !== 'p2')
  const sent = localImportBody(ws).tallies!
  assert.deepEqual(Object.keys(sent.g1!.l1!.prizes), ['p1'])
  assert.equal(sent.g1!.l1!.paid, 31) // 引いた数は残る（記録から消えた 30 ＋ 記録で消した景品が出た有料の 1 連は累計へ移す、#541）
})
