// 最小の PSD（8bit RGB・RLE・レイヤー付き）。アイビスペイント・Photoshop が読む形だけを書く。
// ag-psd は数百 KB あるので使わない。形は Adobe の「Photoshop File Formats Specification」の Layer and Mask Information。
// DOM に依存しない（tests から読み返す）。

export interface PsdLayer { name: string; left: number; top: number; width: number; height: number; rgba: Uint8ClampedArray | Uint8Array }

class Out {
  parts: Uint8Array[] = []
  small: number[] = []
  length = 0
  u8(v: number) { this.small.push(v & 255); this.length++ }
  u16(v: number) { this.u8(v >> 8); this.u8(v) }
  u32(v: number) { this.u16(v >>> 16); this.u16(v & 0xffff) }
  str(s: string) { for (const c of s) this.u8(c.charCodeAt(0)) }
  bytes(b: Uint8Array) { this.flush(); this.parts.push(b); this.length += b.length }
  pad(n: number) { while (this.length % n) this.u8(0) }
  flush() { if (this.small.length) { this.parts.push(Uint8Array.from(this.small)); this.small = [] } }
  done(): Uint8Array {
    this.flush()
    const r = new Uint8Array(this.length)
    let at = 0
    for (const x of this.parts) { r.set(x, at); at += x.length }
    return r
  }
}

// RGBA の 1 面（c = 0 R・1 G・2 B・3 A）を行ごとに PackBits で縮める。返すのは行の長さの表（u16）と中身
export function rlePlane(rgba: ArrayLike<number>, c: number, w: number, h: number): { counts: Uint8Array; data: Uint8Array } {
  const counts = new Uint8Array(h * 2)
  const data = new Uint8Array(h * (w + Math.ceil(w / 128)))
  let o = 0
  const px = (y: number, x: number) => rgba[(y * w + x) * 4 + c]
  for (let y = 0; y < h; y++) {
    const start = o
    let x = 0
    while (x < w) {
      let run = 1
      while (x + run < w && run < 128 && px(y, x + run) === px(y, x)) run++
      if (run >= 2) { data[o++] = 257 - run; data[o++] = px(y, x); x += run; continue }
      let lit = 1
      while (x + lit < w && lit < 128 && !(x + lit + 1 < w && px(y, x + lit) === px(y, x + lit + 1))) lit++
      data[o++] = lit - 1
      for (let i = 0; i < lit; i++) data[o++] = px(y, x + i)
      x += lit
    }
    counts[y * 2] = (o - start) >> 8; counts[y * 2 + 1] = (o - start) & 255
  }
  return { counts, data: data.slice(0, o) }
}

type Planes = ReturnType<typeof rlePlane>[]

function record(o: Out, l: PsdLayer, planes: Planes) {
  o.u32(l.top); o.u32(l.left); o.u32(l.top + l.height); o.u32(l.left + l.width)
  o.u16(4)
  ;[-1, 0, 1, 2].forEach((id, i) => { o.u16(id & 0xffff); o.u32(2 + planes[i].counts.length + planes[i].data.length) })
  o.str('8BIMnorm'); o.u8(255); o.u8(0); o.u8(0); o.u8(0)
  const ex = new Out()
  ex.u32(0); ex.u32(0) // マスクなし・ブレンド範囲なし
  const ascii = [...l.name].map((c) => (c.charCodeAt(0) < 128 ? c : '_')).join('').slice(0, 255)
  ex.u8(ascii.length); ex.str(ascii); ex.pad(4)
  // 日本語の名前は luni（UTF-16BE）で持つ
  const lu = new Out()
  lu.u32(l.name.length); for (let i = 0; i < l.name.length; i++) lu.u16(l.name.charCodeAt(i)); lu.pad(4)
  ex.str('8BIMluni'); ex.u32(lu.length); ex.bytes(lu.done())
  o.u32(ex.length); o.bytes(ex.done())
}

/** レイヤーは下から上の順。composite は全体の RGBA（不透明の前提で RGB だけ書く）。 */
export function writePsd(width: number, height: number, layers: PsdLayer[], composite: ArrayLike<number>): Uint8Array {
  const o = new Out()
  o.str('8BPS'); o.u16(1); for (let i = 0; i < 6; i++) o.u8(0)
  o.u16(3); o.u32(height); o.u32(width); o.u16(8); o.u16(3)
  o.u32(0) // カラーモード
  o.u32(0) // 画像リソース
  const li = new Out()
  const ls = layers.filter((l) => l.width > 0 && l.height > 0)
  li.u16(ls.length)
  const planes = ls.map((l) => [3, 0, 1, 2].map((c) => rlePlane(l.rgba, c, l.width, l.height)))
  ls.forEach((l, i) => record(li, l, planes[i]))
  for (const ps of planes) for (const p of ps) { li.u16(1); li.bytes(p.counts); li.bytes(p.data) }
  li.pad(2)
  o.u32(li.length + 8); o.u32(li.length); o.bytes(li.done()); o.u32(0) // 全体のマスクなし
  o.u16(1)
  const all = [0, 1, 2].map((c) => rlePlane(composite, c, width, height))
  for (const p of all) o.bytes(p.counts)
  for (const p of all) o.bytes(p.data)
  return o.done()
}

/** 試験用: 頭とレイヤーの名前・大きさを読み返す。 */
export function readPsd(b: Uint8Array) {
  const v = new DataView(b.buffer, b.byteOffset, b.byteLength)
  const sig = String.fromCharCode(...b.slice(0, 4))
  const channels = v.getUint16(12), height = v.getUint32(14), width = v.getUint32(18), depth = v.getUint16(22), mode = v.getUint16(24)
  let p = 26
  p += 4 + v.getUint32(p)
  p += 4 + v.getUint32(p)
  const lmEnd = p + 4 + v.getUint32(p)
  p += 8
  const count = Math.abs(v.getInt16(p)); p += 2
  const layers: { name: string; top: number; left: number; width: number; height: number }[] = []
  let data = 0
  for (let i = 0; i < count; i++) {
    const top = v.getInt32(p), left = v.getInt32(p + 4), bottom = v.getInt32(p + 8), right = v.getInt32(p + 12); p += 16
    const nc = v.getUint16(p); p += 2
    for (let c = 0; c < nc; c++) { data += v.getUint32(p + 2); p += 6 }
    p += 12
    const exLen = v.getUint32(p); p += 4
    const exEnd = p + exLen
    p += 4 + v.getUint32(p); p += 4 + v.getUint32(p)
    p += Math.ceil((b[p] + 1) / 4) * 4
    let name = ''
    while (p < exEnd) {
      const key = String.fromCharCode(...b.slice(p + 4, p + 8)); const len = v.getUint32(p + 8); p += 12
      if (key === 'luni') { const k = v.getUint32(p); for (let j = 0; j < k; j++) name += String.fromCharCode(v.getUint16(p + 4 + j * 2)) }
      p += len
    }
    layers.push({ name, top, left, width: right - left, height: bottom - top })
  }
  return { sig, channels, width, height, depth, mode, layers, channelBytes: data, imageAt: lmEnd, size: b.length }
}
