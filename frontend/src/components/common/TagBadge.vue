<script setup lang="ts">
defineProps<{
  name: string
  color: string
}>()
</script>

<template>
  <span
    class="inline-flex items-center gap-1 px-2.5 py-0.5 text-xs font-medium rounded-full text-white"
    :style="{ backgroundColor: color }"
  >
    <slot />
    {{ name }}
  </span>
</template>
