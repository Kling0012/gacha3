<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  variant?: 'primary' | 'success' | 'warning' | 'danger' | 'gray'
  size?: 'sm' | 'md'
  dot?: boolean
}>(), {
  variant: 'gray',
  size: 'md',
  dot: false,
})

const variantClass = computed(() => {
  const map: Record<string, string> = {
    primary: 'bg-primary-100 text-primary-700 dark:bg-primary-900/30 dark:text-primary-300',
    success: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-300',
    warning: 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300',
    danger: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300',
    gray: 'bg-gray-100 text-gray-600 dark:bg-slate-700 dark:text-slate-300',
  }
  return map[props.variant] || map.gray
})

const sizeClass = computed(() => {
  return props.size === 'sm' ? 'text-2xs px-1.5 py-px' : 'text-xs px-2 py-0.5'
})

const dotColor = computed(() => {
  const map: Record<string, string> = {
    primary: 'bg-primary-500',
    success: 'bg-green-500',
    warning: 'bg-amber-500',
    danger: 'bg-red-500',
    gray: 'bg-gray-400',
  }
  return map[props.variant] || map.gray
})
</script>

<template>
  <span
    class="inline-flex items-center gap-1 font-medium rounded-full"
    :class="[variantClass, sizeClass]"
  >
    <span v-if="dot" class="w-1.5 h-1.5 rounded-full" :class="dotColor" />
    <slot />
  </span>
</template>
