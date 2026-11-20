<script setup lang="ts">
defineProps<{
  size?: 'sm' | 'md' | 'lg'
  label?: string
}>()

const sizeClasses = {
  sm: 'w-4 h-4 border-2',
  md: 'w-6 h-6 border-2',
  lg: 'w-10 h-10 border-[3px]',
}
</script>

<template>
  <div class="flex flex-col items-center justify-center gap-3">
    <div
      class="animate-spin rounded-full border-slate-300 border-t-indigo-600"
      :class="sizeClasses[size || 'md']"
    />
    <span v-if="label" class="text-sm text-slate-500 dark:text-slate-400">{{ label }}</span>
  </div>
</template>
