<script setup lang="ts">
import AppHeader from './AppHeader.vue'

defineProps<{
  fullWidth?: boolean
}>()
</script>

<template>
  <div class="min-h-screen bg-slate-50 dark:bg-slate-900">
    <AppHeader />
    <main class="pt-6 pb-12">
      <div :class="fullWidth ? 'px-4 sm:px-6' : 'max-w-7xl mx-auto px-4 sm:px-6'">
        <slot />
      </div>
    </main>
  </div>
</template>
