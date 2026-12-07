// 景品の種類を画像の縦横比から推定する（B-7）。値は backend/app/schemas/file.py の ItemKind と揃える
// 寸法の目安: アイコンリング 513×513・IRIAM ヘッダー 1125×480・X ヘッダー 1500×500・壁紙 1080×1920〜1170×2532・PC 壁紙 1920×1080・L 判 1074×1524・チェキ 744×1185
export type ItemKind = 'icon_ring' | 'wallpaper' | 'header' | 'print' | 'voice' | 'video' | 'other'
export const KIND_LABEL: Record<ItemKind, string> = { icon_ring: 'アイコンリング', wallpaper: '壁紙', header: 'ヘッダー', print: 'プリント', voice: '音声', video: '動画', other: 'その他' }
export const KINDS = Object.keys(KIND_LABEL) as ItemKind[]

// 比 = 横 ÷ 縦。上から順に、max 未満の最初の行
const RULES: { max: number; kind: ItemKind }[] = [
  { max: 0.6, kind: 'wallpaper' }, // 9:16・9:19.5 の縦長
  { max: 0.85, kind: 'print' }, // チェキ・L 判の縦
  { max: 1.18, kind: 'icon_ring' }, // ほぼ正方形
  { max: 1.6, kind: 'print' }, // L 判の横
  { max: 2, kind: 'wallpaper' }, // 16:9 の PC 壁紙
  { max: Infinity, kind: 'header' }, // 2.34:1・3:1 の横長
]
// これより小さい画像は素材の大きさではないので推定しない
const MIN_EDGE = 256

export function inferKind(w: number, h: number): ItemKind | null {
  if (!(w > 0 && h > 0) || Math.max(w, h) < MIN_EDGE) return null
  const r = w / h
  return RULES.find((x) => r < x.max)!.kind
}

/** 種類が未設定のファイルは mime から推す。音声・動画だけ（#386） */
export function kindFromMime(mime: string | null | undefined): ItemKind | null {
  if (mime?.startsWith('audio/')) return 'voice'
  if (mime?.startsWith('video/')) return 'video'
  return null
}

/** 一覧の絞り込みで使う種類。種類の無い物（テキスト・準備中・小さい画像）はその他 */
export const filterKind = (kind: ItemKind | null): ItemKind => kind ?? 'other'

/** 並びに種類がある物だけ（KINDS の順） */
export function kindsOf(kinds: (ItemKind | null)[]): ItemKind[] {
  const has = new Set(kinds.map(filterKind))
  return KINDS.filter((k) => has.has(k))
}

// 上げる前に画像の大きさを読む。音声・動画は mime で決まる。読めない時は推定しない
export async function kindOfFile(file: Blob): Promise<ItemKind | null> {
  if (!file.type.startsWith('image/')) return kindFromMime(file.type)
  try {
    const b = await createImageBitmap(file)
    const k = inferKind(b.width, b.height)
    b.close()
    return k
  } catch { return null }
}
