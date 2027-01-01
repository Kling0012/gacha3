// サーバーの API の口（docs/spec-p0.md「フロントエンドが使う API の一覧」）。
// 本物は http.ts（同じオリジンの /api）。VITE_API=mock でビルドすると mock.ts（ブラウザの中の偽サーバー、サーバー無しのデモ用）。
// どちらも最初に呼ばれた時に読み込む（最初の画面の JS を軽くするため）。
import type { Api } from './types.ts'
export * from './types.ts'

let impl: Api | null = null
let loading: Promise<Api> | null = null
export const apiReady = () => (loading ??= (import.meta.env.VITE_API === 'mock' ? import('./mock.ts').then((m) => m.api) : import('./http.ts').then((m) => m.http)).then((a) => (impl = a)))

// 同期で返す 4 つ（tagColors・openedAt・mediaUrl・captionUrl）は、読み込み前なら空を返す（呼ぶ画面は先に非同期の呼び出しを済ませている）。
const SYNC = new Set<keyof Api>(['tagColors', 'openedAt', 'mediaUrl', 'captionUrl'])
export const api = new Proxy({} as Api, {
  get(_t, key: keyof Api) {
    if (SYNC.has(key)) return (...a: unknown[]) => (impl ? (impl[key] as (...x: unknown[]) => unknown)(...a) : key === 'tagColors' ? {} : null)
    return (...a: unknown[]) => apiReady().then((x) => (x[key] as (...y: unknown[]) => unknown)(...a))
  },
})
