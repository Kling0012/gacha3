<script setup lang="ts">
// アカウントの設定の枠（docs/design/mock の acctShell、2026-11-28）: 左にメニューのカード、右にページ（slot）。
// 1024px 未満はメニューを上の横の帯にし、入りきらなければ横にスクロールする。
// 出す項目は domain/acctNav.ts（アカウントのメニューと同じ出し分け）
import { computed } from 'vue'
import { useHorizontalScroll } from '../composables/horizontalScroll.ts'
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
import { acctNav } from '../domain/acctNav.ts'
import { modeOf } from '../domain/mode.ts'
import { features } from '../store/features.ts'
import { user } from '../store/session.ts'

const route = useRoute()
const nav = computed(() => acctNav({
  admin: user.value?.site_role === 'super_admin',
  billing: features.value.billing,
  viewer: features.value.billing && modeOf(user.value) === 'viewer',
}))
const settingsScroll = useHorizontalScroll<HTMLElement>(computed(() => route.fullPath))
</script>

<template>
  <div class="acct-grid">
    <nav class="card acct-nav" aria-label="アカウントの設定">
      <span class="nav-scroll-edge left" :class="{ on: settingsScroll.s.left }" aria-hidden="true" />
      <div :ref="settingsScroll.setEl" class="acct-nav-scroll">
        <p class="nav-lbl">設定</p>
        <ul>
          <li v-for="i in nav.settings" :key="i.to"><RouterLink class="nav-btn" :to="i.to" :aria-current="i.match(route.path) ? 'page' : undefined"><Icon :name="i.icon" /><span>{{ i.label }}</span></RouterLink></li>
        </ul>
        <template v-if="nav.admin.length">
          <p class="nav-lbl">運営</p>
          <ul>
            <li v-for="i in nav.admin" :key="i.to"><RouterLink class="nav-btn" :to="i.to" :aria-current="i.match(route.path) ? 'page' : undefined"><Icon :name="i.icon" /><span>{{ i.label }}</span></RouterLink></li>
          </ul>
        </template>
      </div>
      <span class="nav-scroll-edge right" :class="{ on: settingsScroll.s.right }" aria-hidden="true" />
    </nav>
    <div class="acct-main"><slot /></div>
  </div>
</template>

<style scoped>
.acct-grid { display: grid; grid-template-columns: 280px minmax(0, 1fr); gap: var(--space-6); align-items: start; }
.acct-nav { position: sticky; top: calc(var(--top-h) + var(--space-6)); padding: var(--space-2); }
.acct-nav ul { display: grid; gap: 2px; }
.nav-lbl { padding: var(--space-3) var(--space-3) var(--space-1); font-size: var(--text-xs); font-weight: 700; letter-spacing: .04em; color: var(--color-muted-foreground); }
.acct-nav .nav-btn > span { min-width: 0; line-height: 1.35; }
.acct-main { min-width: 0; max-width: 880px; }
@media (max-width: 1023px) {
  .acct-grid { grid-template-columns: minmax(0, 1fr); gap: var(--space-4); }
  .acct-nav { position: relative; top: auto; display: block; overflow: visible; }
  .acct-nav .nav-scroll-edge { display: none; }
  .acct-nav-scroll { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-1); overflow-x: visible; }
  .nav-lbl { display: none; }
  .acct-nav ul { display: flex; flex-wrap: wrap; flex: 0 1 auto; gap: var(--space-1); min-width: 0; }
  .acct-nav .nav-btn { width: auto; max-width: 100%; white-space: normal; overflow-wrap: anywhere; }
}
</style>
