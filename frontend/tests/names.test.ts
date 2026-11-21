import { test } from 'node:test'
import assert from 'node:assert/strict'
import { nameKey, sameName, searchNames } from '../src/domain/names.ts'
import { costForRolls } from '../src/domain/pt.ts'

test('名前: 空白・全角半角・大文字小文字を無視して比べる', () => {
  assert.equal(nameKey('ミルク ちゃん'), nameKey('ﾐﾙｸ　ちゃん'))
  assert.equal(nameKey('Milk'), nameKey('ｍｉｌｋ'))
  const people = [{ name: 'ミルク ちゃん' }, { name: 'こはる' }, { name: 'みるく' }]
  assert.equal(sameName(people, 'ﾐﾙｸちゃん')?.name, 'ミルク ちゃん')
  assert.equal(sameName(people, '  '), undefined)
  assert.deepEqual(searchNames(people, 'ﾐﾙ').map((x) => x.name), ['ミルク ちゃん'])
  // 上限なし
  const many = Array.from({ length: 120 }, (_, i) => ({ name: `ゲスト${i}` }))
  assert.equal(searchNames(many, 'ｹﾞｽﾄ').length, 120)
})

test('連数の pt: 一番安い組み合わせ', () => {
  assert.equal(costForRolls(11, 100, [{ rolls: 11, pt: 1000 }]), 1000)
  assert.equal(costForRolls(12, 100, [{ rolls: 11, pt: 1000 }]), 1100)
  assert.equal(costForRolls(5, null, []), 0)
})
