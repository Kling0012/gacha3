import type { FileItem, FileList, FileQuery } from '../api/types.ts'

/** 景品ファイルの追加ボタンの下の案内。容量を使わずに大きな景品を渡す方法を、追加する場所で知らせる（モック 2026-11-28）。 */
export const SHARE_LINK_NOTE = {
  title: '共有リンクも使える。',
  body: '容量が足りないときや大きなファイルは、Google Drive などの共有リンクをテキストの景品にできる。',
} as const

/** 全ページを読む（サーバーの 1 回の上限は 200 件、#132）。 */
export async function allFiles(list: (q: FileQuery) => Promise<FileList>, q: FileQuery = {}): Promise<FileItem[]> {
  const out: FileItem[] = []
  for (let page = 1; ; page++) {
    const r = await list({ ...q, page, page_size: 200 })
    out.push(...r.items)
    if (page >= r.pages || !r.items.length) return out
  }
}
