// 引けなかった分があるときの 1 行（#124-3）。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { roll, shortLine, type RollOutcome } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha } from '../src/domain/types.ts'

function mk(haipos: number | null = null): Gacha {
  const p = (local_id: string, is_lose = false) => ({ local_id, name: local_id, tag_local_id: null, weight: 1, is_lose, lose_message: null, stock_quantity: null })
  return {
    local_id: 'g1', name: '試す', draw_mode: 'exhaustible_target', probability_mode: 'weight', pity_count: null, pity_rules: [],
    pt: { pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: haipos },
    prizes: [p('pA'), p('pB'), p('pL', true)],
  }
}
const ws = () => {
  const w = emptyWorkspace()
  w.gachas.push(mk())
  return w
}

test('引けなかった連数を 1 行で知らせる。不足が無ければ出さない', () => {
  const g = ws().gachas[0]!
  const full: RollOutcome = roll(ws(), g, 'l1', { mode: 'count', count: 2 }, () => 0)
  assert.equal(shortLine(full), '')
  const short: RollOutcome = roll(ws(), g, 'l1', { mode: 'count', count: 10 }, () => 0)
  assert.equal(shortLine(short), '残りが 3 回までのため、3 連だけ引きました')
})

test('配ポスが残ったときは同じ行で知らせる', () => {
  const h = mk(1)
  const w = emptyWorkspace()
  w.gachas.push(h)
  const o: RollOutcome = roll(w, h, 'l1', { mode: 'count', count: 3, haipos: true }, () => 0)
  assert.equal(shortLine(o), '残りが 3 回までのため、3 連だけ引きました。配ポス特典は使っていません')
  const five = roll(w, mk(5), 'l1', { mode: 'haipos' }, () => 0)
  assert.equal(shortLine(five), '残りが 3 回までのため、3 連だけ引きました。配ポス特典は 2 回残しました')
})
