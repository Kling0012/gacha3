<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { user } from '../store/session.ts'
import Icon from './Icon.vue'

const route = useRoute()
// 配信者の「ガチャ」と、視聴者としての「自分の景品」の 2 つだけ
// ログインしていればアカウントのガチャ（/p）、していなければこの端末のガチャ（/local）
const tabs = computed(() => [
  { to: user.value ? '/p' : '/local', label: 'ガチャ', icon: 'box', paths: ['/p', '/local', '/local/history'] },
  { to: '/me', label: '自分の景品', icon: 'gift', paths: ['/me'] },
])
const current = (paths: string[]) => paths.includes(route.path)
</script>

<template>
  <nav class="tabbar" aria-label="メイン">
    <RouterLink v-for="t in tabs" :key="t.label" :to="t.to" :aria-current="current(t.paths) ? 'page' : undefined">
      <Icon :name="t.icon" size="lg" /><span>{{ t.label }}</span>
    </RouterLink>
  </nav>
</template>
