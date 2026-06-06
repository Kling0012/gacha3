<script setup lang="ts">
defineProps<{
  message: string
  onRetry?: () => void
}>()
</script>

<template>
  <div class="bg-red-50 border border-red-200 rounded-lg p-4">
    <div class="flex items-center gap-3">
      <svg
        class="w-5 h-5 text-red-500"
        fill="none"
        stroke="currentColor"
        viewBox="0 0 24 24"
      >
        <path
          stroke-linecap="round"
          stroke-linejoin="round"
          stroke-width="2"
          d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
        />
      </svg>
      <span class="text-red-700">{{ message }}</span>
    </div>
    <button
      v-if="onRetry"
      @click="onRetry"
      class="mt-3 text-sm text-red-600 hover:text-red-800 underline"
    >
      再試行
    </button>
  </div>
</template>
