<script setup lang="ts" generic="T extends Record<string, any> = Record<string, any>">
import { computed, ref, watch } from 'vue'
import Pagination from './Pagination.vue'
import EmptyState from './EmptyState.vue'

export interface Column {
  key: string
  label: string
  sortable?: boolean
  width?: string
  align?: 'left' | 'center' | 'right'
  headerClass?: string
  cellClass?: string
}

const props = withDefaults(defineProps<{
  columns: Column[]
  data: T[]
  loading?: boolean
  emptyTitle?: string
  emptyDescription?: string
  emptyIcon?: string
  pageSize?: number
  rowKey?: string | ((item: T) => string | number)
  selectable?: boolean
}>(), {
  loading: false,
  emptyTitle: 'データがありません',
  emptyIcon: '📭',
  pageSize: 20,
  rowKey: 'id',
  selectable: false,
})

const emit = defineEmits<{
  'row-click': [item: T]
  'selection-change': [items: T[]]
}>()

// Sort
const sortKey = ref<string | null>(null)
const sortDir = ref<'asc' | 'desc'>('asc')

function toggleSort(key: string) {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === 'asc' ? 'desc' : 'asc'
  } else {
    sortKey.value = key
    sortDir.value = 'asc'
  }
}

const sortedData = computed(() => {
  if (!sortKey.value) return props.data
  const key = sortKey.value
  const dir = sortDir.value === 'asc' ? 1 : -1
  return [...props.data].sort((a, b) => {
    const va = a[key]
    const vb = b[key]
    if (va == null && vb == null) return 0
    if (va == null) return 1
    if (vb == null) return -1
    if (typeof va === 'string') return va.localeCompare(vb) * dir
    return ((va as number) - (vb as number)) * dir
  })
})

// Pagination
const currentPage = ref(1)
const totalPages = computed(() => Math.ceil(sortedData.value.length / props.pageSize))

watch([sortKey, sortDir], () => { currentPage.value = 1 })

const paginatedData = computed(() => {
  const start = (currentPage.value - 1) * props.pageSize
  return sortedData.value.slice(start, start + props.pageSize)
})

// Selection
const selectedKeys = ref<Set<string | number>>(new Set())

function getRowKey(item: T): string | number {
  if (typeof props.rowKey === 'function') return props.rowKey(item)
  return item[props.rowKey as string]
}

function toggleSelect(item: T) {
  const key = getRowKey(item)
  const next = new Set(selectedKeys.value)
  if (next.has(key)) {
    next.delete(key)
  } else {
    next.add(key)
  }
  selectedKeys.value = next
  emit('selection-change', props.data.filter(d => next.has(getRowKey(d))))
}

function toggleSelectAll() {
  if (selectedKeys.value.size === paginatedData.value.length) {
    selectedKeys.value = new Set()
  } else {
    selectedKeys.value = new Set(paginatedData.value.map(getRowKey))
  }
  emit('selection-change', props.data.filter(d => selectedKeys.value.has(getRowKey(d))))
}

const allSelected = computed(() =>
  paginatedData.value.length > 0 && selectedKeys.value.size === paginatedData.value.length
)

// Get cell value
function getCellValue(item: T, key: string): any {
  return item[key]
}
</script>

<template>
  <div>
    <!-- Loading -->
    <div v-if="loading" class="flex justify-center py-12">
      <div class="animate-spin w-8 h-8 rounded-full border-2 border-gray-300 border-t-primary-500" />
    </div>

    <!-- Empty -->
    <EmptyState
      v-else-if="data.length === 0"
      :title="emptyTitle"
      :description="emptyDescription"
      :icon="emptyIcon"
    />

    <!-- Table -->
    <div v-else>
      <div class="table-container">
        <table class="table">
          <thead>
            <tr>
              <th v-if="selectable" class="w-10 text-center">
                <input
                  type="checkbox"
                  :checked="allSelected"
                  @change="toggleSelectAll"
                  class="w-4 h-4 rounded border-gray-300 text-primary-600 focus:ring-primary-500"
                />
              </th>
              <th
                v-for="col in columns"
                :key="col.key"
                :class="[
                  col.headerClass,
                  col.sortable ? 'cursor-pointer select-none hover:text-gray-700 dark:hover:text-slate-200' : '',
                  col.align === 'center' ? 'text-center' : col.align === 'right' ? 'text-right' : '',
                ]"
                :style="col.width ? { width: col.width } : {}"
                @click="col.sortable && toggleSort(col.key)"
              >
                <span class="inline-flex items-center gap-1">
                  {{ col.label }}
                  <span v-if="col.sortable && sortKey === col.key" class="text-primary-500">
                    {{ sortDir === 'asc' ? '↑' : '↓' }}
                  </span>
                </span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in paginatedData"
              :key="getRowKey(item)"
              :class="{ 'cursor-pointer hover:bg-gray-50/50 dark:hover:bg-slate-700/30': !!$attrs['onRow-click'] }"
              @click="emit('row-click', item)"
            >
              <td v-if="selectable" class="text-center" @click.stop>
                <input
                  type="checkbox"
                  :checked="selectedKeys.has(getRowKey(item))"
                  @change="toggleSelect(item)"
                  class="w-4 h-4 rounded border-gray-300 text-primary-600 focus:ring-primary-500"
                />
              </td>
              <td
                v-for="col in columns"
                :key="col.key"
                :class="[
                  col.cellClass,
                  col.align === 'center' ? 'text-center' : col.align === 'right' ? 'text-right' : '',
                ]"
              >
                <slot :name="`cell-${col.key}`" :value="getCellValue(item, col.key)" :item="item" :column="col">
                  {{ getCellValue(item, col.key) }}
                </slot>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <Pagination
        :current-page="currentPage"
        :total-pages="totalPages"
        :total-items="data.length"
        :page-size="pageSize"
        @page-change="currentPage = $event"
      />
    </div>
  </div>
</template>
