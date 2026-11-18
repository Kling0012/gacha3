<script setup lang="ts">
import { computed, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import TabBar from './components/TabBar.vue'
import { runToastAction, toastAction, toastText } from './toast.ts'

const route = useRoute()
// 下のタブは上の階層の画面だけ（深い画面は戻るで上がる。回す画面は「引く」の帯を優先）
const showTabs = computed(() => ['/local', '/me', '/p', '/local/history'].includes(route.path))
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
  <RouterView />
  <TabBar v-if="showTabs" />
  <div class="sr-only" role="status" aria-live="polite">{{ toastText }}</div>
  <Transition name="fade">
    <div v-if="toastText" class="toast" :style="showTabs ? { bottom: 'calc(84px + env(safe-area-inset-bottom))' } : undefined">
      <span aria-hidden="true">{{ toastText }}</span>
      <button v-if="toastAction" class="toast-btn" type="button" @click="runToastAction">{{ toastAction.label }}</button>
    </div>
  </Transition>
</template>
