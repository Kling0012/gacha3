import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { copySources } from '../src/domain/createSheet.ts'
import type { CopySource } from '../src/api/types.ts'

test('コピー元: このプロジェクトが先、他は名前つき、言葉で絞る', () => {
  const items: CopySource[] = [
    { id: 9, name: '夏ガチャ', project_id: 2, project_name: '8月の配信', prize_count: 2, draw_mode: 'repeatable' },
    { id: 3, name: 'デジタル', project_id: 1, project_name: 'テスト', prize_count: 0, draw_mode: 'exhaustible_set' },
  ]
  assert.deepEqual(
    copySources(1, items).map((x) => [x.name, x.project, x.prizes, x.draw_mode]),
    [
      ['デジタル', null, 0, 'exhaustible_set'],
      ['夏ガチャ', '8月の配信', 2, 'repeatable'],
    ],
  )
  assert.deepEqual(copySources(1, items, '8月').map((x) => x.id), [9])
  assert.deepEqual(copySources(1, items, 'デジタル').map((x) => x.id), [3])
})

test('http.ts の listSetSummaries と listCopySources は listTags を呼ばない', () => {
  const httpSrc = readFileSync(fileURLToPath(new URL('../src/api/http.ts', import.meta.url)), 'utf8')
  const sum = httpSrc.match(/async listSetSummaries\(pid\) \{[\s\S]*?\n {2}\},/)?.[0] ?? ''
  const copy = httpSrc.match(/async listCopySources\(pid\) \{[\s\S]*?\n {2}\},/)?.[0] ?? ''
  assert.ok(sum.includes('view=summary'), 'listSetSummaries calls view=summary')
  assert.ok(!sum.includes('listTags'), 'listSetSummaries does not call listTags')
  assert.ok(copy.includes('/gacha-sets/copy-sources'), 'listCopySources calls copy-sources')
  assert.ok(!copy.includes('listTags'), 'listCopySources does not call listTags')
})
