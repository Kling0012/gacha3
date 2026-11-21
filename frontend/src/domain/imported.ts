// この端末のガチャをどのアカウントのどのプロジェクトへ取り込んだかを覚える（#123-2）。押すたびに同じプロジェクトが増えないように。
export interface KV { getItem(k: string): string | null; setItem(k: string, v: string): void }
const KEY = 'gacha3-imported'

function read(store: KV): Record<string, number> {
  try { const v = JSON.parse(store.getItem(KEY) ?? '{}'); return v && typeof v === 'object' ? v : {} } catch { return {} }
}
export function importedProject(store: KV, userId: number): number | null {
  const v = read(store)[String(userId)]
  return typeof v === 'number' ? v : null
}
export function rememberImport(store: KV, userId: number, projectId: number) {
  try { store.setItem(KEY, JSON.stringify({ ...read(store), [String(userId)]: projectId })) } catch { /* 保存できない端末は覚えない */ }
}
