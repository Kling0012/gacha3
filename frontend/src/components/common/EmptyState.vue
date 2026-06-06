<script setup lang="ts">
withDefaults(defineProps<{
  title?: string
  description?: string
  icon?: string
  actionLabel?: string
}>(), {
  title: 'データがありません',
  icon: '📭',
})

const emit = defineEmits<{
  action: []
}>()
</script>

<template>
  <div class="flex flex-col items-center justify-center py-12 px-4 text-center animate-fade-in">
    <div class="text-5xl mb-4">{{ icon }}</div>
    <h3 class="text-lg font-semibold text-gray-900 dark:text-slate-100">{{ title }}</h3>
    <p v-if="description" class="mt-1 text-sm text-gray-500 dark:text-slate-400 max-w-sm">
      {{ description }}
    </p>
    <button
      v-if="actionLabel"
      @click="emit('action')"
      class="mt-4 btn btn-primary"
    >
      {{ actionLabel }}
    </button>
    <slot />
  </div>
</template>
