// fetch の共通の口（http.ts・paid.ts）。401 はリフレッシュで取り戻してやり直し、取り戻せなければ authLost を進める（App がログインを促す）。
import { ref } from 'vue'
import { promptable, renewable } from '../domain/auth.ts'

let refreshing: Promise<boolean> | null = null
function refresh(): Promise<boolean> {
  refreshing ??= fetch('/api/auth/refresh', { method: 'POST', credentials: 'same-origin' }).then((r) => r.ok).catch(() => false).finally(() => { refreshing = null })
  return refreshing
}

export const authLost = ref(0)

export async function authFetch(path: string, init: RequestInit): Promise<Response> {
  let r = await fetch(path, init)
  if (r.status !== 401 || !renewable(path)) return r
  if (await refresh()) r = await fetch(path, init)
  if (r.status === 401 && promptable(path)) authLost.value++
  return r
}
