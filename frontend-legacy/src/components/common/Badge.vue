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

const variantClasses = computed(() => {
  const map = {
    primary: 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-300',
    success: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300',
    warning: 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300',
    danger: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300',
    gray: 'bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-300',
  }
  return map[props.variant]
})

const sizeClasses = computed(() => props.size === 'sm' ? 'px-1.5 py-px text-2xs' : 'px-2.5 py-0.5 text-xs')

const dotClasses = computed(() => {
  const map = {
    primary: 'bg-indigo-500',
    success: 'bg-emerald-500',
    warning: 'bg-amber-500',
    danger: 'bg-red-500',
    gray: 'bg-slate-400',
  }
  return map[props.variant]
})
</script>

<template>
  <span
    class="inline-flex items-center gap-1 font-semibold rounded-full"
    :class="[variantClasses, sizeClasses]"
  >
    <span v-if="dot" class="w-1.5 h-1.5 rounded-full" :class="dotClasses" />
    <slot />
  </span>
</template>
