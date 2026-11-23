// #229: 読み込みの直後（150 ミリ秒以内）にページを移ると、読み込んだ中身が保存されない。
// importJson は addDraw と同じように待たずに保存する。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { importJson, initWorkspace } from '../../../frontend/src/store/workspace.ts'
import { KEY, importedWorkspace, installStorage, tick } from './storage.ts'

test('読み込みの直後に、読み込んだガチャと記録が保存される（150 ミリ秒を待たない）', async () => {
  const s = installStorage()
  await initWorkspace()

  assert.equal(importJson(JSON.stringify(importedWorkspace())), null)

  // まとめ書き（150 ミリ秒）はまだ来ていない時点で見る
  await tick()

  const raw = s.map.get(KEY)
  assert.ok(raw, '読み込みの直後に保存されていない')
  const saved = JSON.parse(raw) as { gachas: { local_id: string }[]; draws: { local_id: string }[] }
  assert.deepEqual(saved.gachas.map((g) => g.local_id), ['g-imported'])
  assert.deepEqual(saved.draws.map((d) => d.local_id), ['d-imported'])
})
