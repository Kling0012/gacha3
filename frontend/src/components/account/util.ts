// アカウントの画面で共通の小物（API の形 → 表示）。Vue に依存しない（tests から読む）。
import type { FileItem, GachaSet, PrizeTag, ServerPityRule } from '../../api/types.ts'

// ApiError（status を持つ Error）だけ文を見せる。types.ts の class は node の型剥がしで読めないので形で見る。
export const errText = (e: unknown, fallback: string) => (e instanceof Error && 'status' in e ? e.message : fallback)
export const num = (v: number) => v.toLocaleString('ja-JP')
// 1GB 以上は GB で出す（2026-11-28 からプランの容量が 1GB・3GB・5GB なので、使用量も同じ単位で読めるように）
export const fmtBytes = (b: number) => (b >= 1024 ** 3 ? `${num(Math.round((b / 1024 ** 3) * 10) / 10)}GB` : b >= 1024 * 1024 ? `${num(Math.round((b / 1024 / 1024) * 10) / 10)}MB` : `${num(Math.max(1, Math.round(b / 1024)))}KB`)
export const isUrl = (s: string | null | undefined) => !!s && /^https?:\/\/\S+$/.test(s.trim())
export const dateText = (iso: string) => new Date(iso).toLocaleDateString('ja-JP', { month: 'numeric', day: 'numeric' })
export const timeText = (iso: string) => new Date(iso).toLocaleString('ja-JP', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })

/** 空 = 使わない（null）。1 以上の整数だけ。 */
export function optInt(v: string): number | null {
  const n = Number(v)
  return v.trim() === '' || !Number.isFinite(n) || n < 1 ? null : Math.floor(n)
}

/** 上のレアリティから（sort_order が大きいほど上）。 */
export const byRank = (tags: PrizeTag[]) => [...tags].sort((a, b) => b.sort_order - a.sort_order)
/**
 * レアリティを足す・動かす・消した後に送り直す天井（#586）。サーバーは「〜以上」を、保存した時のレアリティの一覧（tag_ids）で持つ。
 * 直せる間（can_edit）は今の並びで送り直す（http の ruleToServer が tag_ids を作り直す）。送らない時は null。
 * 抽選した後はサーバーが天井の変更を断るので送らない。元のレアリティが消えた「〜以上」は対象が空になるので送らない
 */
export function pityToResync(s: Pick<GachaSet, 'can_edit' | 'pity_rules'>, tags: PrizeTag[]): ServerPityRule[] | null {
  if (!s.can_edit) return null
  const bases = s.pity_rules.flatMap((r) => (r.reward.kind === 'tag_at_least' ? [r.reward.tag_id] : []))
  if (!bases.length || bases.some((id) => !tags.some((t) => t.id === id))) return null
  return s.pity_rules
}

export function fileIcon(f: Pick<FileItem, 'file_type' | 'mime_type'>): string {
  if (f.file_type === 'text') return 'text'
  const m = f.mime_type ?? ''
  return m.startsWith('image/') ? 'image' : m.startsWith('audio/') ? 'music' : m.startsWith('video/') ? 'video' : 'file'
}

export function price(s: Pick<GachaSet, 'pt_per_roll' | 'bundles'>) {
  if (s.pt_per_roll == null) return '値段未設定'
  const b = s.bundles[0]
  return `1回 ${num(s.pt_per_roll)}pt${b ? ` · ${b.rolls}連 ${num(b.pt)}pt` : ''}`
}

/**
 * 次の天井までの残り（回す画面の 1 行）。rolls = このリスナーがこのガチャで引いた数（履歴の行数）。
 * shortcut: 履歴には pt が無いので pt 天井は出さず、行数には天井で足された分も入る。サーバーが残りを返すようになったら置き換える。
 */
export function nextPitiesServer(s: Pick<GachaSet, 'pity_enabled' | 'pity_count' | 'pity_rules'>, rolls: number, pt = 0): { label: string; left: number; unit: string }[] {
  const out: { label: string; left: number; unit: string }[] = []
  if (s.pity_enabled && s.pity_count && rolls < s.pity_count) out.push({ label: '残り全部確定', left: s.pity_count - rolls, unit: '連' })
  for (const r of s.pity_rules) {
    if (r.n < 1) continue
    if (r.type === 'total_count' && rolls < r.n) out.push({ label: '回数天井', left: r.n - rolls, unit: '連' })
    else if (r.type === 'every_n') out.push({ label: `${r.n}連ごと`, left: r.n - (rolls % r.n), unit: '連' })
    else if (r.type === 'total_pt' && pt < r.n) out.push({ label: 'pt 天井', left: r.n - pt, unit: 'pt' })
  }
  return out.sort((a, b) => (a.unit === b.unit ? a.left - b.left : a.unit === '連' ? -1 : 1))
}

/**
 * レアリティの確率を pct % にする。サーバーの weight は整数なので、全体を 10000（0.01% 刻み）で振り直す（重み 0 の景品は 0 のまま）。
 * 他のレアリティは今の比のまま残り (100 - pct)% を分ける。返すのは景品ごとの新しい weight（mine = このレアリティか）。
 */
export function rescale(prizes: { weight: number; mine: boolean }[], pct: number): number[] {
  const p = Math.min(100, Math.max(0, pct))
  const mine = prizes.filter((x) => x.mine), other = prizes.filter((x) => !x.mine)
  const ms = mine.reduce((a, x) => a + x.weight, 0), os = other.reduce((a, x) => a + x.weight, 0)
  return prizes.map((x) => {
    // 重み 0（ふだんは出ない、天井で名指しした時だけ）は、同じ側に重みのある景品があれば 0 のまま（#512）
    if (x.weight <= 0 && (x.mine ? ms : os) > 0) return 0
    const share = x.mine ? (ms > 0 ? x.weight / ms : 1 / mine.length) * p : os > 0 ? (x.weight / os) * (100 - p) : (100 - p) / other.length
    return Math.max(1, Math.round(share * 100))
  })
}

export const modeLabel = (m: GachaSet['draw_mode']) => (m === 'repeatable' ? '重複あり' : m === 'exhaustible_target' ? '1 人ごとに引切' : '全体で引切')
export const statusLabel = (st: GachaSet['status']) => (st === 'active' ? '有効' : st === 'draft' ? '下書き' : '終了')
