<script setup lang="ts">
// 広告の置き場だけ（デモでは中身なし）。リスナーの受け取りページにだけ置く。
defineProps<{ name: 'list' | 'end' | 'wait' | 'empty'; n?: number }>()
</script>

<template>
  <aside class="ad" :aria-label="n ? `広告 ${n}` : '広告'" :data-ad-slot="name">広告</aside>
</template>
