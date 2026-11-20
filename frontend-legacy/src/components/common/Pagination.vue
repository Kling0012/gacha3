<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  currentPage: number
  totalPages: number
  totalItems?: number
  pageSize?: number
  maxVisible?: number
}>(), {
  pageSize: 10,
  maxVisible: 5,
})

const emit = defineEmits<{
  (e: 'page-change', page: number): void
  (e: 'update:page', page: number): void
}>()

const pages = computed(() => {
  const result: (number | string)[] = []
  const maxVisible = Math.max(3, props.maxVisible)

  if (props.totalPages <= maxVisible) {
    for (let i = 1; i <= props.totalPages; i++) {
      result.push(i)
    }
  } else {
    result.push(1)

    let start = Math.max(2, props.currentPage - 1)
    let end = Math.min(props.totalPages - 1, props.currentPage + 1)

    if (props.currentPage <= 2) {
      end = Math.min(props.totalPages - 1, maxVisible - 1)
    }
    if (props.currentPage >= props.totalPages - 1) {
      start = Math.max(2, props.totalPages - (maxVisible - 2))
    }

    if (start > 2) result.push('...')
    for (let i = start; i <= end; i++) {
      result.push(i)
    }
    if (end < props.totalPages - 1) result.push('...')

    result.push(props.totalPages)
  }

  return result
})

const showingRange = computed(() => {
  if (!props.totalItems || props.totalItems <= 0) return null
  const from = (props.currentPage - 1) * props.pageSize + 1
  const to = Math.min(props.currentPage * props.pageSize, props.totalItems)
  return { from, to }
})

function goToPage(page: number) {
  if (page >= 1 && page <= props.totalPages && page !== props.currentPage) {
    emit('page-change', page)
    emit('update:page', page)
  }
}
</script>

<template>
  <div v-if="totalPages > 1" class="flex items-center justify-between">
    <p class="text-sm text-slate-500 dark:text-slate-400">
      <template v-if="showingRange">
        全 {{ totalItems }} 件中 {{ showingRange.from }} - {{ showingRange.to }} 件
      </template>
      <template v-else>
        全 {{ totalItems || 0 }} 件
      </template>
    </p>
    <nav class="flex items-center gap-1" aria-label="ページネーション">
      <button
        @click="goToPage(currentPage - 1)"
        :disabled="currentPage === 1"
        class="p-2 rounded-lg text-slate-500 hover:bg-slate-100 disabled:opacity-30 disabled:cursor-not-allowed transition-colors dark:text-slate-400 dark:hover:bg-slate-700"
        aria-label="前のページ"
      >
        <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M15.75 19.5L8.25 12l7.5-7.5" />
        </svg>
      </button>

      <button
        v-for="page in pages"
        :key="page"
        @click="typeof page === 'number' ? goToPage(page) : null"
        :disabled="typeof page !== 'number'"
        :class="[
          'min-w-[2rem] h-8 px-2 rounded-lg text-sm font-medium transition-colors',
          page === currentPage
            ? 'bg-indigo-600 text-white'
            : typeof page === 'number'
              ? 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-700'
              : 'text-slate-400 cursor-default'
        ]"
        :aria-current="page === currentPage ? 'page' : undefined"
      >
        {{ page }}
      </button>

      <button
        @click="goToPage(currentPage + 1)"
        :disabled="currentPage === totalPages"
        class="p-2 rounded-lg text-slate-500 hover:bg-slate-100 disabled:opacity-30 disabled:cursor-not-allowed transition-colors dark:text-slate-400 dark:hover:bg-slate-700"
        aria-label="次のページ"
      >
        <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5" />
        </svg>
      </button>
    </nav>
  </div>
</template>
