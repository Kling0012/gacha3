// サーバーの API の口（docs/spec-p0.md「フロントエンドが使う API の一覧」）。
// デモは mock.ts（ブラウザの中の偽サーバー）を、最初に呼ばれた時に読み込む（最初の画面の JS を軽くするため）。
// 本物にするときは types.ts の Api を fetch で実装して、ここで import する物を差し替える。
import type { Api } from './types.ts'
export * from './types.ts'

let impl: Api | null = null
let loading: Promise<Api> | null = null
export const apiReady = () => (loading ??= import('./mock.ts').then((m) => (impl = m.api)))

// 同期で返す 2 つ（tagColors・openedAt）は、読み込み前なら空を返す（呼ぶ画面は先に非同期の呼び出しを済ませている）。
const SYNC = new Set<keyof Api>(['tagColors', 'openedAt'])
export const api = new Proxy({} as Api, {
  get(_t, key: keyof Api) {
    if (SYNC.has(key)) return (...a: unknown[]) => (impl ? (impl[key] as (...x: unknown[]) => unknown)(...a) : key === 'tagColors' ? {} : null)
    return (...a: unknown[]) => apiReady().then((x) => (x[key] as (...y: unknown[]) => unknown)(...a))
  },
})
