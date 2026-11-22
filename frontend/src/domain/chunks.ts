// 分割アップロード（Cloudflare の 1 回 100MB の上限を越えるため、旧フロントの files.ts と同じ形）。
// サーバーのセッション（chunk_size・total_chunks・received）から、送る残りと各かけらの範囲を出す
export type Session = { upload_id: string; chunk_size: number; total_chunks: number; received: number[] }
export function chunkPlan(size: number, s: Session): { index: number; start: number; end: number }[] {
  const got = new Set(s.received)
  const out = []
  for (let i = 0; i < s.total_chunks; i++) {
    if (got.has(i)) continue
    const start = i * s.chunk_size
    out.push({ index: i, start, end: Math.min(size, start + s.chunk_size) })
  }
  return out
}
// 通信の失敗・5xx・429 だけやり直す（4xx は要求そのものが違う）
export const retryable = (status: number) => status === 0 || status >= 500 || status === 429
