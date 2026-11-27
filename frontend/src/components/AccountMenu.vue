<script setup lang="ts">
// アカウントのメニュー（D4）: メール・ログアウト・受け取る人に切り替え・サイト管理（サイト管理者だけ）。
import { onBeforeUnmount, ref, useId } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from './Icon.vue'
import { api } from '../api/index.ts'
import { sessionReady, user } from '../store/session.ts'
import { loginTo } from '../domain/auth.ts'
import { features } from '../store/features.ts'
import { paid } from '../api/paid.ts'
import { homeOf, modeOf, type Mode } from '../domain/mode.ts'
import { computed } from 'vue'

defineProps<{ wide?: boolean }>()
const open = ref(false)
// 同じ画面に 2 つ置かれる（見出しと左のメニュー、左のメニューと「その他」）ので id を重ねない
const menuId = useId()
const root = ref<HTMLElement>()
const router = useRouter()
const route = useRoute()
function onDoc(e: MouseEvent) { if (open.value && root.value && !root.value.contains(e.target as Node)) open.value = false }
document.addEventListener('click', onDoc)
onBeforeUnmount(() => document.removeEventListener('click', onDoc))
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && open.value) { open.value = false; (root.value?.querySelector('button') as HTMLElement | null)?.focus() } }
// 参加者と配信者の切り替え（段 6、BILLING_ENABLED の設置だけ）。参加者の時は配信者のメニュー・プランを出さない
const viewer = computed(() => features.value.billing && modeOf(user.value) === 'viewer')
async function switchTo(m: Mode) {
  open.value = false
  try { await paid.setMode(m) } catch { /* 見せ方だけ */ }
  if (user.value) user.value = { ...user.value, last_mode: m }
  router.push(homeOf(m))
}
async function logout() {
  try { await api.logout() } catch { /* 切れていても画面は戻す */ }
  user.value = null; open.value = false; router.replace('/')
}
</script>

<template>
  <div v-if="user" ref="root" class="acct" :class="{ wide }" @keydown="onKey">
    <button class="btn quiet acct-btn" type="button" aria-haspopup="true" :aria-expanded="open" :aria-controls="menuId" @click.stop="open = !open">
      <Icon name="user" size="sm" /><span class="nm">{{ user.username || user.email }}</span>
    </button>
    <div v-if="open" :id="menuId" class="acct-menu" role="group" aria-label="アカウント">
      <p class="small muted mail">{{ user.email }}</p>
      <RouterLink v-if="!viewer" class="mi" to="/p" @click="open = false"><Icon name="box" size="sm" />プロジェクト</RouterLink>
      <RouterLink class="mi" to="/me" @click="open = false"><Icon name="gift" size="sm" />受け取った景品</RouterLink>
      <RouterLink class="mi" to="/settings" @click="open = false"><Icon name="settings" size="sm" />設定</RouterLink>
      <RouterLink v-if="features.billing && !viewer" class="mi" to="/design" @click="open = false"><Icon name="image" size="sm" />デザイン</RouterLink>
      <RouterLink v-if="features.billing && !viewer" class="mi" to="/plan" @click="open = false"><Icon name="star" size="sm" />プラン</RouterLink>
      <RouterLink v-if="user.site_role === 'super_admin'" class="mi" to="/admin" @click="open = false"><Icon name="settings" size="sm" />サイト管理</RouterLink>
      <button v-if="features.billing" class="mi" type="button" @click="switchTo(viewer ? 'streamer' : 'viewer')"><Icon name="refresh" size="sm" />{{ viewer ? '配信者に切り替え' : '参加者に切り替え' }}</button>
      <RouterLink class="mi" to="/guide" @click="open = false"><Icon name="book" size="sm" />使い方ガイド</RouterLink>
      <button class="mi" type="button" @click="logout"><Icon name="logout" size="sm" />ログアウト</button>
    </div>
  </div>
  <!-- ログインが要るページでログインが切れている時（2026-11-26） -->
  <div v-else-if="sessionReady && route.meta.auth" class="acct" :class="{ wide }">
    <RouterLink class="btn primary acct-btn" :to="loginTo(route.fullPath)"><Icon name="user" size="sm" />ログイン</RouterLink>
  </div>
</template>

<style scoped>
.acct { position: relative; }
.acct-btn { max-width: 200px; }
.wide .acct-btn { max-width: none; width: 100%; justify-content: flex-start; }
.nm { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* 縦に収まらない時（スマホの横など）は中でスクロールし、下の項目まで押せる（2026-11-27） */
.acct-menu { position: absolute; right: 0; top: calc(100% + 4px); z-index: var(--z-toast); display: grid; min-width: 240px; max-height: calc(100dvh - 96px); overflow-y: auto; overscroll-behavior: contain; padding: var(--space-1); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); box-shadow: var(--shadow-sheet); }
/* 左のメニューの幅に合わせる（240px で右が切れていた） */
.wide .acct-menu { left: 0; right: 0; min-width: 0; top: auto; bottom: calc(100% + 4px); }
.mail { padding: var(--space-2) var(--space-3); overflow-wrap: anywhere; }
.mi { display: flex; align-items: center; gap: var(--space-2); min-height: 44px; padding: 0 var(--space-3); border: 0; border-radius: var(--radius-md); background: none; color: var(--color-foreground); font: inherit; font-weight: 600; text-align: left; text-decoration: none; cursor: pointer; }
.mi:focus-visible { background: var(--color-muted); }
@media (hover: hover) and (pointer: fine) { .mi:hover { background: var(--color-muted); } }
</style>
