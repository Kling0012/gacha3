import { test } from 'node:test'
import assert from 'node:assert/strict'
import { groupItems, layout, type RecvGroup } from '../src/domain/receive.ts'
import type { DLFile, DLPage } from '../src/api/types.ts'

const f = (id: number, set: number | null, at: string | null): DLFile => ({ id, original_name: `f${id}`, file_size: 1, mime_type: null, won_at: at, gacha_set_name: set ? `S${set}` : null, gacha_set_id: set, tag_id: null, tag_name: null, is_common: set == null, added_at: null })
const page = (files: DLFile[], common: DLFile[] = []): DLPage => ({ target_name: 'A', is_archived: false, files, text_entries: [], common_files: common, common_text_entries: [], total_files: files.length, total_size: 0 })
const groups = (...ns: number[]): RecvGroup[] => ns.map((n, g) => ({ key: `g${g}`, set_id: g, name: '', at: null, rows: Array.from({ length: n }, (_, i) => ({ key: `${g}:${i}`, id: i, name: '', tag: null, size: 0, mime: null, text: null })) }))
const ads = (b: ReturnType<typeof layout>) => b.flat().filter((x) => x.ad).map((x) => [x.rows.length, x.ad])

test('組: 個別が先頭、ガチャは最後に当てた日が新しい順', () => {
  const g = groupItems(page([f(1, 1, '2026-11-01'), f(2, 2, '2026-11-05'), f(3, 1, '2026-11-03')], [f(9, null, null)]))
  assert.deepEqual(g.map((x) => [x.name, x.rows.length]), [['個別にもらった物', 1], ['S2', 1], ['S1', 2]])
})

test('広告: 組をまたいで 12 行ごと、末尾の短い残りの後ろには出さない', () => {
  assert.deepEqual(ads(layout(groups(5))), [[5, 1]])
  const b = layout(groups(10, 15))
  assert.deepEqual(b.map((g) => g.map((x) => x.rows.length)), [[10], [2, 12, 1]])
  assert.deepEqual(ads(b), [[2, 1], [12, 2]])
  assert.deepEqual(b[1].map((x) => x.spaced), [false, true, false])
  assert.deepEqual(ads(layout(groups(12, 12))), [[12, 1], [12, 2]])
  assert.deepEqual(layout(groups(0)), [[]])
})
