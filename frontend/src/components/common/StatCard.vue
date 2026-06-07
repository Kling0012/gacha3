<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  label: string
  value: string | number
  icon?: string
  variant?: 'primary' | 'success' | 'warning' | 'danger' | 'accent' | 'default'
  trend?: { value: number; label: string }
}>()

const variantClasses = computed(() => {
  switch (props.variant) {
    case 'primary':
      return 'bg-indigo-50 border-indigo-200 dark:bg-indigo-900/20 dark:border-indigo-800'
    case 'success':
      return 'bg-emerald-50 border-emerald-200 dark:bg-emerald-900/20 dark:border-emerald-800'
    case 'warning':
      return 'bg-amber-50 border-amber-200 dark:bg-amber-900/20 dark:border-amber-800'
    case 'accent':
      return 'bg-orange-50 border-orange-200 dark:bg-orange-900/20 dark:border-orange-800'
    case 'danger':
      return 'bg-red-50 border-red-200 dark:bg-red-900/20 dark:border-red-800'
    default:
      return 'bg-white border-slate-200 dark:bg-slate-800 dark:border-slate-700'
  }
})

const iconClasses = computed(() => {
  switch (props.variant) {
    case 'primary':
      return 'text-indigo-600 bg-indigo-100 dark:text-indigo-400 dark:bg-indigo-900/30'
    case 'success':
      return 'text-emerald-600 bg-emerald-100 dark:text-emerald-400 dark:bg-emerald-900/30'
    case 'warning':
      return 'text-amber-600 bg-amber-100 dark:text-amber-400 dark:bg-amber-900/30'
    case 'accent':
      return 'text-orange-600 bg-orange-100 dark:text-orange-400 dark:bg-orange-900/30'
    case 'danger':
      return 'text-red-600 bg-red-100 dark:text-red-400 dark:bg-red-900/30'
    default:
      return 'text-slate-600 bg-slate-100 dark:text-slate-400 dark:bg-slate-700'
  }
})
</script>

<template>
  <div class="rounded-xl border p-5 transition-all duration-200 hover:shadow-md" :class="variantClasses">
    <div class="flex items-start justify-between">
      <div>
        <p class="text-sm font-medium text-slate-500 dark:text-slate-400">{{ label }}</p>
        <p class="mt-2 text-3xl font-bold text-slate-900 dark:text-slate-100">{{ value }}</p>
        <div v-if="$slots.trend" class="mt-2">
          <slot name="trend" />
        </div>
        <div v-else-if="trend" class="mt-2 flex items-center gap-1">
          <span
            :class="trend.value >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600 dark:text-red-400'"
            class="text-xs font-medium"
          >
            {{ trend.value >= 0 ? '↑' : '↓' }} {{ Math.abs(trend.value) }}%
          </span>
          <span class="text-xs text-slate-400 dark:text-slate-500">{{ trend.label }}</span>
        </div>
      </div>
      <div
        v-if="icon"
        class="flex h-10 w-10 items-center justify-center rounded-lg text-lg"
        :class="iconClasses"
      >
        {{ icon }}
      </div>
    </div>
  </div>
</template>
