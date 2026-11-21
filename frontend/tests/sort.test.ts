import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ariaSort, nextSort, sortBy } from '../src/domain/sort.ts'

test('見出しを押すと同じ列は向きが逆、違う列は最初の向き（D15）', () => {
  assert.equal(nextSort('name:asc', 'name'), 'name:desc')
  assert.equal(nextSort('name:desc', 'name'), 'name:asc')
  assert.equal(nextSort('name:asc', 'pt', 'desc'), 'pt:desc')
  assert.equal(ariaSort('pt:desc', 'pt'), 'descending')
  assert.equal(ariaSort('pt:desc', 'name'), 'none')
})
test('並べる: 数・日本語・空は後ろ', () => {
  const xs = [{ n: 'そら', v: 3 }, { n: 'あおい', v: null }, { n: 'きのこ', v: 10 }]
  assert.deepEqual(sortBy(xs, 'v:desc', (x, k) => (x as never)[k]).map((x) => x.n), ['きのこ', 'そら', 'あおい'])
  assert.deepEqual(sortBy(xs, 'n:asc', (x, k) => (x as never)[k]).map((x) => x.n), ['あおい', 'きのこ', 'そら'])
})
