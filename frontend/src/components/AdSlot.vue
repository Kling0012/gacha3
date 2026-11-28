<script setup lang="ts">
// 広告の置き場（余白だけ: 読み込み中・空のとき・一覧の後ろ）。受け取り一覧の途中には入れない（利用者 2026-11-21）。
// variant は受け取りページの置き場（mock の adSlot）: rect は PC の左の列、banner は本文の後ろ。
import { adsEnabled } from '../domain/ads.ts'

// off: 配信者のプランで広告を出さない受け取りページ（2026-11-24 有料化、公開 API の ads が false）
defineProps<{ name: 'end' | 'wait' | 'empty' | 'rect' | 'banner'; off?: boolean; variant?: 'rect' | 'banner' }>()
const on = adsEnabled({ VITE_AD_CLIENT: import.meta.env.VITE_AD_CLIENT as string | undefined, VITE_API: import.meta.env.VITE_API as string | undefined })
</script>

<template>
  <aside v-if="on && !off" class="ad-slot" :class="variant ? `ad-${variant}` : undefined" aria-label="広告" :data-ad-slot="name">
    <span class="ad-lbl xs">広告</span>
    <div class="ad-box" aria-hidden="true"><span v-if="variant" class="xs muted num">{{ variant === 'rect' ? '300 × 250' : '320 × 100' }}</span></div>
  </aside>
</template>
