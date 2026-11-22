import { test } from 'node:test'
import assert from 'node:assert/strict'
import { filterProjects, usagePct } from '../src/domain/listing.ts'

test('一覧を探す: 空なら全部、言葉で名前を探す', () => {
  const ps = [{ name: '夏の配信' }, { name: 'テスト' }, { name: 'ＳＵＭＭＥＲ ガチャ' }]
  assert.equal(filterProjects(ps, '  ').length, 3)
  assert.deepEqual(filterProjects(ps, 'summer').map((p) => p.name), ['ＳＵＭＭＥＲ ガチャ'])
})
test('容量の帯: 上限が無ければ出さない、100% で止める', () => {
  assert.equal(usagePct(10, null), null)
  assert.equal(usagePct(null, 100), 0)
  assert.equal(usagePct(25, 100), 25)
  assert.equal(usagePct(300, 100), 100)
})
