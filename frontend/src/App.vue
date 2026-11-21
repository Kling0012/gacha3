<script setup lang="ts">
import { computed, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import TabBar from './components/TabBar.vue'
import StreamerNav from './components/StreamerNav.vue'
import { runToastAction, toastAction, toastText } from './toast.ts'

const route = useRoute()
// 下のタブは上の階層の画面だけ（深い画面は戻るで上がる。回す画面は「引く」の帯を優先）
// 端末のガチャだけ前の下のタブ。受け取る人（/me・/dl）にはタブを出さない（D4）
const showTabs = computed(() => ['/local', '/local/history'].includes(route.path))
// 配信者のプロジェクトの中: PC は左のメニュー（深い画面も）、スマホは上の階層のページだけ下のタブ
const pid = computed(() => { const m = /^\/p\/(\d+)(\/|$)/.exec(route.path); return m ? Number(m[1]) : null })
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
  <div class="sr-only" role="status" aria-live="polite">{{ toastText }}</div>
  <Transition name="fade">
    <div v-if="toastText" class="toast" :style="showTabs || projectTabs ? { bottom: 'calc(84px + env(safe-area-inset-bottom))' } : undefined">
      <span aria-hidden="true">{{ toastText }}</span>
      <button v-if="toastAction" class="toast-btn" type="button" @click="runToastAction">{{ toastAction.label }}</button>
    </div>
  </Transition>
</template>
