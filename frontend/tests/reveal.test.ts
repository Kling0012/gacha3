import { test } from 'node:test'
import assert from 'node:assert/strict'
import { revealVars, topSort } from '../src/domain/reveal.ts'

test('結果の出方: 均一でない間、5 行目以降は同時、先頭が一番大きく動く', () => {
  assert.deepEqual([0, 1, 2, 3, 4, 9].map((i) => revealVars(i)['--d']), ['0ms', '35ms', '60ms', '80ms', '95ms', '95ms'])
  assert.equal(revealVars(0)['--y'], '10px')
  assert.equal(revealVars(3)['--y'], '6px')
})
test('光るのは一番上のレアリティだけ、1 段しかなければ光らない', () => {
  assert.equal(topSort([-3, -1, -3, -2]), -3)
  assert.equal(topSort([-1, -1]), null)
  assert.equal(topSort([]), null)
})
import { loadReveal, revealTier, saveReveal } from '../src/domain/reveal.ts'

test('演出の選び方: 何も保存していなければ今までの出し方、知らない値も今まで通り', () => {
  const m = new Map<string, string>()
  const s = { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) }
  assert.equal(loadReveal(s), 'normal')
  m.set('gacha3-reveal', 'x')
  assert.equal(loadReveal(s), 'normal')
  saveReveal(s, 'rich'); assert.equal(loadReveal(s), 'rich')
  saveReveal(s, 'off'); assert.equal(loadReveal(s), 'off')
})
test('強めの演出: 一番上のレアリティほど強く、6 行目以降とハズレは動かない', () => {
  const sorts = [-3, -2, -1]
  assert.equal(revealTier(0, -3, false, sorts), 2)
  assert.equal(revealTier(1, -2, false, sorts), 1)
  assert.equal(revealTier(2, -1, false, sorts), 0)
  assert.equal(revealTier(0, -3, true, sorts), 0)
  assert.equal(revealTier(5, -3, false, sorts), 0)
  assert.equal(revealTier(0, -1, false, [-1, -1]), 0)
})
