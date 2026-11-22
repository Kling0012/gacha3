<script setup lang="ts">
// 画面の見本 1 枚。明暗の 2 枚を端末の色の設定で出し分ける
import { shotSrc, type Shot } from '../../domain/guide.ts'
defineProps<{ shot: Shot }>()
</script>

<template>
  <figure class="shot" :class="{ phone: shot.w < 600 }">
    <picture>
      <source :srcset="shotSrc(shot.key, 'dark')" media="(prefers-color-scheme: dark)" />
      <img :src="shotSrc(shot.key, 'light')" :alt="shot.alt" :width="shot.w" :height="shot.h" loading="lazy" decoding="async" />
    </picture>
    <figcaption class="small muted">{{ shot.caption }}</figcaption>
  </figure>
</template>

<style scoped>
.shot { margin: 0; display: grid; gap: var(--space-2); }
img { display: block; width: 100%; height: auto; border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-card); }
.phone { max-width: 260px; justify-self: center; }
</style>
