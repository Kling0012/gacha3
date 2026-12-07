import { test } from 'node:test'
import assert from 'node:assert/strict'
import { inferKind, kindOfFile, KINDS } from '../src/domain/prizeKind.ts'

test('IRIAM の素材の寸法から種類を推定する', () => {
  const cases: [number, number, string][] = [
    [513, 513, 'icon_ring'], [800, 800, 'icon_ring'],
    [1125, 480, 'header'], [2048, 874, 'header'], [1500, 500, 'header'],
    [1080, 1920, 'wallpaper'], [1170, 2532, 'wallpaper'], [1080, 2400, 'wallpaper'], [1920, 1080, 'wallpaper'],
    [1074, 1524, 'print'], [744, 1185, 'print'], [1524, 1074, 'print'],
  ]
  for (const [w, h, k] of cases) assert.equal(inferKind(w, h), k, `${w}×${h}`)
})

test('小さい画像・大きさの無い物は推定しない', () => {
  assert.equal(inferKind(128, 128), null)
  assert.equal(inferKind(0, 0), null)
  assert.equal(inferKind(NaN, 500), null)
})

test('表の境目はどちらかに必ず入り、値は全部 KINDS の中', () => {
  for (let r = 0.1; r < 5; r += 0.01) assert.ok(KINDS.includes(inferKind(1000 * r, 1000)!))
})

test('画像でないファイルは読まずに、音声・動画だけ mime から推す（#386）', async () => {
  assert.equal(await kindOfFile(new Blob(['x'], { type: 'audio/mpeg' })), 'voice')
  assert.equal(await kindOfFile(new Blob(['x'], { type: 'application/pdf' })), null)
})
