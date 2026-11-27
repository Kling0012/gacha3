<script setup lang="ts">
// 配信者のメニュー（設計案 6 章「ページは減らさない」）。左に縦のリストで、2 つの場面で同じ形（2026-11-22 利用者）:
// - プロジェクトの中（pid あり）: そのプロジェクトのページだけ。上に「プロジェクト一覧」へ戻る行と、プロジェクトの切り替え。
// - プロジェクトに入る前（pid なし）: プロジェクト一覧・リスナー・景品ファイル・Discord。
// PC（1024px 以上）は左の縦のメニュー、スマホは下のタブ（プロジェクトの中は 3 つ＋「その他」、入る前は 4 つ）。
import { computed, nextTick, ref, watch } from 'vue'
import { useSheet } from '../composables/sheet.ts'
import { useRoute, useRouter } from 'vue-router'
import Icon from './Icon.vue'
import AccountMenu from './AccountMenu.vue'
import { api, type Project } from '../api/index.ts'
import { sharedNav, type NavItem } from '../domain/sharedNav.ts'
import { pickGroups } from '../domain/projectPick.ts'
import { user } from '../store/session.ts'

const props = defineProps<{ pid: number | null; tabs: boolean }>()
const route = useRoute()
const router = useRouter()
const projects = ref<Project[]>([])
watch(() => props.pid, (v) => { if (v != null) api.myProjects().then((ps) => (projects.value = ps)).catch(() => {}) }, { immediate: true })
const name = computed(() => projects.value.find((p) => p.id === props.pid)?.name ?? '')
// 多いときは ピン留め → 最近使った 5 件 → ほか 40 件まで（#352）
const groups = computed(() => pickGroups(projects.value, props.pid))

const items = computed<NavItem[]>(() => {
  if (props.pid == null) return sharedNav(user.value?.site_role === 'super_admin')
  const b = `/p/${props.pid}`
  return [
    { to: b, label: 'ダッシュボード', icon: 'home', match: (p: string) => p === b },
    { to: `${b}/sets`, label: 'ガチャ設定', icon: 'box', match: (p: string) => p === `${b}/sets` || (p.startsWith(`${b}/g/`) && !p.endsWith('/run')) },
    { to: `${b}/run`, label: 'ガチャ実行', icon: 'play', match: (p: string) => p === `${b}/run` || p.endsWith('/run') },
    { to: `${b}/targets`, label: '参加者', icon: 'users', match: (p: string) => p === `${b}/targets` || p.startsWith(`${b}/t/`) },
    { to: `${b}/history`, label: '履歴', icon: 'history', match: (p: string) => p === `${b}/history` },
    { to: `${b}/settings`, label: 'プロジェクトの設定', icon: 'settings', match: (p: string) => p === `${b}/settings` },
  ]
})
const inProject = computed(() => props.pid != null)
const cur = (i: { match: (p: string) => boolean }) => (i.match(route.path) ? 'page' : undefined)
const short: Record<string, string> = { 'ガチャ実行': '回す', 'ダッシュボード': 'ホーム', 'プロジェクト一覧': 'プロジェクト' }
const tabItems = computed(() => (inProject.value ? [items.value[0], items.value[2], items.value[3]] : items.value.slice(0, 4)))
const moreOn = computed(() => !tabItems.value.some((i) => i.match(route.path)))

const sheet = ref<HTMLDialogElement>()
const more = useSheet(sheet)
async function openMore() { more.open(); await nextTick() }
watch(() => route.fullPath, () => more.close())
function switchProject(e: Event) {
  const el = e.target as HTMLSelectElement
  if (el.value === 'all') { el.value = String(props.pid); router.push('/p'); return }
  router.push(`/p/${el.value}`)
}
</script>

