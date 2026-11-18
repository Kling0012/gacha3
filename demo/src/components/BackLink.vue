<script setup lang="ts">
defineProps<{ to: string; label: string }>()
</script>

<template>
  <RouterLink class="back" :to="to" :aria-label="label">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 18l-6-6 6-6" /></svg>
  </RouterLink>
</template>
