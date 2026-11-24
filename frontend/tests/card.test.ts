import { test } from 'node:test'
import assert from 'node:assert/strict'
import { cardRows } from '../src/domain/card.ts'

test('cardRows: ハズレは 1 行にまとめて最後', () => {
  const r = cardRows([{ name: 'A', tag: 'SR', n: 1 }, { name: 'はずれ1', n: 3, lose: true }, { name: 'B', tag: 'N', n: 2 }, { name: 'はずれ2', n: 2, lose: true }])
  assert.deepEqual(r.map((x) => [x.name, x.n, x.muted]), [['A', 1, false], ['B', 2, false], ['ハズレ', 5, true]])
})

test('cardRows: 入りきらない分は「ほか n 種」で数を合わせる', () => {
  const rows = Array.from({ length: 20 }, (_, i) => ({ name: `P${i}`, n: 2 }))
  const r = cardRows([...rows, { name: 'x', n: 4, lose: true }], 14)
  assert.equal(r.length, 14)
  assert.equal(r[12].name, 'ほか 8 種')
  assert.equal(r.reduce((a, x) => a + x.n, 0), 44)
})

import { CARD_SIZES, capacity, cardPages } from '../src/domain/card.ts'

const many = (k: number) => Array.from({ length: k }, (_, i) => ({ name: `P${i}`, tag: i % 2 ? 'SR' : 'R', n: 1 }))

test('既定は横 1200×630、品目が多い時は A＝上位だけ＋ほか N 種', () => {
  assert.deepEqual(CARD_SIZES.wide, [1200, 630])
  const [p] = cardPages(many(30), 'wide', 'A')
  assert.equal(p.length, capacity('wide', 'A'))
  assert.match(p[p.length - 1].name, /^ほか \d+ 種$/)
  assert.equal(p.reduce((a, r) => a + r.n, 0), 30)
})

test('B は 2 倍まで詰める・C は複数枚・D はレア度ごと', () => {
  assert.equal(cardPages(many(30), 'wide', 'B')[0].length, capacity('wide', 'B'))
  const c = cardPages(many(30), 'wide', 'C')
  assert.equal(c.length, Math.ceil(30 / capacity('wide', 'A')))
  assert.equal(c.flat().reduce((a, r) => a + r.n, 0), 30)
  assert.ok(!c.flat().some((r) => r.name.startsWith('ほか')))
  const d = cardPages([...many(9), { name: 'x', n: 4, lose: true }], 'tall', 'D')[0]
  assert.deepEqual(d.map((r) => [r.tag, r.name, r.n]), [['R', '5 種', 5], ['SR', '4 種', 4], [null, 'ハズレ', 4]])
})

test('X の投稿画面の URL', async () => {
  const { xIntent } = await import('../src/domain/card.ts')
  const u = new URL(xIntent('冬の景品ガチャの結果', 'https://pon.klinglab.app/c/abc', ['ガチャボックス']))
  assert.equal(u.host, 'x.com')
  assert.equal(u.searchParams.get('hashtags'), 'ガチャボックス')
  assert.equal(u.searchParams.get('url'), 'https://pon.klinglab.app/c/abc')
})

test('D でレア度の無い景品は「景品 N 種」', () => {
  const d = cardPages([{ name: 'a', n: 2 }, { name: 'b', n: 3 }], 'square', 'D')[0]
  assert.deepEqual(d.map((r) => [r.tag, r.name, r.n]), [[null, '景品 2 種', 5]])
})
