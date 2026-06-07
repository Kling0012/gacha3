<script setup lang="ts">
defineProps<{
  title: string
  description?: string
  actionLabel?: string
}>()

const emit = defineEmits<{
  (e: 'action'): void
}>()
</script>

<template>
  <div class="flex flex-col items-center justify-center py-16 px-4 text-center">
    <div class="mb-4 rounded-full bg-slate-100 p-4 dark:bg-slate-800">
      <svg class="h-8 w-8 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.5">
        <path stroke-linecap="round" stroke-linejoin="round" d="M20.25 7.5l-.625 10.632a2.25 2.25 0 01-2.247 2.118H6.622a2.25 2.25 0 01-2.247-2.118L3.75 7.5M10.5 11.25h3M9 11.25v3.75m0-3.75h.008v.008H9V11.25zm6 0v3.75m0-3.75h.008v.008H15V11.25zM4.5 7.5h15m-15 0a2.25 2.25 0 012.25-2.25h10.5a2.25 2.25 0 012.25 2.25m-15 0v10.5a2.25 2.25 0 002.25 2.25h10.5a2.25 2.25 0 002.25-2.25V7.5" />
      </svg>
    </div>
    <h3 class="text-lg font-semibold text-slate-900 dark:text-slate-100">{{ title }}</h3>
    <p v-if="description" class="mt-1 text-sm text-slate-500 dark:text-slate-400 max-w-sm">{{ description }}</p>
    <button
      v-if="actionLabel"
      @click="emit('action')"
      class="mt-4 btn btn-primary"
    >
      {{ actionLabel }}
    </button>
  </div>
</template>
