import { test } from 'node:test'
import assert from 'node:assert/strict'
import { groupItems } from '../src/domain/receive.ts'
import { adsEnabled } from '../src/domain/ads.ts'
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
