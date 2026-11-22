import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readPsd, rlePlane, writePsd } from '../src/domain/psd.ts'

const fill = (w: number, h: number, rgba: number[]) => Uint8Array.from({ length: w * h * 4 }, (_, i) => rgba[i % 4])

test('PSD: 8BPS・8bit RGB・レイヤーの数と大きさ・日本語の名前を読み返せる', () => {
  const layers = [
    { name: '背景', left: 0, top: 0, width: 40, height: 30, rgba: fill(40, 30, [255, 0, 0, 255]) },
    { name: '見出し', left: 5, top: 4, width: 20, height: 6, rgba: fill(20, 6, [0, 0, 0, 128]) },
    { name: 'ふわふわ SR 画像', left: 10, top: 12, width: 8, height: 8, rgba: fill(8, 8, [0, 255, 0, 255]) },
    { name: '空', left: 0, top: 0, width: 0, height: 0, rgba: new Uint8Array() },
  ]
  const b = writePsd(40, 30, layers, fill(40, 30, [255, 0, 0, 255]))
  const r = readPsd(b)
  assert.equal(r.sig, '8BPS')
  assert.deepEqual([r.channels, r.width, r.height, r.depth, r.mode], [3, 40, 30, 8, 3])
  assert.equal(r.layers.length, 3)
  assert.deepEqual(r.layers.map((l) => [l.name, l.left, l.top, l.width, l.height]), [['背景', 0, 0, 40, 30], ['見出し', 5, 4, 20, 6], ['ふわふわ SR 画像', 10, 12, 8, 8]])
  assert.equal(b[r.imageAt + 1], 1) // 合成画像も RLE
})

// PackBits を戻す（Photoshop の読み方）
function unpack(d: Uint8Array): number[] {
  const out: number[] = []
  for (let i = 0; i < d.length;) {
    const n = d[i++]
    if (n < 128) { for (let k = 0; k <= n; k++) out.push(d[i++]) } else if (n > 128) { for (let k = 0; k < 257 - n; k++) out.push(d[i]); i++ }
  }
  return out
}
test('RLE: 行ごとに縮めて、戻すと元の面になる', () => {
  const w = 300, h = 3
  const rgba = Uint8Array.from({ length: w * h * 4 }, (_, i) => (i % 4 === 1 ? (Math.floor(i / 40) % 3 ? 7 : i & 255) : 0))
  const { counts, data } = rlePlane(rgba, 1, w, h)
  let at = 0
  for (let y = 0; y < h; y++) {
    const len = (counts[y * 2] << 8) | counts[y * 2 + 1]
    assert.deepEqual(unpack(data.slice(at, at + len)), Array.from({ length: w }, (_, x) => rgba[(y * w + x) * 4 + 1]))
    at += len
  }
  assert.equal(at, data.length)
  assert.ok(rlePlane(new Uint8Array(w * h * 4), 0, w, h).data.length < 20 * h) // 同じ色の行は数バイト
})
