// してはいけないこと: 読めないファイルを読み込んでも、保存してある中身を消さない。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { addGacha, flush, importJson, initWorkspace } from '../../../frontend/src/store/workspace.ts'
import { KEY, installStorage, tick } from './storage.ts'

test('読めないファイルを読み込んでも、保存の中身は変わらない', async () => {
  const s = installStorage()
  await initWorkspace()
  addGacha('blank')
  await flush()
  const before = s.map.get(KEY)
  assert.ok(before)

  assert.notEqual(importJson('{ 壊れた'), null)

  await tick(20)
  assert.equal(s.map.get(KEY), before)
})
