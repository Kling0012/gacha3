import type { FileItem, FileList, FileQuery } from '../api/types.ts'

/** 全ページを読む（サーバーの 1 回の上限は 200 件、#132）。 */
export async function allFiles(list: (q: FileQuery) => Promise<FileList>, q: FileQuery = {}): Promise<FileItem[]> {
  const out: FileItem[] = []
  for (let page = 1; ; page++) {
    const r = await list({ ...q, page, page_size: 200 })
    out.push(...r.items)
    if (page >= r.pages || !r.items.length) return out
  }
}
