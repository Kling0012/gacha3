import { test } from 'node:test'
import assert from 'node:assert/strict'
import { importedProject, rememberImport } from '../src/domain/imported.ts'

const mem = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) } }

test('取り込み: アカウントごとに覚える', () => {
  const s = mem()
  assert.equal(importedProject(s, 1), null)
  rememberImport(s, 1, 42)
  assert.equal(importedProject(s, 1), 42)
  assert.equal(importedProject(s, 2), null) // 別のアカウントでは取り込める
  rememberImport(s, 2, 7)
  assert.equal(importedProject(s, 1), 42)
  s.setItem('gacha3-imported', '壊れた')
  assert.equal(importedProject(s, 1), null)
})
