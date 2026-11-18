<script setup lang="ts">
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'

const route = useRoute()
// 配信者の「ガチャ」と、視聴者としての「自分の景品」の 2 つだけ
const tabs = [
  { to: '/local', label: 'ガチャ', icon: 'box' },
  { to: '/me', label: '自分の景品', icon: 'gift' },
]
const current = (to: string) => route.path === to
</script>

<template>
  <nav class="tabbar" aria-label="メイン">
    <RouterLink v-for="t in tabs" :key="t.label" :to="t.to" :aria-current="current(t.to) ? 'page' : undefined">
      <Icon :name="t.icon" size="lg" /><span>{{ t.label }}</span>
    </RouterLink>
  </nav>
</template>
