<script setup lang="ts">
import Icon from './Icon.vue'
defineProps<{ to: string; label: string }>()
</script>

<template>
  <RouterLink class="back" :to="to" :aria-label="label"><Icon name="back" size="lg" /></RouterLink>
</template>
