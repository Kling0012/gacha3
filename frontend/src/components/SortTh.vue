<script setup lang="ts">
// 並べ替えられる列の見出し（D15）。押すたびに向きが変わる。
import { computed } from 'vue'
import { ariaSort, nextSort, parseSort, type Dir } from '../domain/sort.ts'
const props = defineProps<{ k: string; label: string; first?: Dir; right?: boolean }>()
const model = defineModel<string>({ required: true })
const state = computed(() => ariaSort(model.value, props.k))
const arrow = computed(() => (state.value === 'none' ? '' : parseSort(model.value)[1] === 'asc' ? '▲' : '▼'))
</script>

<template>
  <th scope="col" :class="{ r: right }" :aria-sort="state">
    <button class="sortbtn" type="button" @click="model = nextSort(model, k, first ?? 'asc')">{{ label }}<span class="arr" aria-hidden="true">{{ arrow || '▾' }}</span></button>
  </th>
</template>

<style scoped>
.sortbtn { display: inline-flex; align-items: center; gap: 4px; padding: 0; border: 0; background: none; color: inherit; font: inherit; font-weight: inherit; cursor: pointer; }
.sortbtn:focus-visible { outline: 3px solid var(--color-ring); outline-offset: 2px; }
.arr { font-size: 10px; opacity: .55; }
th[aria-sort="ascending"] .arr, th[aria-sort="descending"] .arr { opacity: 1; }
</style>
