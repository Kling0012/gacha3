<script setup lang="ts">
// 設定の中のタブ（2026-11-25）: アカウント・ログイン。PC もスマホも見出しの下に出す。
import { useRoute } from 'vue-router'
const route = useRoute()
const tabs = [
  { to: '/settings/account', label: 'アカウント' },
  { to: '/settings/login', label: 'ログイン' },
]
</script>

<template>
  <nav class="stabs" aria-label="設定">
    <RouterLink v-for="t in tabs" :key="t.to" :to="t.to" :aria-current="route.path === t.to ? 'page' : undefined">{{ t.label }}</RouterLink>
  </nav>
</template>

<style scoped>
.stabs { display: inline-grid; grid-auto-flow: column; grid-auto-columns: minmax(7.5em, 1fr); gap: var(--space-1); padding: var(--space-1); margin-bottom: var(--space-4); background: var(--color-muted); border-radius: var(--radius-lg); max-width: 100%; }
.stabs a { display: flex; align-items: center; justify-content: center; min-height: 44px; padding: 0 var(--space-3); border-radius: var(--radius-md); font-weight: 600; color: var(--color-muted-foreground); text-decoration: none; }
.stabs a[aria-current="page"] { background: var(--color-card); color: var(--color-foreground); font-weight: 700; box-shadow: inset 0 0 0 1px var(--color-input); }
@media (max-width: 767px) { .stabs { display: grid; width: 100%; } }
</style>
