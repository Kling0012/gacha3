<script setup lang="ts">
import { computed, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import TabBar from './components/TabBar.vue'
import StreamerNav from './components/StreamerNav.vue'
import Toaster from './components/Toaster.vue'
import AuthLost from './components/AuthLost.vue'
import { sharedTop } from './domain/sharedNav.ts'

const route = useRoute()
// 下のタブは上の階層の画面だけ（深い画面は戻るで上がる。回す画面は「引く」の帯を優先）
// 端末のガチャだけ前の下のタブ。受け取る人（/me・/dl）にはタブを出さない（D4）
const showTabs = computed(() => ['/local', '/local/history'].includes(route.path))
// 配信者の左のメニュー（2026-11-22）: プロジェクトの中はそのプロジェクトの組、入る前（一覧・リスナー・景品ファイル・Discord）は入る前の組
const pid = computed(() => {
  const m = /^\/p\/(\d+)(\/|$)/.exec(route.path)
  return m ? Number(m[1]) : null
})
const side = computed(() => pid.value != null || !!route.meta.global)
// スマホの下のタブ: プロジェクトの中は上の階層のページ、入る前は 4 つの一番上のページ
const navTabs = computed(() => (pid.value != null ? !!route.meta.project : sharedTop.includes(route.path)))
function skip() { document.getElementById('main')?.focus() }

// 画面が変わったら、読み上げの位置を新しい画面の見出しへ（最初の表示は除く）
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
  <div :class="{ 'with-side': side }">
    <RouterView />
    <StreamerNav v-if="side" :pid="pid" :tabs="navTabs" />
  </div>
  <TabBar v-if="showTabs" />
  <Toaster :lift="showTabs || navTabs" />
  <AuthLost />
</template>
