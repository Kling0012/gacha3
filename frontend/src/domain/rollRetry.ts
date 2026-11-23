// 回す画面の 503（#222）。サーバーが混んでいるときは Retry-After だけ待って、1 回だけ自動で押し直す。
// 押し直しも 503 なら今のエラーを出す。503 以外と、200 が返った後は押し直さない（同じ引きを 2 回送らない）。
// ApiError に依存しない（status を持つ Error なら何でも）。

export const BUSY_TEXT = '混んでいるので待っています'
export const DEFAULT_WAIT_SEC = 5

type Failed = { status?: unknown; retryAfter?: unknown }

/** Retry-After の値（秒数）。読めなければ null。日付の形には対応しない（既定の秒数で待つ） */
export function retryAfterOf(header: string | null): number | null {
  if (header == null || !/^\s*\d+\s*$/.test(header)) return null
  return Number(header)
}

/** この失敗が「待って押し直す」相手か。相手なら待つ秒数、違ければ null */
export function retrySeconds(e: unknown): number | null {
  if (!e || typeof e !== 'object' || (e as Failed).status !== 503) return null
  const sec = (e as Failed).retryAfter
  return typeof sec === 'number' && sec >= 0 ? sec : DEFAULT_WAIT_SEC
}

/**
 * send を 1 回送る。503 なら wait(秒) を待ってから、もう 1 回だけ送る。
 * waiting(true) は待ち始めに、waiting(false) は送り直しが終わったとき（成功でも失敗でも）に呼ぶ。
 */
export async function withBusyRetry<T>(send: () => Promise<T>, o: { wait: (sec: number) => Promise<void>; waiting?: (on: boolean) => void }): Promise<T> {
  try {
    return await send()
  } catch (e) {
    const sec = retrySeconds(e)
    if (sec == null) throw e
    o.waiting?.(true)
    try {
      await o.wait(sec)
      return await send()
    } finally {
      o.waiting?.(false)
    }
  }
}
