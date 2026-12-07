// 設置で使える機能（GET /api/features）。読めない・見せる用の版（pon のホーム）は全部 false＝今と同じ画面。
import { ref } from 'vue'
import { paid, type Features } from '../api/paid.ts'
import { isSite } from '../site/flag.ts'

export const OFF: Features = { billing: false, checkout: false, passkey: false, oauth: { google: false, discord: false, x: false }, x_login_paused: false, invite_code_max_uses: 20, tokushoho: false }
export const features = ref<Features>(OFF)
export const featuresLoaded: Promise<void> = !isSite && import.meta.env.VITE_API !== 'mock' ? paid.features().then((f) => { features.value = f }).catch(() => {}) : Promise.resolve()
