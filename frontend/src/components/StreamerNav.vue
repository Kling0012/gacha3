<script setup lang="ts">
// 配信者の画面の枠（docs/design/mock の appShell、2026-11-28）。中身の画面（<main id="main">）は slot に入る。
// - 上のバー（どの配信者の画面でも）: ロゴ（イベント一覧へ）・共通のメニュー・イベントの切り替え（イベントの中だけ）・使い方・アカウント。
//   狭い画面（1024px 未満、イベントの中は 1440px 未満）は共通のメニューを上のバーのメニューボタンから開く。
// - イベントの中（pid あり）: PC は左の列（イベント一覧へ戻る・イベント名・イベントのメニュー）、狭い画面は下のタブ（EventTabs）。
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
import AccountMenu from './AccountMenu.vue'
import EventSelect from './EventSelect.vue'
import EventTabs from './EventTabs.vue'
import { api, type Project } from '../api/index.ts'
import { eventNav, globalNav, navCurrent } from '../domain/sharedNav.ts'
import { pickGroups } from '../domain/projectPick.ts'
import { modeOf } from '../domain/mode.ts'
import { features } from '../store/features.ts'
import { user } from '../store/session.ts'

const props = defineProps<{ pid: number | null; tabs: boolean }>()
const route = useRoute()
const projects = ref<Project[]>([])
// 一覧が読めなくても画面は使える（切り替えの選ぶ欄が空になるだけ）。前の左のメニューと同じ扱い
watch(() => props.pid, (v) => { if (v != null) api.myProjects().then((ps) => (projects.value = ps)).catch(() => {}) }, { immediate: true })
const name = computed(() => projects.value.find((p) => p.id === props.pid)?.name ?? '')
const groups = computed(() => pickGroups(projects.value, props.pid))
// 参加者に切り替えている時の判定はアカウントのメニュー（AccountMenu.vue）と同じ
const gnav = computed(() => globalNav(features.value.billing && modeOf(user.value) === 'viewer'))
const items = computed(() => (props.pid == null ? [] : eventNav(props.pid)))
const cur = (i: Parameters<typeof navCurrent>[0]) => navCurrent(i, route.path)

const gnavOpen = ref(false)
const gnavMenuId = useId()
const gnavMenuRoot = ref<HTMLElement>()
const gnavMenuBtn = ref<HTMLButtonElement>()
function onDocClick(e: MouseEvent) {
  if (gnavOpen.value && gnavMenuRoot.value && !gnavMenuRoot.value.contains(e.target as Node)) gnavOpen.value = false
}
document.addEventListener('click', onDocClick, true)
onBeforeUnmount(() => document.removeEventListener('click', onDocClick, true))
function onGnavKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && gnavOpen.value) {
    gnavOpen.value = false
    gnavMenuBtn.value?.focus()
  }
}
watch(() => route.fullPath, () => { gnavOpen.value = false })
</script>

<template>
  <header class="topbar" :class="{ 'has-ev': pid != null }">
    <div class="topbar-in">
      <RouterLink class="logo" to="/p" aria-label="ガチャボックス イベント一覧へ"><Icon name="gift" size="lg" /><span class="logo-t">ガチャボックス</span></RouterLink>
      <div ref="gnavMenuRoot" class="gnav-menu" @keydown="onGnavKey">
        <button ref="gnavMenuBtn" class="btn quiet gnav-menu-btn" type="button" aria-haspopup="true" :aria-expanded="gnavOpen" :aria-controls="gnavMenuId" :aria-label="gnavOpen ? 'メニューを閉じる' : 'メニューを開く'" @click="gnavOpen = !gnavOpen">
          <Icon name="menu" />
        </button>
        <nav v-if="gnavOpen" :id="gnavMenuId" class="menu gnav-pop" aria-label="すべてのイベントで共通のメニュー">
          <RouterLink v-for="i in gnav" :key="i.to" class="menu-i" :to="i.to" :aria-current="cur(i)" @click="gnavOpen = false"><Icon :name="i.icon" size="sm" />{{ i.label }}</RouterLink>
        </nav>
      </div>
      <nav class="gnav gnav-top" aria-label="すべてのイベントで共通のメニュー">
        <RouterLink v-for="i in gnav" :key="i.to" class="gnav-b" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" size="sm" />{{ i.label }}</RouterLink>
      </nav>
      <span class="fill" />
      <template v-if="pid != null">
        <label class="sr-only" for="ev-switch">イベントを切り替える</label>
        <EventSelect id="ev-switch" class="evsw" :pid="pid" :groups="groups" />
      </template>
      <RouterLink class="btn quiet top-q" to="/guide" aria-label="使い方"><Icon name="help" size="sm" /><span class="top-q-t">使い方</span></RouterLink>
      <AccountMenu />
    </div>
  </header>
  <div class="app-body" :class="{ solo: pid == null }">
    <aside v-if="pid != null" class="side" aria-label="イベント">
      <div class="card side-proj">
        <RouterLink class="linkish" to="/p"><Icon name="back" size="sm" />イベント一覧</RouterLink>
        <h2 :title="name">{{ name }}</h2>
      </div>
      <nav class="card side-nav" aria-label="イベントのメニュー">
        <ul><li v-for="i in items" :key="i.to"><RouterLink class="nav-btn" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" />{{ i.label }}</RouterLink></li></ul>
      </nav>
    </aside>
    <slot />
  </div>
  <EventTabs v-if="pid != null" :pid="pid" :name="name" :groups="groups" :show="tabs" />
</template>