<template>
  <nav class="side" :aria-label="inProject ? 'プロジェクトのメニュー' : 'メニュー'">
    <RouterLink v-slot="{ href, navigate }" to="/p" custom><a class="brand" :href="href" @click="navigate">ガチャボックス</a></RouterLink>
    <template v-if="inProject">
      <RouterLink class="si to-list" to="/p"><Icon name="back" size="sm" />プロジェクト一覧</RouterLink>
      <label class="sr-only" for="pj-switch">プロジェクト</label>
      <select id="pj-switch" class="pj" :value="String(pid)" @change="switchProject">
        <optgroup v-if="groups.pinned.length" label="ピン留め"><option v-for="p in groups.pinned" :key="p.id" :value="String(p.id)">{{ p.name }}</option></optgroup>
        <optgroup v-if="groups.recent.length" label="最近使った"><option v-for="p in groups.recent" :key="p.id" :value="String(p.id)">{{ p.name }}</option></optgroup>
        <optgroup v-if="groups.others.length && (groups.pinned.length || groups.recent.length)" label="ほか"><option v-for="p in groups.others" :key="p.id" :value="String(p.id)">{{ p.name }}</option></optgroup>
        <template v-else><option v-for="p in groups.others" :key="p.id" :value="String(p.id)">{{ p.name }}</option></template>
        <option v-if="groups.hidden" value="all">ほか {{ groups.hidden }} 件を一覧で表示</option>
      </select>
    </template>
    <template v-for="i in items" :key="i.to">
      <RouterLink v-if="!i.children || !i.match(route.path)" class="si" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" size="sm" />{{ i.label }}</RouterLink>
      <template v-else>
        <span class="si here"><Icon :name="i.icon" size="sm" />{{ i.label }}</span>
        <RouterLink v-for="c in i.children" :key="c.to" class="si sub" :to="c.to" :aria-current="cur(c)">{{ c.label }}</RouterLink>
      </template>
    </template>
    <div class="grow" />
    <RouterLink class="si" to="/guide"><Icon name="book" size="sm" />使い方ガイド</RouterLink>
    <AccountMenu wide />
  </nav>

  <nav v-if="tabs" class="tabbar four" :aria-label="inProject ? 'プロジェクトのメニュー' : 'メニュー'">
    <RouterLink v-for="i in tabItems" :key="i.to" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" size="lg" /><span>{{ short[i.label] ?? i.label }}</span></RouterLink>
    <button v-if="inProject" type="button" :aria-current="moreOn ? 'page' : undefined" aria-haspopup="dialog" @click="openMore"><Icon name="menu" size="lg" /><span>その他</span></button>
  </nav>

  <dialog v-if="inProject" ref="sheet" class="sheet" aria-labelledby="more-h" @cancel="more.onCancel">
    <div class="sheet-grab" v-on="more.grab"><span class="sheet-grip" aria-hidden="true" /><div class="sheet-head"><h2 id="more-h">{{ name || 'メニュー' }}</h2><button class="btn icon quiet" type="button" aria-label="閉じる" @click="more.close()"><Icon name="x" /></button></div></div>
    <label class="field">プロジェクト
      <select :value="String(pid)" @change="switchProject">
        <optgroup v-if="groups.pinned.length" label="ピン留め"><option v-for="p in groups.pinned" :key="p.id" :value="String(p.id)">{{ p.name }}</option></optgroup>
        <optgroup v-if="groups.recent.length" label="最近使った"><option v-for="p in groups.recent" :key="p.id" :value="String(p.id)">{{ p.name }}</option></optgroup>
        <optgroup v-if="groups.others.length && (groups.pinned.length || groups.recent.length)" label="ほか"><option v-for="p in groups.others" :key="p.id" :value="String(p.id)">{{ p.name }}</option></optgroup>
        <template v-else><option v-for="p in groups.others" :key="p.id" :value="String(p.id)">{{ p.name }}</option></template>
        <option v-if="groups.hidden" value="all">ほか {{ groups.hidden }} 件を一覧で表示</option>
      </select>
    </label>
    <div class="list">
      <RouterLink v-for="i in items" :key="i.to" class="item" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" /><span class="grow">{{ i.label }}</span><Icon name="chevron" /></RouterLink>
    </div>
    <div class="list">
      <RouterLink class="item" to="/p"><Icon name="back" /><span class="grow">プロジェクト一覧</span></RouterLink>
      <RouterLink class="item" to="/guide"><Icon name="book" /><span class="grow">使い方ガイド</span></RouterLink>
    </div>
    <AccountMenu wide />
  </dialog>
</template>

<style scoped>
.side { display: none; }
@media (min-width: 1024px) {
  .side { position: fixed; inset: 0 auto 0 0; z-index: var(--z-nav); width: 232px; display: flex; flex-direction: column; gap: 2px; padding: var(--space-4) var(--space-3); background: var(--color-card); border-right: 1px solid var(--color-border); overflow-y: auto; }
  .tabbar.four { display: none; }
}
.brand { padding: var(--space-1) var(--space-2) var(--space-3); font-weight: 700; color: var(--color-foreground); text-decoration: none; }
.pj { margin: var(--space-1) 0 var(--space-3); }
.to-list { margin-bottom: var(--space-1); font-weight: 500; }
.si { display: flex; align-items: center; gap: var(--space-2); min-height: 40px; padding: 0 var(--space-2); border-radius: var(--radius-md); color: var(--color-muted-foreground); font-weight: 600; text-decoration: none; }
@media (hover: hover) and (pointer: fine) { .si:hover { background: var(--color-muted); } }
.si[aria-current="page"] { background: var(--color-muted); color: var(--color-primary-text); box-shadow: inset 3px 0 0 var(--color-primary); }
.grow { flex: 1; }
.si.here { color: var(--color-foreground); }
.si.sub { padding-left: calc(var(--space-2) + 16px + var(--space-2)); min-height: 36px; font-weight: 500; }
.tabbar.four { grid-template-columns: repeat(4, 1fr); }
.tabbar button { display: grid; justify-items: center; align-content: center; gap: 2px; min-height: 60px; border: 0; background: none; color: var(--color-muted-foreground); font: inherit; font-size: var(--text-xs); font-weight: 600; }
.tabbar button[aria-current="page"] { color: var(--color-primary-text); }
.item[aria-current="page"] { font-weight: 700; color: var(--color-primary-text); }
</style>
