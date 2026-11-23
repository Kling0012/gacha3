// してはいけないこと: ガチャボックスの書き出しでない JSON を読み込んでも、保存の中身を置き換えない。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { addGacha, flush, importJson, initWorkspace } from '../../../frontend/src/store/workspace.ts'
import { KEY, installStorage, tick } from './storage.ts'

test('書き出しファイルでない JSON は保存に反映しない', async () => {
  const s = installStorage()
  await initWorkspace()
  addGacha('blank')
  await flush()
  const before = s.map.get(KEY)
  assert.ok(before)

  const foreign = { format: 'other-app', version: 1, tags: [], gachas: [{ local_id: 'g-other' }], draws: [] }
  assert.notEqual(importJson(JSON.stringify(foreign)), null)

  await tick(20)
  assert.equal(s.map.get(KEY), before)
})
