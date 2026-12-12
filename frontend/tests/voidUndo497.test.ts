// 履歴の詳細: 取り消しの後の「戻す」は、取り消した回を戻す（その時に開いている別の回ではない, #497）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const src = readFileSync(new URL('../src/components/account/DrawSheet.vue', import.meta.url), 'utf8')
const run = src.slice(src.indexOf('async function run('), src.indexOf('function setCount('))

test('戻すは取り消した時の回を覚えて送る', () => {
  assert.match(run, /async function run\([^)]*at: string = ref_\.value\)/)
  assert.match(run, /api\.editDraw\(props\.pid, at, action, body\)/)
  assert.match(run, /run\('restore', undefined, '戻しました', at\)/)
  assert.doesNotMatch(run, /editDraw\(props\.pid, ref_\.value/)
})

test('別の回を開いている時に戻しても、開いている回の表示を上書きしない', () => {
  assert.match(run, /if \(ref_\.value === at \|\| ref_\.value === x\.ref\) set\(x\)/)
})
