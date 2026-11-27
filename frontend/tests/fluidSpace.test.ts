// 余白は画面の大きさに比例して連続で変える（利用者 2026-11-25 18:32「隙間とか、自動で最適化しないといろんなデバイスに対応できなくない?」、#317）。
// 変数を clamp(最小, 比例, 最大) にし、最大は 8 の刻みの今までの値。画面ごとの @media で余白の変数・節の余白を上書きしない。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8')
const root = read('../src/style.css')
const views = { Top: read('../src/views/Top.vue') }
const MAX: Record<string, number> = { 1: 4, 2: 8, 3: 12, 4: 16, 6: 24, 8: 32, 12: 48, 16: 64 }
const G_MAX: Record<string, number> = { 1: 8, 2: 16, 3: 24, 4: 40, 5: 64 }

// @media の塊の中身を全部取り出す
const mediaBlocks = (s: string) => {
  const out: string[] = []
  for (let i = s.indexOf('@media'); i >= 0; i = s.indexOf('@media', i + 1)) {
    let j = s.indexOf('{', i) + 1, d = 1
    const start = j
    while (d && j < s.length) { if (s[j] === '{') d++; else if (s[j] === '}') d--; j++ }
    out.push(s.slice(start, j - 1))
  }
  return out
}

test('--space-* は clamp で、最大は今までの値', () => {
  for (const [n, max] of Object.entries(MAX)) {
    const m = root.match(new RegExp(`--space-${n}: clamp\\((\\d+)px, [^;]*var\\(--fl-t\\)[^;]*, (\\d+)px\\);`))
    assert.ok(m, `--space-${n} が clamp`)
    assert.equal(Number(m![2]), max, `--space-${n} の最大`)
    assert.ok(Number(m![1]) < max, `--space-${n} の最小は最大より小さい`)
  }
  assert.match(root, /--fl-t: calc\([^;]*vw[^;]*svh[^;]*\);/, '比例の元は画面の幅と高さ')
})

for (const [name, src] of Object.entries(views)) {
  const css = src.slice(src.indexOf('<style'))
  test(`${name}: --g1〜--g5 は clamp で、最大は今までの値`, () => {
    for (const [n, max] of Object.entries(G_MAX)) {
      const m = css.match(new RegExp(`--g${n}: clamp\\((\\d+)px, [^;]*var\\(--fl-t\\)[^;]*, (\\d+)px\\);`))
      assert.ok(m, `--g${n} が clamp`)
      assert.equal(Number(m![2]), max)
    }
    // 節の間 = 前の節の下 + 次の節の上。最大どうしでも 64px を超えない
    assert.ok(G_MAX[3] * 2 <= 64 && G_MAX[3] + G_MAX[4] <= 64)
  })
  test(`${name}: @media で余白の変数・節の余白を上書きしない`, () => {
    for (const b of mediaBlocks(css)) {
      assert.doesNotMatch(b, /--g\d:/, '@media の中で --g を上書きしない')
      assert.doesNotMatch(b, /\.(sec|end|first|cover|home|gd|card|way|txt)(,[^{]*)? \{[^}]*(padding|gap|margin)[^}]*var\(--g\d\)/, '@media の中で節・カードの余白を上書きしない')
    }
  })
}

test('.page の左右の余白は @media でなく --gutter で変える', () => {
  assert.match(root, /--gutter: clamp\(16px, [^;]*vw[^;]*, 24px\);/)
  for (const b of mediaBlocks(root)) assert.doesNotMatch(b, /\.page \{[^}]*padding-(left|right)/)
})

// 使い方ガイド（2026-11-27 サイドバー型）は自前の --g を持たず、画面に比例する全体の --space-* だけを使う
test('Guide: 余白は全体の --space-* だけ、px の決め打ちの余白を増やさない', () => {
  const css = read('../src/views/Guide.vue').slice(read('../src/views/Guide.vue').indexOf('<style'))
  assert.doesNotMatch(css, /--g\d/)
  assert.doesNotMatch(css, /(padding|gap|margin)[a-z-]*: \d+px/)
})
