import { test } from 'node:test'
import assert from 'node:assert/strict'
import { copySources } from '../src/domain/createSheet.ts'

test('コピー元: このプロジェクトが先、他は名前つき、言葉で絞る', () => {
  const lists = [
    { project_id: 2, project: '8月の配信', sets: [{ id: 9, name: '夏ガチャ', prizes: [1, 2], draw_mode: 'repeatable' }] },
    { project_id: 1, project: 'テスト', sets: [{ id: 3, name: 'デジタル', prizes: [], draw_mode: 'exhaustible_set' }] },
  ]
  assert.deepEqual(copySources(1, lists).map((x) => [x.name, x.project]), [['デジタル', null], ['夏ガチャ', '8月の配信']])
  assert.deepEqual(copySources(1, lists, '8月').map((x) => x.id), [9])
})
