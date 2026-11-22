<script setup lang="ts">
// 配信者のメニュー（設計案 6 章「ページは減らさない」）: 今の本番の 8 ページを 1 対 1 で。
// 組は 2 つ（2026-11-22）: このプロジェクトの組（企画の決め事と結果）と、共通の組（配信者の持ち物: リスナー・景品ファイル・Discord）。
// Discord はサイトに Bot があるときだけ（Bot の無いサイトでは出さない）。
// PC（1024px 以上）は左の縦のメニュー、スマホは下のタブ 4 つ＋「その他」で同じ行き先を全部。
import { computed, nextTick, ref, watch } from 'vue'
import { useSheet } from '../composables/sheet.ts'
import { useRoute, useRouter } from 'vue-router'
import Icon from './Icon.vue'
import AccountMenu from './AccountMenu.vue'
import { api, type DiscordState, type Project } from '../api/index.ts'
import { sharedNav } from '../domain/sharedNav.ts'

const props = defineProps<{ pid: number; tabs: boolean }>()
const route = useRoute()
const router = useRouter()
const projects = ref<Project[]>([])
watch(() => props.pid, () => { api.myProjects().then((ps) => (projects.value = ps)).catch(() => {}) }, { immediate: true })
const name = computed(() => projects.value.find((p) => p.id === props.pid)?.name ?? '')
const dstate = ref<DiscordState | null>(null)
api.discordState().then((d) => (dstate.value = d)).catch(() => (dstate.value = null))

const items = computed(() => {
  const b = `/p/${props.pid}`
  return [
    { to: b, label: 'ダッシュボード', icon: 'home', match: (p: string) => p === b },
    { to: `${b}/sets`, label: 'ガチャ設定', icon: 'box', match: (p: string) => p === `${b}/sets` || (p.startsWith(`${b}/g/`) && !p.endsWith('/run')) },
    { to: `${b}/run`, label: 'ガチャ実行', icon: 'play', match: (p: string) => p === `${b}/run` || p.endsWith('/run') },
    { to: `${b}/tags`, label: 'レアリティ', icon: 'tag', match: (p: string) => p === `${b}/tags` },
    { to: `${b}/targets`, label: '参加者', icon: 'users', match: (p: string) => p === `${b}/targets` || p.startsWith(`${b}/t/`) },
    { to: `${b}/history`, label: '履歴', icon: 'history', match: (p: string) => p === `${b}/history` },
    { to: `${b}/settings`, label: 'プロジェクトの設定', icon: 'settings', match: (p: string) => p === `${b}/settings` },
  ]
})
const shared = computed(() => sharedNav(dstate.value))
const cur = (i: { match: (p: string) => boolean }) => (i.match(route.path) ? 'page' : undefined)
const tabItems = computed(() => [items.value[0], items.value[2], items.value[4]])
const moreOn = computed(() => !tabItems.value.some((i) => i.match(route.path)))

const sheet = ref<HTMLDialogElement>()
const more = useSheet(sheet)
async function openMore() { more.open(); await nextTick() }
watch(() => route.fullPath, () => more.close())
function switchProject(e: Event) {
  const v = (e.target as HTMLSelectElement).value
  router.push(v === 'new' ? '/p' : `/p/${v}`)
}
</script>

<template>
  <nav class="side" aria-label="プロジェクトのメニュー">
    <RouterLink class="brand" to="/p">ガチャボックス</RouterLink>
    <label class="grp first" for="pj-switch">プロジェクト</label>
    <select id="pj-switch" class="pj" :value="String(pid)" @change="switchProject">
      <option v-for="p in projects" :key="p.id" :value="String(p.id)">{{ p.name }}</option>
      <option value="new">プロジェクトの一覧・新しく作る…</option>
    </select>
    <RouterLink v-for="i in items" :key="i.to" class="si" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" size="sm" />{{ i.label }}</RouterLink>
    <h2 class="grp">共通</h2>
    <RouterLink v-for="i in shared" :key="i.to" class="si" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" size="sm" />{{ i.label }}</RouterLink>
    <div class="grow" />
    <AccountMenu wide />
  </nav>

  <nav v-if="tabs" class="tabbar four" aria-label="プロジェクトのメニュー">
    <RouterLink v-for="i in tabItems" :key="i.to" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" size="lg" /><span>{{ i.label === 'ガチャ実行' ? '回す' : i.label === 'ダッシュボード' ? 'ホーム' : i.label }}</span></RouterLink>
    <button type="button" :aria-current="moreOn ? 'page' : undefined" aria-haspopup="dialog" @click="openMore"><Icon name="menu" size="lg" /><span>その他</span></button>
  </nav>

  <dialog ref="sheet" class="sheet" aria-labelledby="more-h" @cancel="more.onCancel">
    <div class="sheet-grab" v-on="more.grab"><span class="sheet-grip" aria-hidden="true" /><div class="sheet-head"><h2 id="more-h">{{ name || 'メニュー' }}</h2><button class="btn icon quiet" type="button" aria-label="閉じる" @click="more.close()"><Icon name="x" /></button></div></div>
    <label class="field">プロジェクト
      <select :value="String(pid)" @change="switchProject">
        <option v-for="p in projects" :key="p.id" :value="String(p.id)">{{ p.name }}</option>
        <option value="new">プロジェクトの一覧・新しく作る…</option>
      </select>
    </label>
    <div class="list">
      <RouterLink v-for="i in items" :key="i.to" class="item" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" /><span class="grow">{{ i.label }}</span><Icon name="chevron" /></RouterLink>
    </div>
    <h3 class="grp">共通</h3>
    <div class="list">
      <RouterLink v-for="i in shared" :key="i.to" class="item" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" /><span class="grow">{{ i.label }}</span><Icon name="chevron" /></RouterLink>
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
.pj { margin-bottom: var(--space-3); }
.grp.first { display: block; margin-top: 0; }
.grp { margin: var(--space-4) 0 var(--space-1); padding: 0 var(--space-2); font-size: var(--text-xs); font-weight: 600; color: var(--color-muted-foreground); }
.si { display: flex; align-items: center; gap: var(--space-2); min-height: 40px; padding: 0 var(--space-2); border-radius: var(--radius-md); color: var(--color-muted-foreground); font-weight: 600; text-decoration: none; }
@media (hover: hover) and (pointer: fine) { .si:hover { background: var(--color-muted); } }
.si[aria-current="page"] { background: var(--color-muted); color: var(--color-primary-text); box-shadow: inset 3px 0 0 var(--color-primary); }
.grow { flex: 1; }
.tabbar.four { grid-template-columns: repeat(4, 1fr); }
.tabbar button { display: grid; justify-items: center; align-content: center; gap: 2px; min-height: 60px; border: 0; background: none; color: var(--color-muted-foreground); font: inherit; font-size: var(--text-xs); font-weight: 600; }
.tabbar button[aria-current="page"] { color: var(--color-primary-text); }
.item[aria-current="page"] { font-weight: 700; color: var(--color-primary-text); }
</style>
