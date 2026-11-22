<script setup lang="ts">
// サイト管理の中のページの切り替え（スマホ。PC は左のメニューの下に出る）
import { useRoute } from 'vue-router'
import { adminNav } from '../domain/sharedNav.ts'
const route = useRoute()
</script>

<template>
  <nav class="atabs" aria-label="サイト管理">
    <RouterLink v-for="i in adminNav" :key="i.to" :to="i.to" :aria-current="i.match(route.path) ? 'page' : undefined">{{ i.label }}</RouterLink>
  </nav>
</template>

<style scoped>
.atabs { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: var(--space-1); padding: var(--space-1); margin-bottom: var(--space-4); background: var(--color-muted); border-radius: var(--radius-lg); }
.atabs a { display: flex; align-items: center; justify-content: center; min-height: 40px; border-radius: var(--radius-md); font-weight: 600; color: var(--color-muted-foreground); text-decoration: none; }
.atabs a[aria-current="page"] { background: var(--color-card); color: var(--color-foreground); font-weight: 700; box-shadow: inset 0 0 0 1px var(--color-input); }
@media (min-width: 1024px) { .atabs { display: none; } }
</style>
