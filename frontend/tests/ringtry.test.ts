import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { compose, isRing, POSE0 } from '../src/domain/ringtry.ts'

test('試着を出す景品: 種類が分かればそれだけで決め、無ければ透過できる小さめの画像を推定する', () => {
  assert.equal(isRing({ kind: 'icon_ring', mime: 'image/jpeg', name: 'a.jpg' }), true)
  assert.equal(isRing({ kind: 'wallpaper', mime: 'image/png', name: 'リング.png', size: 1 }), false)
  assert.equal(isRing({ mime: 'image/png', name: 'a.png', size: 300_000 }), false) // 種類が未設定で名前に手がかりが無ければ出さない（スタンプに出さない）
  assert.equal(isRing({ mime: 'image/png', name: 'アイコンリング.png', size: 9_000_000 }), true)
  assert.equal(isRing({ mime: 'image/png', name: 'big.png', size: 9_000_000 }), false)
  assert.equal(isRing({ mime: 'image/png', name: '壁紙.png', size: 300_000 }), false)
  assert.equal(isRing({ mime: 'image/jpeg', name: 'リング.jpg', size: 1 }), false)
  assert.equal(isRing({ mime: null, name: 'リング', size: 1 }), false)
})

test('重ね方: 自分の画像を丸く切り抜いて中央、リングを上に全面。通信しない', () => {
  const calls: unknown[][] = []
  const ctx = new Proxy({}, { get: (_, k) => (...a: unknown[]) => void calls.push([k, ...a]) }) as never
  const saved = globalThis.fetch
  let fetched = 0
  globalThis.fetch = (() => { fetched++; throw new Error('fetch') }) as never
  try {
    compose(ctx, 100, 'RING' as never, { img: 'ME' as never, w: 200, h: 100 }, { ...POSE0, x: 0.1 })
  } finally { globalThis.fetch = saved }
  assert.equal(fetched, 0)
  assert.deepEqual(calls.map((c) => c[0]), ['clearRect', 'save', 'beginPath', 'arc', 'clip', 'drawImage', 'restore', 'drawImage'])
  assert.deepEqual(calls[3].slice(1, 4), [50, 50, 42])
  // 短い辺（100）が丸の直径 84 に合う → 168×84、中央から右へ 10
  assert.deepEqual(calls[5], ['drawImage', 'ME', 50 - 84 + 10, 50 - 42, 168, 84])
  assert.deepEqual(calls[7], ['drawImage', 'RING', 0, 0, 100, 100])
})

test('試着の部品は自分の画像をどこにも送らない: 通信の口を持たない', () => {
  for (const f of ['../src/components/RingTry.vue', '../src/domain/ringtry.ts']) {
    const code = readFileSync(new URL(f, import.meta.url), 'utf8').split('\n').filter((l) => !/^\s*\/\//.test(l)).join('\n')
    assert.doesNotMatch(code, /fetch|XMLHttpRequest|sendBeacon|WebSocket|EventSource|\/api\/|from '\.\.\/api/, f)
  }
})
