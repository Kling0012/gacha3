// 配備の後に開いたままのタブ（利用者 2026-11-27 11:49 JST「User から出るプランなどのメニューを押しても機能しない」）。
// 配備は古い版の JS を残さないので、遅延読み込みのページ（プラン・設定など）へ移ると読み込みが失敗し、移動が黙って止まる。
// その失敗だけを見分けて、移動先を新しい版で読み直す。Vue に依存しない（tests から読む）。
const STALE = [
  /Failed to fetch dynamically imported module/i, // Chrome
  /error loading dynamically imported module/i, // Firefox
  /Importing a module script failed/i, // Safari
  /Expected a JavaScript(-or-Wasm)? module script/i, // 消えたファイルに HTML が返った時
  /Unable to preload CSS/i, // Vite の CSS の先読み
]

export function isStaleChunk(err: unknown): boolean {
  const m = err instanceof Error ? err.message : typeof err === 'string' ? err : ''
  return !!m && STALE.some((r) => r.test(m))
}

type Store = { getItem(k: string): string | null; setItem(k: string, v: string): void }
const KEY = 'gacha3-stale-reload'
/** 読み直してよいか。同じ移動先は 10 秒に 1 回だけ（新しい版でも読めない時に読み直しを繰り返さない） */
export function reloadOnce(store: Store, to: string, now: number): boolean {
  try {
    const last = JSON.parse(store.getItem(KEY) ?? 'null') as { to: string; at: number } | null
    if (last && last.to === to && now - last.at < 10_000) return false
    store.setItem(KEY, JSON.stringify({ to, at: now }))
  } catch { /* 保存できない時も 1 回は読み直す */ }
  return true
}
