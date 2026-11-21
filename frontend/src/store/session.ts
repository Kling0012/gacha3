import { ref } from 'vue'
import { api, type AuthUser } from '../api/index.ts'

export const user = ref<AuthUser | null>(null)
export const registrationOpen = ref(true)
// ログイン状態が分かるまで false（分かる前に未ログインの画面を出さない）
export const sessionReady = ref(false)
void api.me().then((u) => (user.value = u)).catch(() => {}).finally(() => (sessionReady.value = true))
void api.registration().then((r) => (registrationOpen.value = r.open))
