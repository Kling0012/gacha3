<script setup lang="ts">
defineProps<{ name: string | null | undefined; color: string | null | undefined }>()
</script>

<template>
  <span v-if="name" class="chip" :style="{ '--c': color ?? undefined }">{{ name }}</span>
</template>
