<script setup lang="ts">
// アカウントのメニュー（上のバーの右端、docs/design/mock の acctMenu）: メール・アカウントの設定・プラン・Discord・運営の画面（サイト管理者だけ）・ログアウト。
// 並びと出す条件は domain/sharedNav.ts の accountMenu。受け取った景品・デザイン・参加者への切り替えも残す（行き先を無くさない）。
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import DisclosureMenu from './DisclosureMenu.vue'
import Icon from './Icon.vue'
import { api } from '../api/index.ts'
import { sessionReady, user } from '../store/session.ts'
import { loginTo } from '../domain/auth.ts'
import { features } from '../store/features.ts'
import { paid } from '../api/paid.ts'
import { homeOf, modeOf, type Mode } from '../domain/mode.ts'
import { accountMenu } from '../domain/sharedNav.ts'

const menu = ref<InstanceType<typeof DisclosureMenu>>()
const router = useRouter()
const route = useRoute()
// 参加者と配信者の切り替え（段 6、BILLING_ENABLED の設置だけ）。参加者の時は配信者のページ・プランを出さない
const viewer = computed(() => features.value.billing && modeOf(user.value) === 'viewer')
const links = computed(() => accountMenu({ admin: user.value?.site_role === 'super_admin', billing: features.value.billing, viewer: viewer.value }))
async function switchTo(m: Mode) {
  menu.value?.close()
  try { await paid.setMode(m) } catch { /* 見せ方だけ */ }
  if (user.value) user.value = { ...user.value, last_mode: m }
  router.push(homeOf(m))
}
async function logout() {
  try { await api.logout() } catch { /* 切れていても画面は戻す */ }
  user.value = null; menu.value?.close(); router.replace('/')
}
</script>

<template>
  <DisclosureMenu v-if="user" ref="menu" class="acct" trigger-class="btn quiet acct-btn" panel-class="menu" label="アカウント">
    <!-- 狭い画面は名前を隠して絵だけ（名前が見える時も、読み上げの名前に見える字を含める） -->
    <template #trigger>
      <Icon name="user" /><span class="sr-only">アカウントのメニュー</span><span class="acct-name">{{ user.username || user.email }}</span>
    </template>
    <template #default="{ close }">
      <p class="menu-lbl">{{ user.email }}</p>
      <RouterLink v-for="l in links" :key="l.to" class="menu-i" :to="l.to" :aria-current="l.match(route.path) ? 'page' : undefined" @click="close()"><Icon :name="l.icon" size="sm" />{{ l.label }}</RouterLink>
      <button v-if="features.billing" class="menu-i" type="button" @click="switchTo(viewer ? 'streamer' : 'viewer')"><Icon name="refresh" size="sm" />{{ viewer ? '配信者に切り替え' : '参加者に切り替え' }}</button>
      <hr />
      <button class="menu-i" type="button" @click="logout"><Icon name="logout" size="sm" />ログアウト</button>
    </template>
  </DisclosureMenu>
  <!-- ログインが要るページでログインが切れている時（2026-11-26） -->
  <div v-else-if="sessionReady && route.meta.auth" class="acct">
    <RouterLink class="btn primary acct-btn" :to="loginTo(route.fullPath)"><Icon name="user" size="sm" />ログイン</RouterLink>
  </div>
</template>

<style>
.acct-btn { min-width: 44px; max-width: 240px; }
.acct-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
