<script setup lang="ts">
// ホームの画面の見本 1 枚を、縦横の比を保ったまま「幅いっぱい」か「高さ maxH」の小さい方に収める。
// 横長の画面の 1 画面に節が収まるよう、高さは画面の高さから決める（maxH は CSS の長さ）
import HomeImg from './HomeImg.vue'
// maxW は画面の幅から決めた上限（枠が絵の幅に合わせて縮むので、親の幅の % は使えない）
const props = defineProps<{ name: string; w: number; h: number; alt: string; maxH: string; maxW?: string; fitH?: string; up?: number; sizes: string; eager?: boolean }>()
const ratio = (props.w / props.h).toFixed(4)
// fitH: 高さを決めて幅を出す（横に並べる 2 枚の高さをそろえる）。無いときは幅いっぱいか高さ maxH の小さい方。up は見本の大きさの何倍まで広げてよいか
const width = props.fitH ? `min(${props.maxW ?? '100%'}, calc(${props.fitH} * ${ratio}))` : `min(${props.maxW ?? '100%'}, ${Math.round(props.w * (props.up ?? 1))}px, calc(${props.maxH} * ${ratio}))`
</script>

<template>
  <div class="hm-shot" :style="{ width, aspectRatio: `${w} / ${h}` }">
    <HomeImg :name="name" :w="w" :h="h" :alt="alt" :sizes="sizes" :eager="eager" />
    <slot />
  </div>
</template>

<style scoped>
.hm-shot { position: relative; overflow: hidden; container-type: inline-size; }
</style>
