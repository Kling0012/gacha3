<script setup lang="ts">
// ホームの画面の見本 1 枚。avif（2 つの幅）と webp、明暗を端末の設定で出し分ける。画像は scripts/home-shots.mjs が撮る
const props = defineProps<{ name: string; w: number; h: number; alt: string; sizes: string; eager?: boolean }>()
const base = import.meta.env.BASE_URL ?? '/'
const src = (theme: string, w?: number) => `${base}img/home/${props.name}-${theme}${w ? `-${w}.avif` : '.webp'}`
const avif = (theme: string) => `${src(theme, props.w)} ${props.w}w, ${src(theme, props.w * 2)} ${props.w * 2}w`
</script>

<template>
  <picture>
    <source type="image/avif" media="(prefers-color-scheme: dark)" :srcset="avif('dark')" :sizes="sizes" />
    <source type="image/avif" :srcset="avif('light')" :sizes="sizes" />
    <source type="image/webp" media="(prefers-color-scheme: dark)" :srcset="src('dark')" />
    <img :src="src('light')" :alt="alt" :width="w" :height="h" :loading="eager ? 'eager' : 'lazy'" :fetchpriority="eager ? 'high' : 'auto'" decoding="async" />
  </picture>
</template>

<style scoped>
picture, img { display: block; width: 100%; height: 100%; object-fit: cover; }
</style>
