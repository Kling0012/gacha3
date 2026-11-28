// マージの衝突の印が残ったまま master に入るのを止める（2026-11-27 履歴の画面に <<<<<<< が出ていた）
import { fileURLToPath } from 'node:url'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => { const p = join(dir, n); return statSync(p).isDirectory() ? files(p) : /\.(vue|ts|css|html)$/.test(n) ? [p] : [] })
}

test('src に衝突の印が無い', () => {
  const bad = files(fileURLToPath(new URL('../src', import.meta.url))).filter((f) => /^(<<<<<<< |=======$|>>>>>>> )/m.test(readFileSync(f, 'utf8')))
  assert.deepEqual(bad, [])
})
