import { test } from 'node:test'
import assert from 'node:assert/strict'
import { discordCandidates } from '../src/domain/discordNames.ts'

test('Discord の名前の候補: 当たる名前だけ、前から一致を先に', () => {
  assert.deepEqual(discordCandidates(['あおい', 'みるく姫', 'ひめあお'], [], 'あお'), ['あおい', 'ひめあお'])
  assert.deepEqual(discordCandidates(['あおい'], [], ''), [])
})
test('Discord の名前の候補: もういるメンバーと同じ名前・打った名前そのものは出さない', () => {
  assert.deepEqual(discordCandidates(['ＭＩＬＫ', 'milk2', 'milk'], [{ name: 'Milk' }], 'mil'), ['milk2'])
  assert.deepEqual(discordCandidates(['あおい', 'あおいろ'], [], 'あおい'), ['あおいろ'])
})
