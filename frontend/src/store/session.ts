import { ref } from 'vue'
import { api, type AuthUser } from '../api/index.ts'
import { isSite } from '../site/flag.ts'

export const user = ref<AuthUser | null>(null)
export const registrationOpen = ref(true)
// ログイン状態が分かるまで false（分かる前に未ログインの画面を出さない）
export const sessionReady = ref(false)
// 見せる用の版（pon）はサーバーが無いので呼ばない（未ログインとして出す）
// ホーム（/）の振り分けが待つ。失敗しても解決する（未ログインとして扱う）
export let sessionLoaded: Promise<void> = Promise.resolve()
if (isSite) sessionReady.value = true
else {
  sessionLoaded = api.me().then((u) => { user.value = u }).catch(() => {}).finally(() => (sessionReady.value = true))
  void api.registration().then((r) => (registrationOpen.value = r.open))
}
