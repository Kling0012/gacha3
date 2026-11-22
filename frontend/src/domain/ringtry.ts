// アイコンリングの試着（C-10）: どの景品に「試着」を出すかと、自分の画像を丸く切り抜いてリングを重ねる描き方。
// 画像はブラウザの中だけで扱い、どこにも送らない（このファイルは通信しない）。

/** 景品の種類（files.item_kind）が設定されていればそれだけで決め、未設定なら今ある情報で推定する。 */
export interface RingMeta { kind?: string | null; mime: string | null; name: string; size?: number | null }
export function isRing(m: RingMeta): boolean {
  if (m.kind != null) return m.kind === 'icon_ring'
  return guessRing(m)
}
// shortcut: 縦横の大きさは受け取りの応答に無いので「正方形に近い」は見ない。透過できる小さめの画像で、壁紙・ヘッダーらしい名前を除く。
// 上げる時に縦横比から item_kind が入るので、ここに来るのは種類が未設定の古い景品だけ
function guessRing(m: RingMeta): boolean {
  if (m.mime !== 'image/png' && m.mime !== 'image/webp') return false
  if (/壁紙|ヘッダー|背景|wall ?paper|header|banner/i.test(m.name)) return false
  return /リング|ring|枠|フレーム|frame/i.test(m.name) || (m.size ?? Infinity) <= 2 * 1024 * 1024
}

/** 自分の画像の置き方。x・y はキャンバスの幅に対する割合のずれ、scale は丸を覆う大きさに対する倍率。 */
export interface Pose { x: number; y: number; scale: number }
export const POSE0: Pose = { x: 0, y: 0, scale: 1 }
/** リングの内側に収める丸の半径（キャンバスの幅に対する割合）。リングの縁が切り口を隠す */
export const INNER = 0.42

type Ctx = Pick<CanvasRenderingContext2D, 'clearRect' | 'save' | 'restore' | 'beginPath' | 'arc' | 'clip' | 'drawImage'>
type Img = CanvasImageSource
/** 自分の画像（w×h）を丸く切り抜いて中央に置き、上にリングを全面に重ねる。 */
export function compose(ctx: Ctx, size: number, ring: Img | null, me: { img: Img; w: number; h: number } | null, p: Pose) {
  ctx.clearRect(0, 0, size, size)
  if (me) {
    const r = size * INNER
    const k = (2 * r * p.scale) / Math.min(me.w, me.h) // 短い辺で丸を覆う
    const w = me.w * k, h = me.h * k
    ctx.save()
    ctx.beginPath()
    ctx.arc(size / 2, size / 2, r, 0, Math.PI * 2)
    ctx.clip()
    ctx.drawImage(me.img, size / 2 - w / 2 + p.x * size, size / 2 - h / 2 + p.y * size, w, h)
    ctx.restore()
  }
  if (ring) ctx.drawImage(ring, 0, 0, size, size)
}
