// 認証切れの扱い（2026-11-26 利用者「認証が切れた時に不便」）。Vue に依存しない（tests から読む）。
// アクセスの cookie は 1 時間で消え、リフレッシュの cookie（7 日）で取り戻せる。
// 資格情報を送る口（ログイン・登録・パスキーのログイン・外部ログイン）とリフレッシュ自身の 401 は入力の誤りなどなので、取り戻さない。
const CREDENTIAL = /^\/api\/auth\/(refresh|login|register|logout|registration|forgot-password|reset-password|invite\/|passkey\/login\/|oauth\/)/
export const renewable = (path: string) => !CREDENTIAL.test(path)
// 取り戻せなかった 401 で、画面にログインを促すか。/api/auth/me の 401 は「ログインしていない」の確認なので促さない
export const promptable = (path: string) => renewable(path) && !/^\/api\/auth\/me($|\?)/.test(path)
// ログインのページ（ログインの後に元の画面へ戻る）
export const loginTo = (fullPath: string) => ({ path: '/login', query: { next: fullPath } })
