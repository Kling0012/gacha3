<script setup lang="ts">
defineProps<{
  name: string
  color?: string
}>()
</script>

<template>
  <span
    class="inline-flex items-center px-2.5 py-0.5 text-xs font-semibold rounded-full"
    :style="{
      backgroundColor: color ? color + '20' : '#e2e8f0',
      color: color ? color : '#475569',
      border: color ? `1px solid ${color}40` : '1px solid #e2e8f0'
    }"
  >
    {{ name }}
  </span>
</template>
