<script setup lang="ts">
// 読み込み中スケルトン用の共通部品。汎用要素に禁止された aria-label を置かず、
// aria-busy="true" と視覚的に隠したテキストで読み込み状態を読み上げ可能にする。
withDefaults(defineProps<{
  as?: 'div' | 'span'
  label?: string
}>(), {
  as: 'div',
  label: '読み込み中',
})
</script>

<template>
  <component :is="as" aria-busy="true"><span class="sr-only">{{ label }}</span><slot /></component>
</template>
