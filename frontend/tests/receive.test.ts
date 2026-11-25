import { test } from 'node:test'
import assert from 'node:assert/strict'
import { groupItems } from '../src/domain/receive.ts'
import { adsEnabled, errorAdOff, waitAdOff } from '../src/domain/ads.ts'
import type { DLFile, DLPage } from '../src/api/types.ts'

const f = (id: number, set: number | null, at: string | null): DLFile => ({ id, original_name: `f${id}`, file_size: 1, mime_type: null, won_at: at, gacha_set_name: set ? `S${set}` : null, gacha_set_id: set, tag_id: null, tag_name: null, is_common: set == null, added_at: null })
const page = (files: DLFile[], common: DLFile[] = []): DLPage => ({ target_name: 'A', is_archived: false, files, text_entries: [], common_files: common, common_text_entries: [], total_files: files.length, total_size: 0 })

test('組: 個別が先頭、ガチャは最後に当てた日が新しい順', () => {
  const g = groupItems(page([f(1, 1, '2026-11-01'), f(2, 2, '2026-11-05'), f(3, 1, '2026-11-03')], [f(9, null, null)]))
  assert.deepEqual(g.map((x) => [x.name, x.rows.length]), [['個別にもらった物', 1], ['S2', 1], ['S1', 2]])
})

test('広告: 配信コードが無い間は本番で枠を出さない（デモは出す）', () => {
  assert.equal(adsEnabled({}), false)
  assert.equal(adsEnabled({ VITE_AD_CLIENT: '  ' }), false)
  assert.equal(adsEnabled({ VITE_AD_CLIENT: 'ca-pub-1' }), true)
  assert.equal(adsEnabled({ VITE_API: 'mock' }), true)
})

test('広告: 読み込み中の枠はプランが分かるまで・広告を出さないページでは出さない（#309）', () => {
  assert.equal(waitAdOff(null), true)
  assert.equal(waitAdOff(undefined), true)
  assert.equal(waitAdOff({ ads: false }), true)
  assert.equal(waitAdOff({ ads: true }), false)
  assert.equal(waitAdOff({}), false)
})

test('広告: 止まった画面の枠はプランに従い、分からない時は無効なリンクだけ出す（#309）', () => {
  assert.equal(errorAdOff({ ads: true }, null), false)
  assert.equal(errorAdOff({ ads: false }, null), true)
  assert.equal(errorAdOff(null, 404), false)
  assert.equal(errorAdOff(null, 429), true)
  assert.equal(errorAdOff(null, 503), true)
  assert.equal(errorAdOff(null, null), true)
})

test('仮置き: ファイル未設定の景品は、同じガチャの組に「準備中」の行として入る（保存の対象にしない）', () => {
  const p = { ...page([f(1, 1, '2026-11-01')]), pending_entries: [{ id: -7, original_name: 'サイン色紙', won_at: '2026-11-02', gacha_set_name: 'S1', gacha_set_id: 1, tag_id: null, tag_name: 'SSR' }] }
  const g = groupItems(p)
  assert.equal(g.length, 1)
  const row = g[0].rows.find((r) => r.name === 'サイン色紙')!
  assert.equal(row.pending, true)
  assert.equal(row.text, null)
  assert.equal(row.tag, 'SSR')
  assert.equal(g[0].at, '2026-11-02')
  assert.equal(g[0].rows.filter((r) => !r.pending).length, 1)
})

test('仮置き: 古い応答（pending_entries が無い）でも今まで通り', () => {
  assert.deepEqual(groupItems(page([f(1, 1, '2026-11-01')])).map((x) => x.rows.length), [1])
})
