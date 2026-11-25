<script setup lang="ts">
// 外部ログインのアイコンの列（2026-11-24 設計案 v13）。鍵のある提供元だけ、全部無ければ列ごと出さない。
// ログイン・アカウント作成の主なボタンの下に置く。押すと backend の start へ移る（提供元の画面へ）。
// アカウント作成のページ（signup）では、同意していなければ移らずに need-agree を出す（通常の作成と同じ止め方、#306）。
import { computed } from 'vue'
import { features } from '../store/features.ts'
import { oauthStartHref } from '../domain/oauth.ts'

const props = defineProps<{ invite?: string; next?: string; mode?: 'login' | 'link'; signup?: boolean; agreed?: boolean }>()
const emit = defineEmits<{ 'need-agree': [] }>()
const ICON: Record<string, { label: string; d: string }> = {
  google: { label: 'Google', d: 'M21.35 11.1H12v2.98h5.35c-.23 1.4-1.66 4.1-5.35 4.1a6.18 6.18 0 0 1 0-12.36c1.76 0 2.94.75 3.62 1.4l2.46-2.37A9.6 9.6 0 0 0 12 2.4a9.6 9.6 0 1 0 0 19.2c5.54 0 9.21-3.9 9.21-9.38 0-.63-.07-1.11-.16-1.6z' },
  discord: { label: 'Discord', d: 'M19.6 5.3A17 17 0 0 0 15.4 4l-.5 1a15.7 15.7 0 0 0-5.8 0l-.5-1a17 17 0 0 0-4.2 1.3C1.7 9.3 1 13.2 1.3 17a17 17 0 0 0 5.2 2.6l1.1-1.8a11 11 0 0 1-1.7-.8l.4-.3a12.2 12.2 0 0 0 11.4 0l.4.3c-.5.3-1.1.6-1.7.8l1.1 1.8a17 17 0 0 0 5.2-2.6c.4-4.4-.7-8.3-3.1-11.7zM8.7 14.7c-1 0-1.9-1-1.9-2.1s.8-2.1 1.9-2.1 1.9 1 1.9 2.1-.8 2.1-1.9 2.1zm6.6 0c-1 0-1.9-1-1.9-2.1s.8-2.1 1.9-2.1 1.9 1 1.9 2.1-.8 2.1-1.9 2.1z' },
  x: { label: 'X', d: 'M17.8 2.5h3.2l-7 8 8.2 11h-6.4l-5-6.6-5.8 6.6H1.8l7.5-8.6L1.5 2.5H8l4.6 6zm-1.1 17.1h1.8L7.3 4.3H5.4z' },
}
const list = computed(() => (['google', 'discord', 'x'] as const).filter((p) => features.value.oauth[p]))
const href = (p: string) => oauthStartHref(p, { mode: props.mode, invite: props.invite, next: props.next, agreed: props.signup && props.agreed })
const verb = computed(() => (props.signup ? 'でアカウント作成' : 'でログイン'))
function go(e: MouseEvent) {
  if (props.signup && !props.agreed) { e.preventDefault(); emit('need-agree') }
}
</script>

<template>
  <div v-if="list.length" class="oauth" role="group" :aria-label="signup ? 'ほかの方法でアカウント作成' : 'ほかの方法でログイン'">
    <a v-for="p in list" :key="p" class="btn oa" :href="href(p)" :aria-label="`${ICON[p].label} ${verb}`" :title="`${ICON[p].label} ${verb}`" @click="go">
      <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path :d="ICON[p].d" /></svg>
    </a>
  </div>
</template>

<style scoped>
.oauth { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: var(--space-2); }
.oa { min-height: 48px; justify-content: center; }
.oa svg { width: 22px; height: 22px; fill: currentColor; }
</style>
