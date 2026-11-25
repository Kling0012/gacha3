// #273: 回した直後の結果から おまけ・変換・取り消し。直した後の中身（DrawDetail）で結果の表示を作り直す
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { itemsFromDetail, resultRows } from '../src/domain/rollItems.ts'
import type { DrawDetail, RollItem } from '../src/api/types.ts'

const tagA = { id: 7, name: 'SSR', color: '#f00' }
const prev: RollItem[] = [
  { prize_id: 1, prize_name: '限定ボイス', is_lose: false, file_id: 11, lose_message: null, tag: tagA, count: 1, pity_count: 1 },
  { prize_id: 3, prize_name: 'ハズレ', is_lose: true, file_id: null, lose_message: 'また来てね', tag: null, count: 9, pity_count: 0 },
  { prize_id: null, prize_name: '好きな物と交換', is_lose: false, file_id: null, lose_message: null, tag: null, count: 1, pity_count: 1 },
]
const detail = (items: DrawDetail['items']): DrawDetail => ({ ref: 'd5', gacha_set_id: 1, gacha_set_name: 'g', draw_mode: 'repeatable', target_id: 2, target_name: 'みかん', at: null, kind: null, voided: false, rolls: 0, pt_spent: 0, items, prizes: [], logs: [], can_resend: false })
const prizes = [{ id: 1, tag_id: 7, file_id: 11, lose_message: null }, { id: 2, tag_id: 8, file_id: 12, lose_message: null }, { id: 3, tag_id: null, file_id: null, lose_message: 'また来てね' }]
const tags = [tagA, { id: 8, name: 'R', color: null }]

test('おまけ・変換の後の中身で結果を作り直す（タグ・ファイル・ハズレの文は景品から）', () => {
  const d = detail([
    { prize_id: 1, prize_name: '限定ボイス', is_lose: false, tag: { name: 'SSR', color: '#f00', sort_order: 5 }, count: 1, pity_count: 1 },
    { prize_id: 3, prize_name: 'ハズレ', is_lose: true, tag: null, count: 8, pity_count: 0 },
    { prize_id: 2, prize_name: '壁紙', is_lose: false, tag: { name: 'R', color: null, sort_order: 1 }, count: 2, pity_count: 0 },
  ])
  const out = itemsFromDetail(d, prev, prizes, tags)
  assert.deepEqual(out.map((x) => [x.prize_id, x.count]), [[1, 1], [3, 8], [2, 2], [null, 1]])
  assert.deepEqual(out[2].tag, { id: 8, name: 'R', color: null })
  assert.equal(out[2].file_id, 12)
  assert.equal(out[1].lose_message, 'また来てね')
  // 「好きな物と交換」（まだ景品が決まらない天井）は残す
  assert.equal(out[3].prize_name, '好きな物と交換')
  const rows = resultRows(out, new Set(), new Map([[7, 5], [8, 1]]))
  assert.equal(rows.reduce((a, r) => a + r.n, 0), 12)
})

test('取り消した回は中身を出さない', () => {
  const d = { ...detail([{ prize_id: 1, prize_name: '限定ボイス', is_lose: false, tag: null, count: 1, pity_count: 0 }]), voided: true }
  assert.deepEqual(itemsFromDetail(d, prev, prizes, tags), [])
})

test('アカウントの回す画面に おまけ・変換・取り消し、端末の回す画面には出さない', () => {
  const src = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8')
  const run = src('views/account/SetRun.vue')
  assert.match(run, /<ResultFix\b/)
  const fix = src('components/account/ResultFix.vue')
  for (const w of ['おまけ', '変換', '取り消し']) assert.ok(fix.includes(`>${w}<`) || fix.includes(`${w}</button>`), w)
  // 取り消しだけ確認を出す
  assert.equal((fix.match(/confirm\(/g) ?? []).length, 1)
  assert.doesNotMatch(src('views/GachaRun.vue'), /ResultFix/)
})
