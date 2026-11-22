<script setup lang="ts">
import { nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
function skip() { document.getElementById('main')?.focus() }
let first = true
watch(() => route.fullPath, async () => {
  if (first) { first = false; return }
  await nextTick()
  const h = document.querySelector<HTMLElement>('main h1')
  if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }) }
})
</script>

<template>
  <a class="skip" href="#main" @click.prevent="skip">本文へ</a>
  <RouterView />
</template>
