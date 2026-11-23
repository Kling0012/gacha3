// 範囲の外: 読み込み以外の変更（ガチャ設定の編集など）は今まで通り 150 ミリ秒まとめて書く。
// すぐ保存にしてよいのは importJson（と既存の addDraw）だけ。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { addGacha, initWorkspace } from '../../../frontend/src/store/workspace.ts'
import { KEY, installStorage, tick } from './storage.ts'

test('読み込み以外の変更は、150 ミリ秒たつまで保存しない', async () => {
  const s = installStorage()
  await initWorkspace()

  addGacha('blank')
  await tick()
  assert.equal(s.map.has(KEY), false, '読み込み以外の変更まで待たずに保存している')

  await tick(200)
  assert.equal(s.map.has(KEY), true, '150 ミリ秒たっても保存されない')
})
