<script setup lang="ts">
// 動的な状態メッセージ用の永続ライブリージョン。
// v-if や display: none でアクセシビリティツリーから外さず、空のときは高さと余白だけ畳む。
withDefaults(defineProps<{
  as?: 'div' | 'p' | 'span' | 'section'
  mode?: 'status' | 'polite'
}>(), {
  as: 'div',
  mode: 'status',
})
</script>

<template>
  <component
    :is="as"
    class="live-status"
    :role="mode === 'status' ? 'status' : undefined"
    :aria-live="mode === 'polite' ? 'polite' : undefined"
    aria-atomic="true"
  ><slot /></component>
</template>

<style scoped>
.live-status:empty {
  display: block;
  position: absolute;
  width: 1px;
  height: 1px;
  min-width: 0;
  min-height: 0;
  margin: 0;
  padding: 0;
  border: 0;
  background: transparent;
  overflow: hidden;
  clip-path: inset(50%);
  pointer-events: none;
}
</style>
