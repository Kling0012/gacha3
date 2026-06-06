<script setup lang="ts">
import AppHeader from './AppHeader.vue'
</script>

<template>
  <div class="min-h-screen bg-gray-50 dark:bg-slate-900">
    <AppHeader />
    <main class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
      <slot />
    </main>
    <footer class="py-6 text-center text-sm text-gray-400 dark:text-slate-500 border-t border-gray-100 dark:border-slate-800">
      © 2025 ガチャツール3.0 — ファイル配布ガチャシステム
    </footer>
  </div>
</template>
