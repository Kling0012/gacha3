// 画面デザインのモック（docs/design/mock、2026-11-28）。index.html から読むファイルがそろい、どれも読み込める形であること。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { Script } from 'node:vm'

const DIR = fileURLToPath(new URL('../../docs/design/mock/', import.meta.url))
const html = readFileSync(join(DIR, 'index.html'), 'utf8')
const refs = [...html.matchAll(/<(?:script|link)\b[^>]*\b(?:src|href)="([^"#:]+)"/g)].map((m) => m[1])
const files = (d: string): string[] => readdirSync(d).flatMap((n) => { const p = join(d, n); return statSync(p).isDirectory() ? files(p) : [relative(DIR, p).split(sep).join('/')] })
const css = (f: string) => readFileSync(join(DIR, 'css', f), 'utf8')
const rule = (src: string, sel: string) => { const i = src.indexOf(`\n${sel} {`); assert.ok(i >= 0, `${sel} がある`); return src.slice(i, src.indexOf('}', i)) }

test('モック: index.html が読む css・js がすべてある', () => {
  assert.ok(refs.length > 0)
  assert.deepEqual(refs.filter((r) => !existsSync(join(DIR, r))), [])
})

test('モック: css・js はすべて index.html から読まれる', () => {
  const code = files(DIR).filter((f) => /\.(css|js)$/.test(f))
  assert.deepEqual(code.filter((f) => !refs.includes(f)), [])
})

test('モック: js はどれも文法として読める', () => {
  const bad: string[] = []
  for (const f of refs.filter((r) => r.endsWith('.js'))) {
    try { new Script(readFileSync(join(DIR, f), 'utf8'), { filename: f }) } catch (e) { bad.push(`${f}: ${(e as Error).message}`) }
  }
  assert.deepEqual(bad, [])
})

test('モック: css・js が見る画像がすべてある', () => {
  const imgs = new Set(refs.flatMap((r) => [...readFileSync(join(DIR, r), 'utf8').matchAll(/assets\/[\w./-]+/g)].map((m) => m[0])))
  assert.ok(imgs.size > 0)
  assert.deepEqual([...imgs].filter((r) => !existsSync(join(DIR, r))), [])
})

test('モック: 本文に重ねる固定の帯がない（ガチャ実行の操作帯・デモツール）', () => {
  assert.doesNotMatch(rule(css('screens.css'), '.actionbar'), /position: (fixed|sticky)/)
  assert.doesNotMatch(rule(css('pages.css'), '.dock'), /position: (fixed|sticky)/)
})

test('モック: プラン比較の表は枠の中で横スクロールし、読み上げ用の文字が画面外へ出ない', () => {
  const w = rule(css('screens.css'), '.plan-wrap')
  assert.match(w, /position: relative/)
  assert.match(w, /overflow-x: auto/)
})

test('モック: 手元の PC のパスを含めない', () => {
  const bad = files(DIR).filter((f) => /\.(html|css|js)$/.test(f) && /file:\/\/\/|[A-Z]:\\Users\\|AppData/.test(readFileSync(join(DIR, f), 'utf8')))
  assert.deepEqual(bad, [])
})
