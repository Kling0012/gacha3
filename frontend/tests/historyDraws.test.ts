// #274: 履歴は既定で 1 回の引き 1 行。開くと景品ごとの個数、1 連ずつは開いた中で。選んだ見せ方は覚える
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { groupDraws, loadView, rollsText, saveView } from '../src/domain/historyDraws.ts'
import type { HistoryItem } from '../src/api/types.ts'

function mem() { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) } }

test('見せ方の既定は「引いた回」、選んだ物を覚える', () => {
  const s = mem()
  assert.equal(loadView(s), 'draws')
  saveView(s, 'list'); assert.equal(loadView(s), 'list')
  saveView(s, 'sum'); assert.equal(loadView(s), 'sum')
  s.setItem('gacha3-history-view', 'xxx'); assert.equal(loadView(s), 'draws')
})

test('連数の表示: 絞り込みで一部だけの時は「個数/連数」', () => {
  assert.equal(rollsText({ rolls: 20, draw_rolls: 20 }), '20連')
  assert.equal(rollsText({ rolls: 10000, draw_rolls: null }), '10,000連')
  assert.equal(rollsText({ rolls: 3, draw_rolls: 20 }), '3/20連')
})

const row = (o: Partial<HistoryItem>): HistoryItem => ({ id: 1, target_id: 1, target_name: 'a', gacha_set_id: 1, gacha_set_name: 'g', prize_id: 1, prize_name: 'p', is_lose: false, is_pity: false, file_id: null, roll_number: 1, rolled_at: '2026-11-25T00:00:00Z', ...o })
test('1 連 1 行を 1 回の引きにまとめる（デモ用）: 合計が連数と一致', () => {
  const rows = [row({ id: 'd5-0', draw_id: 5, prize_id: 1 }), row({ id: 'd5-1', draw_id: 5, prize_id: 2 }), row({ id: 'd5-2', draw_id: 5, prize_id: 1, is_pity: true }),
    row({ id: 7, prize_id: 3, rolled_at: '2026-11-24T00:00:00Z' }), row({ id: 8, prize_id: 3, rolled_at: '2026-11-24T00:00:00Z' })]
  const g = groupDraws(rows)
  assert.deepEqual(g.map((x) => [x.key, x.rolls]), [['d5', 3], ['r7', 2]])
  assert.deepEqual(g[0].items.map((i) => [i.prize_id, i.count, i.pity_count]), [[1, 2, 1], [2, 1, 0]])
  assert.equal(g[1].draw_ref, null)
})

test('履歴の画面: 引いた回・1 連ずつ・集計の 3 つ、開いた中に「1 連ずつ見る」', () => {
  const t = readFileSync(new URL('../src/components/account/DrawLog.vue', import.meta.url), 'utf8')
  for (const w of ["['draws', '抽選単位'", "['list', '景品単位'", "['sum', '集計'", 'api.historyDraws(']) assert.ok(t.includes(w), w)
  const o = readFileSync(new URL('../src/components/account/DrawOpen.vue', import.meta.url), 'utf8')
  assert.ok(o.includes('1 連ずつ見る') && o.includes('draw_key'))
})
