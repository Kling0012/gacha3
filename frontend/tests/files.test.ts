import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { allFiles, SHARE_LINK_NOTE } from '../src/domain/files.ts'
import type { FileItem, FileQuery } from '../src/api/types.ts'

test('allFiles: 201 件目以降も読む（#132）', async () => {
  const all = Array.from({ length: 306 }, (_, i) => ({ id: i + 1, original_name: `f${i + 1}` }) as FileItem)
  const calls: FileQuery[] = []
  const got = await allFiles(async (q) => {
    calls.push(q)
    const size = Math.min(q.page_size ?? 50, 200), page = q.page ?? 1
    return { items: all.slice((page - 1) * size, page * size), total: all.length, page, page_size: size, pages: Math.ceil(all.length / size), summary: {} as never }
  }, { search: 'x' })
  assert.equal(got.length, 306)
  assert.equal(got[200].id, 201)
  assert.deepEqual(calls.map((c) => c.page), [1, 2])
  assert.equal(calls[0].search, 'x')
})

test('景品ファイルの追加ボタンの下に共有リンクの案内を出す', () => {
  const tpl = readFileSync(new URL('../src/components/account/FilesTab.vue', import.meta.url), 'utf8').match(/<template>([\s\S]*)<\/template>/)?.[1] ?? ''
  const add = tpl.indexOf('テキスト・リンクを追加'), note = tpl.indexOf('SHARE_LINK_NOTE.body'), tools = tpl.indexOf('fl-tools')
  assert.ok(add > 0 && add < note && note < tools, '追加ボタンと絞り込みの間に置く')
  assert.match(SHARE_LINK_NOTE.title, /共有リンク/)
  assert.match(SHARE_LINK_NOTE.body, /容量/)
  for (const t of Object.values(SHARE_LINK_NOTE)) assert.doesNotMatch(t, /ます|ません|（/)
})
