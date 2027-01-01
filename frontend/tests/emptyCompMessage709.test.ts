// #709 渡す景品が無いコンプ（#612 で結果 0 個・pt 0・記録なし）で、回す画面が何も知らせず「0個 · 当たり 0 件」の空の結果と共有の操作を出していた。
// 結果が 0 個の時は、何も渡さず pt も使っていないことを 1 行で出し、受け取りリンク・X 用・画像の共有の操作は出さない。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { roll } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha } from '../src/domain/types.ts'

const NOTE = '渡せる景品がなかったため、何も渡していません。pt は使っていません。'

test('前提: 端末の引き切りで全部持っている人のコンプは、結果 0 個・pt 0 で通る', () => {
  const g = { local_id: 'g1', name: 'G', draw_mode: 'exhaustible_target', probability_mode: 'weight', pity_count: null, pity_rules: [],
    pt: { pt_per_roll: null, bundles: [], comp_pt: 5000, haipos_free_rolls: null },
    prizes: [{ local_id: 'A', name: 'A', tag_local_id: null, weight: 1, is_lose: false, lose_message: null, stock_quantity: null }] } as Gacha
  const ws = emptyWorkspace()
  ws.gachas.push(g); ws.listeners.push({ local_id: 'l1', name: 'A' })
  ws.draws.push({ local_id: 'd1', gacha_local_id: 'g1', listener_local_id: 'l1', kind: 'comp', pt_spent: 5000, paid_rolls: 0, haipos_rolls: 0, at: new Date().toISOString(), results: [{ prize_local_id: 'A', is_pity: false }] })
  const o = roll(ws, g, 'l1', { mode: 'comp' })
  assert.equal(o.results.length, 0)
  assert.equal(o.pt_spent, 0)
})

for (const [view, empty] of [['../src/views/GachaRun.vue', '<template v-if="!shown.outcome.results.length">'], ['../src/views/account/SetRun.vue', '<template v-if="!shown.res.items.length">']] as const) {
  test(`${view}: 結果が 0 個の時は説明の 1 行だけを出し、結果の一覧と共有の操作は出さない`, () => {
    const s = readFileSync(new URL(view, import.meta.url), 'utf8')
    const tpl = s.slice(s.indexOf('<template>'))
    const at = tpl.indexOf(empty)
    assert.ok(at >= 0, '結果が 0 個の時の分かれ目が無い')
    const body = tpl.slice(at)
    const note = body.indexOf(NOTE)
    const other = body.indexOf('<template v-else>')
    assert.ok(note > 0 && other > note, '結果が 0 個の分かれ目の中に説明の 1 行が無い')
    // 在庫切れの名前は今まで通り出す
    assert.ok(body.slice(0, other).includes('在庫切れ: '), '結果が 0 個の時に在庫切れの名前が出ない')
    // 一覧・「0個 · 当たり 0 件」・共有の操作は、結果がある時の分かれ目（v-else）の中だけ
    for (const x of ['run-list', '当たり {{ winNames.length }} 件', '受け取りリンクをコピー', 'X 用にコピー', '画像で共有']) {
      const i = body.indexOf(x)
      assert.ok(i > other, `「${x}」が結果 0 個の時にも出る`)
    }
  })
}
