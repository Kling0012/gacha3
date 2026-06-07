<script setup lang="ts" generic="T">
import { computed, useAttrs } from 'vue'

interface Column {
  key: string
  label: string
  width?: string
  align?: 'left' | 'center' | 'right'
}

defineProps<{
  columns: Column[]
  data: T[]
  loading?: boolean
  emptyTitle?: string
  emptyDescription?: string
}>()

const emit = defineEmits<{
  (e: 'row-click', item: T): void
}>()

const attrs = useAttrs()
const isClickable = computed(() => Boolean(attrs.onRowClick))

function getAlignClass(align?: string) {
  switch (align) {
    case 'center': return 'text-center'
    case 'right': return 'text-right'
    default: return 'text-left'
  }
}
</script>

<template>
  <div class="table-container">
    <table class="table">
      <thead>
        <tr>
          <th
            v-for="col in columns"
            :key="col.key"
            :class="getAlignClass(col.align)"
            :style="col.width ? { width: col.width } : {}"
          >
            {{ col.label }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="loading">
          <td :colspan="columns.length" class="py-12">
            <div class="flex justify-center">
              <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600"></div>
            </div>
          </td>
        </tr>
        <tr v-else-if="data.length === 0">
          <td :colspan="columns.length" class="py-12 text-center">
            <p class="text-sm text-slate-500 dark:text-slate-400">{{ emptyTitle || 'データがありません' }}</p>
            <p v-if="emptyDescription" class="mt-1 text-xs text-slate-400 dark:text-slate-500">{{ emptyDescription }}</p>
          </td>
        </tr>
        <tr
          v-else
          v-for="(item, index) in data"
          :key="index"
          @click="emit('row-click', item)"
          :class="isClickable ? 'cursor-pointer' : ''"
        >
          <slot :item="item" :index="index" />
        </tr>
      </tbody>
    </table>
  </div>
</template>
