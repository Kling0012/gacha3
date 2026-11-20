import { ref } from 'vue'
import { api, type AuthUser } from '../api/index.ts'

export const user = ref<AuthUser | null>(null)
export const registrationOpen = ref(true)
void api.me().then((u) => (user.value = u))
void api.registration().then((r) => (registrationOpen.value = r.open))
