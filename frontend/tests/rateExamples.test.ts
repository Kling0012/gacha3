// #277: 確率の欄から「おすすめの例」を開き、選ぶとレアリティごとの確率に入る（合計 100%）。押さなければ何も変わらない
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { EXAMPLES, exampleRates, weightsFor } from '../src/domain/rateExamples.ts'

test('例は 1 回の pt ごと（10/100/200/300/500/1000pt）', () => {
  assert.deepEqual(EXAMPLES.map((e) => e.pt), [10, 100, 200, 300, 500, 1000])
})

for (const k of [1, 2, 3, 4, 6, 8]) {
  test(`レアリティが ${k} 段でも合計 100%、珍しい段ほど低い`, () => {
    for (const e of EXAMPLES) {
      const r = exampleRates(e, k)
      assert.equal(r.length, k)
      assert.ok(Math.abs(r.reduce((a, x) => a + x, 0) - 100) < 1e-9, `${e.pt} ${r}`)
      assert.ok(r.every((x) => x > 0))
      for (let i = 1; i < k; i++) if (i < k - 1) assert.ok(r[i] >= r[i - 1], `${e.pt} ${r}`)
    }
  })
}

test('景品の重みに直す: 段の中の比は保ち、段ごとの確率が例のとおり', () => {
  const prizes = [{ weight: 1, row: 'ssr' }, { weight: 3, row: 'ssr' }, { weight: 10, row: 'r' }, { weight: 50, row: 'lose' }]
  const pct = new Map([['ssr', 4], ['r', 16], ['lose', 80]])
  const w = weightsFor(prizes, pct, 100)
  const sum = w.reduce((a, x) => a + x, 0)
  assert.ok(Math.abs((w[0] + w[1]) / sum * 100 - 4) < 0.05 && Math.abs(w[2] / sum * 100 - 16) < 0.05)
  assert.equal(w[1] / w[0], 3)
  // 端末（重みが % そのもの）は小数のまま
  const lw = weightsFor(prizes, pct, 1)
  assert.ok(Math.abs(lw.reduce((a, x) => a + x, 0) - 100) < 1e-9 && lw[0] === 1)
})

test('アカウントと端末の両方のガチャの確率の欄に「おすすめの例」', () => {
  for (const f of ['views/account/SetEdit.vue', 'views/GachaEdit.vue']) {
    const s = readFileSync(new URL(`../src/${f}`, import.meta.url), 'utf8')
    assert.match(s, /<RateExamples\b/, f)
  }
  const c = readFileSync(new URL('../src/components/RateExamples.vue', import.meta.url), 'utf8')
  assert.ok(c.includes('おすすめの例') && c.includes('今の確率'))
})
