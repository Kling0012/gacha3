<script setup lang="ts">
// 広告の置き場（余白だけ: 読み込み中・空のとき・一覧の後ろ）。受け取り一覧の途中には入れない（利用者 2026-11-21）。
import { adsEnabled } from '../domain/ads.ts'

defineProps<{ name: 'end' | 'wait' | 'empty' }>()
const on = adsEnabled({ VITE_AD_CLIENT: import.meta.env.VITE_AD_CLIENT as string | undefined, VITE_API: import.meta.env.VITE_API as string | undefined })
</script>

<template>
  <aside v-if="on" class="ad" aria-label="広告" :data-ad-slot="name">広告</aside>
</template>
