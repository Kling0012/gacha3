// 画面に出る文言で「（…）」で詳細を足さない（利用者 2026-11-22 16:05「( をつけて詳細を書くのはカッコ悪い」）。
// 区別は置き場所でつける。.vue の <template> の文言（HTML コメント・aria-* の値は除く）と、文字列リテラルを見る。
// データの中の括弧（デモの景品名など）は数えない: api/mock.ts の偽データだけ除く。
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, sep } from 'node:path'

const SRC = fileURLToPath(new URL('../src/', import.meta.url))
const DATA = new Set(["'サイン入りチェキ（郵送）'", "'高画質版（Google Drive）'", "'（アーカイブ）'"])

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => { const p = join(dir, n); return statSync(p).isDirectory() ? files(p) : /\.(vue|ts)$/.test(n) ? [p] : [] })
}
function literals(code: string): string[] {
  const noComments = code.replace(/\/\*[\s\S]*?\*\//g, '').split('\n').map((l) => l.replace(/(^|\s)\/\/.*$/, '')).join('\n')
  return noComments.match(/'[^'\n]*'|`[^`\n]*`/g) ?? []
}

test('画面の文言に「（」を使わない', () => {
  const bad: string[] = []
  for (const f of files(SRC)) {
    const s = readFileSync(f, 'utf8')
    const rel = f.slice(SRC.length).split(sep).join('/')
    if (f.endsWith('.vue')) {
      const t = (s.match(/<template>([\s\S]*)<\/template>/)?.[1] ?? '').replace(/<!--[\s\S]*?-->/g, '').replace(/:?aria-[a-z]+="[^"]*"/g, '')
      for (const l of t.split('\n')) if (l.includes('（')) bad.push(`${rel}: ${l.trim()}`)
      const sc = s.match(/<script[^>]*>([\s\S]*?)<\/script>/)?.[1] ?? ''
      for (const lit of literals(sc)) if (lit.includes('（')) bad.push(`${rel}: ${lit}`)
    } else {
      for (const lit of literals(s)) if (lit.includes('（') && !(rel === 'api/mock.ts' && DATA.has(lit))) bad.push(`${rel}: ${lit}`)
    }
  }
  assert.deepEqual(bad, [])
})
