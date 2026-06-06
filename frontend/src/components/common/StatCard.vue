<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  label: string
  value: string | number
  icon?: string
  trend?: 'up' | 'down' | 'neutral'
  trendValue?: string
  variant?: 'default' | 'primary' | 'accent' | 'success' | 'danger'
  loading?: boolean
}>(), {
  variant: 'default',
  loading: false,
})

const variantClass = computed(() => {
  const map: Record<string, string> = {
    default: 'bg-white border-gray-200 dark:bg-slate-800 dark:border-slate-700',
    primary: 'bg-primary-50 border-primary-200 dark:bg-primary-900/20 dark:border-primary-800',
    accent: 'bg-amber-50 border-amber-200 dark:bg-amber-900/20 dark:border-amber-800',
    success: 'bg-green-50 border-green-200 dark:bg-green-900/20 dark:border-green-800',
    danger: 'bg-red-50 border-red-200 dark:bg-red-900/20 dark:border-red-800',
  }
  return map[props.variant] || map.default
})

const iconBgClass = computed(() => {
  const map: Record<string, string> = {
    default: 'bg-gray-100 dark:bg-slate-700',
    primary: 'bg-primary-100 dark:bg-primary-800/50',
    accent: 'bg-amber-100 dark:bg-amber-800/50',
    success: 'bg-green-100 dark:bg-green-800/50',
    danger: 'bg-red-100 dark:bg-red-800/50',
  }
  return map[props.variant] || map.default
})

const trendClass = computed(() => {
  if (props.trend === 'up') return 'text-green-600 dark:text-green-400'
  if (props.trend === 'down') return 'text-red-600 dark:text-red-400'
  return 'text-gray-500 dark:text-slate-400'
})
</script>

<template>
  <div
    class="rounded-xl border p-4 transition-shadow duration-200 hover:shadow-card-hover"
    :class="variantClass"
  >
    <div class="flex items-start justify-between">
      <div class="flex-1 min-w-0">
        <p class="text-sm font-medium text-gray-500 dark:text-slate-400 truncate">
          {{ label }}
        </p>
        <div class="mt-1 flex items-baseline gap-2">
          <p v-if="!loading" class="text-2xl font-bold text-gray-900 dark:text-slate-100 tabular-nums">
            {{ value }}
          </p>
          <div v-else class="h-8 w-16 bg-gray-200 dark:bg-slate-700 rounded animate-pulse" />
          <span v-if="trend && trendValue && !loading" class="text-xs font-medium" :class="trendClass">
            {{ trend === 'up' ? '↑' : trend === 'down' ? '↓' : '→' }} {{ trendValue }}
          </span>
        </div>
      </div>
      <div
        v-if="icon"
        class="flex-shrink-0 w-10 h-10 rounded-lg flex items-center justify-center text-lg"
        :class="iconBgClass"
      >
        {{ icon }}
      </div>
    </div>
  </div>
</template>
