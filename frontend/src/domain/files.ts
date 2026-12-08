import type { FileItem, FileList, FileQuery } from '../api/types.ts'
import { PLANS, type Tier } from './plan.ts'

/** 「ファイル景品のしくみ」の共有リンクの案内。容量を使わずに大きな景品を渡す方法を知らせる（モック 2026-11-28 の文）。 */
export const SHARE_LINK_NOTE = {
  title: '共有リンクも利用できます。',
  body: '容量が足りないときや大きなファイルは、Google ドライブ・Dropbox・OneDrive などの共有リンクをテキストの景品にできます。',
} as const

/** 「ファイル景品のしくみ」の案内を開いて出すか。記録が無ければ狭い画面だけ畳む（#377 は狭い画面の不具合） */
export function guideOpenAt(saved: string | null, narrow: boolean): boolean {
  return saved ? saved === 'open' : !narrow
}

/** 使用容量の説明に出すプランの呼び方。「無料」は「無料プラン」と呼ぶ */
export function capName(tier: Tier): string {
  const p = PLANS.find((x) => x.tier === tier)
  if (!p) throw new Error(`知らないプラン: ${tier}`)
  return tier === 0 ? `${p.name}プラン` : p.name
}

/** 全ページを読む（サーバーの 1 回の上限は 200 件、#132）。 */
export async function allFiles(list: (q: FileQuery) => Promise<FileList>, q: FileQuery = {}): Promise<FileItem[]> {
  const out: FileItem[] = []
  for (let page = 1; ; page++) {
    const r = await list({ ...q, page, page_size: 200 })
    out.push(...r.items)
    if (page >= r.pages || !r.items.length) return out
  }
}
