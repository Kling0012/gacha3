import { test } from 'node:test'
import assert from 'node:assert/strict'
import { TERMS } from '../src/domain/terms.ts'

test('規約の下書きは設計案 D6 の項目（Discord・広告・端末・受け取りリンク）を含む', () => {
  const all = TERMS.map((s) => s.h + s.p.join('')).join('\n')
  for (const k of ['Discord', '広告', '端末', '受け取りリンク', 'バックアップ']) assert.ok(all.includes(k), k)
})
