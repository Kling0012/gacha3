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
  'page-change': [page: number]
}>()

const pages = computed(() => {
  const total = props.totalPages
  const current = props.currentPage
  const max = props.maxVisible

  if (total <= max) {
    return Array.from({ length: total }, (_, i) => i + 1)
  }

  const half = Math.floor(max / 2)
  let start = Math.max(1, current - half)
  const end = Math.min(total, start + max - 1)

  if (end - start + 1 < max) {
    start = Math.max(1, end - max + 1)
  }

  return Array.from({ length: end - start + 1 }, (_, i) => start + i)
})

const showingRange = computed(() => {
  if (!props.totalItems) return null
  const from = (props.currentPage - 1) * props.pageSize + 1
  const to = Math.min(props.currentPage * props.pageSize, props.totalItems)
  return { from, to }
})

function goTo(page: number) {
  if (page < 1 || page > props.totalPages || page === props.currentPage) return
  emit('page-change', page)
}
</script>

<template>
  <div v-if="totalPages > 1" class="flex items-center justify-between gap-4 pt-4">
    <p v-if="showingRange && totalItems" class="text-sm text-gray-500 dark:text-slate-400">
      {{ showingRange.from }}–{{ showingRange.to }} / {{ totalItems }}件
    </p>
    <div v-else />

    <nav class="flex items-center gap-1" aria-label="ページネーション">
      <button
        @click="goTo(currentPage - 1)"
        :disabled="currentPage <= 1"
        class="inline-flex items-center justify-center w-8 h-8 rounded-lg text-sm text-gray-600 dark:text-slate-400 hover:bg-gray-100 dark:hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
        aria-label="前のページ"
      >
        ‹
      </button>

      <button
        v-if="pages[0] > 1"
        @click="goTo(1)"
        class="inline-flex items-center justify-center w-8 h-8 rounded-lg text-sm text-gray-600 dark:text-slate-400 hover:bg-gray-100 dark:hover:bg-slate-700 transition-colors"
      >
        1
      </button>
      <span v-if="pages[0] > 2" class="w-8 text-center text-gray-400 dark:text-slate-500 text-xs">…</span>

      <button
        v-for="page in pages"
        :key="page"
        @click="goTo(page)"
        :class="[
          'inline-flex items-center justify-center w-8 h-8 rounded-lg text-sm font-medium transition-colors',
          page === currentPage
            ? 'bg-primary-600 text-white shadow-sm'
            : 'text-gray-600 dark:text-slate-400 hover:bg-gray-100 dark:hover:bg-slate-700',
        ]"
        :aria-current="page === currentPage ? 'page' : undefined"
      >
        {{ page }}
      </button>

      <span v-if="pages[pages.length - 1] < totalPages - 1" class="w-8 text-center text-gray-400 dark:text-slate-500 text-xs">…</span>
      <button
        v-if="pages[pages.length - 1] < totalPages"
        @click="goTo(totalPages)"
        class="inline-flex items-center justify-center w-8 h-8 rounded-lg text-sm text-gray-600 dark:text-slate-400 hover:bg-gray-100 dark:hover:bg-slate-700 transition-colors"
      >
        {{ totalPages }}
      </button>

      <button
        @click="goTo(currentPage + 1)"
        :disabled="currentPage >= totalPages"
        class="inline-flex items-center justify-center w-8 h-8 rounded-lg text-sm text-gray-600 dark:text-slate-400 hover:bg-gray-100 dark:hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
        aria-label="次のページ"
      >
        ›
      </button>
    </nav>
  </div>
</template>
