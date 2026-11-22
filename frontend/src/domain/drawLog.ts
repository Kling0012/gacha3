// 履歴から直す（A-1）の記録の 1 行の文。誰がいつ何をしたかをシートの下に出す
export interface DrawLogLike { action: string; detail: Record<string, unknown> | null; by: string | null; at: string | null }

export function drawLogText(g: DrawLogLike, prize: (id: number) => string, member: (id: number) => string): string {
  const d = (g.detail ?? {}) as Record<string, number | undefined>
  switch (g.action) {
    case 'void': return '取り消し'
    case 'restore': return '取り消しを戻した'
    case 'adjust': return `${prize(Number(d.prize_id))}を ${d.from} → ${d.to} 個に`
    case 'convert': return `${prize(Number(d.from_prize_id))}を${prize(Number(d.to_prize_id))}に ${d.count} 個`
    case 'transfer': return d.prize_id != null
      ? `${prize(Number(d.prize_id))} ${d.count} 個を${member(Number(d.to_target_id))}へ`
      : `${member(Number(d.from_target_id))}から${member(Number(d.to_target_id))}へ移した`
    case 'resend': return 'Discord に送り直した'
    default: return g.action
  }
}

/** 替える・移すで選べる個数の上限（その景品の今の個数）。 */
export function maxOf(items: { prize_id: number; count: number }[], prizeId: number | null): number {
  return items.find((x) => x.prize_id === prizeId)?.count ?? 0
}
