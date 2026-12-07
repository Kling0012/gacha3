// 受け取りページの案内の文（#380）。配信者本人のプレビューで、広告の枠が見えている時だけ。参加者の画面では何も読みに行かない。
import { computed, ref, watchEffect } from 'vue'
import { paid, type MyPlan } from '../api/paid.ts'
import { adsEnabled } from '../domain/ads.ts'
import { adsHint, markPreview, ownPreview } from '../domain/planHint.ts'
import { features } from '../store/features.ts'
import { user } from '../store/session.ts'

// 配信者の画面の受け取りページを開くリンクで呼ぶ。
// shortcut: 中クリックや長押しの「新しいタブで開く」は拾わず案内が出ないだけ。持ち主を返す API ができたら印はやめる
export const openPreview = (dlUrl: string | null | undefined) => markPreview(dlUrl, user.value?.id, localStorage)

export function useAdsHint(path: () => string, pageAds: () => boolean) {
  const on = adsEnabled({ VITE_AD_CLIENT: import.meta.env.VITE_AD_CLIENT as string | undefined, VITE_API: import.meta.env.VITE_API as string | undefined })
  const plan = ref<MyPlan | null>(null)
  const own = computed(() => on && features.value.billing && ownPreview(user.value?.id, path(), localStorage))
  watchEffect(() => {
    plan.value = null
    if (own.value) paid.plan().then((p) => { plan.value = p }).catch(() => {})
  })
  return computed(() => (own.value ? adsHint(features.value.billing, on, plan.value, pageAds()) : null))
}
