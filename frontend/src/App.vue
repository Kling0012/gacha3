<script setup lang="ts">
import { computed, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import TabBar from './components/TabBar.vue'
import StreamerNav from './components/StreamerNav.vue'
import Toaster from './components/Toaster.vue'

const route = useRoute()
// 下のタブは上の階層の画面だけ（深い画面は戻るで上がる。回す画面は「引く」の帯を優先）
// 端末のガチャだけ前の下のタブ。受け取る人（/me・/dl）にはタブを出さない（D4）
const showTabs = computed(() => ['/local', '/local/history'].includes(route.path))
// 配信者のプロジェクトの中: PC は左のメニュー（深い画面も）、スマホは上の階層のページだけ下のタブ
// 全体の画面（リスナー・景品ファイル）でも PC は左のメニュー。プロジェクトの組は最後に開いたプロジェクト
const pid = computed(() => {
  const m = /^\/p\/(\d+)(\/|$)/.exec(route.path)
  if (m) return Number(m[1])
  if (!route.meta.global) return null
  const last = Number(localStorage.getItem('gacha3-last-project'))
  return last > 0 ? last : null
})
const projectTabs = computed(() => !!route.meta.project)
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
  <div :class="{ 'with-side': pid != null }">
    <RouterView />
    <StreamerNav v-if="pid != null" :pid="pid" :tabs="projectTabs" />
  </div>
  <TabBar v-if="showTabs" />
  <Toaster :lift="showTabs || projectTabs" />
</template>
