// 個別の景品をまとめて足す（旧フロントの「チェックで選んでまとめて追加」を戻す）
export function toggle(sel: number[], id: number): number[] {
  return sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id]
}
// 1 件ずつ足し、失敗した物の名前を集める（途中で止めない）
export async function addEach<T extends { id: number; name: string }>(items: T[], add: (id: number) => Promise<unknown>): Promise<{ ok: number; failed: string[] }> {
  let ok = 0; const failed: string[] = []
  for (const it of items) { try { await add(it.id); ok++ } catch { failed.push(it.name) } }
  return { ok, failed }
}
