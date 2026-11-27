<script setup lang="ts">
import SortTh from '../SortTh.vue'
import { sortBy } from '../../domain/sort.ts'
import { computed, onMounted, ref, watch } from 'vue'
import { useWide } from '../../composables/wide.ts'
import Icon from '../Icon.vue'
import DiscordPick from './DiscordPick.vue'
import { nameKey, sameName, searchNames } from '../../domain/names.ts'
import { api, type DiscordForTarget, type DiscordState, type Person, type Target } from '../../api/index.ts'
import { copyText, toast } from '../../toast.ts'
import { dateText, errText, num } from './util.ts'
import { activeCount, filterTargets, loadFilters, saveFilters } from '../../domain/targetFilters.ts'

const props = defineProps<{ pid: number }>()
const wide = useWide()
const sort = ref('created_at:desc') // 表の見出し（D15）とスマホの並びの選択で共有
const onlyUnopened = ref(false)
// pt の残高・リアグの絞り込み（#276）。畳んだ欄、選んだ物は覚える
const filters = ref(loadFilters(localStorage))
watch(filters, (f) => saveFilters(localStorage, f), { deep: true })
const nFilters = computed(() => activeCount(filters.value))
const filterOpen = nFilters.value > 0 // 絞り込み中に開いた時だけ最初から開く（外しても閉じない）
const balanceOf = (lid: number) => people.value.find((p) => p.id === lid)?.pt_balance ?? 0
const all = ref<Target[] | null>(null)
const lastRoll = ref(new Map<number, string>())
const q = ref('')
const name = ref('')
const error = ref('')
const busy = ref(false)
// Bot をつないだプロジェクトだけ、作るときに送り先を選べる（#114）
const dstate = ref<DiscordState | null>(null)
const dpick = ref<DiscordForTarget | null>(null)
const bot = computed(() => !!dstate.value?.enabled && !!dstate.value.guild)
// このプロジェクトが結果を送るサーバー（2026-11-23 案 A）。送り先を選ぶときの最初のサーバー
const pguild = ref<string | null>(null)
// 既存のリスナーの行: 結び付け・付け替え・外す（作るときと同じ 3 択）
const openId = ref<number | null>(null)
const rowPick = ref<DiscordForTarget | null>(null)
const rowBusy = ref(false)
const rowErr = ref('')
function toggleRow(t: Target) {
  rowErr.value = ''
  openId.value = openId.value === t.id ? null : t.id
  rowPick.value = t.discord_channel_id ? { channel_id: t.discord_channel_id } : null
}
const rowSame = (t: Target) => {
  const d = rowPick.value
  return d == null ? !t.discord_channel_id : 'channel_id' in d && (d.channel_id === (t.discord_channel_id ?? '') || !d.channel_id)
}
async function saveRow(t: Target) {
  rowErr.value = ''; rowBusy.value = true
  try {
    const r = await api.linkTargetChannel(props.pid, t.id, rowPick.value)
    t.discord_channel_id = r.discord_channel_id; openId.value = null
    toast(r.discord_channel_id ? `${t.name} の送り先を設定しました` : `${t.name} の送り先を外しました`)
  } catch (e) { rowErr.value = errText(e, '変えられませんでした') } finally { rowBusy.value = false }
}

// 足す欄は共通の名簿（全部のプロジェクトのリスナー）から探す（2026-11-22）
const people = ref<Person[]>([])
const projectNames = ref(new Map<number, string>())
onMounted(async () => {
  api.listPeople().then((ps) => (people.value = ps)).catch(() => (people.value = []))
  api.myProjects().then((ps) => (projectNames.value = new Map(ps.map((p) => [p.id, p.name])))).catch(() => {})
  api.discordState().then((d) => { dstate.value = d; if (d.enabled && d.guild) api.projectDiscordGuild(props.pid).then((g) => (pguild.value = g)).catch(() => {}) }).catch(() => (dstate.value = null))
  try {
    const [ts, h] = await Promise.all([api.listTargets(props.pid, true), api.history(props.pid, { page_size: 200 })])
    all.value = ts
    for (const r of h.items) if (!lastRoll.value.has(r.target_id)) lastRoll.value.set(r.target_id, r.rolled_at)
  } catch (e) { all.value = []; toast(errText(e, '参加者を読めませんでした')) }
})
const active = computed(() => (all.value ?? []).filter((t) => !t.is_archived))
const archived = computed(() => (all.value ?? []).filter((t) => t.is_archived))
const shown = computed(() => {
  let list = nameKey(q.value) ? searchNames(active.value, q.value) : [...active.value]
  if (onlyUnopened.value) list = list.filter((t) => unopened(t))
  list = filterTargets(list, filters.value, balanceOf)
  return sortBy(list, sort.value, (t, k) => (k === 'name' ? nameKey(t.name) : k === 'pt' ? t.total_pt_spent : k === 'prizes' ? t.prize_count : k === 'opened' ? (unopened(t) ? 0 : 1) : t.created_at))
})
const unopenedCount = computed(() => active.value.filter((t) => unopened(t)).length)
const ptTotal = computed(() => active.value.reduce((a, t) => a + t.total_pt_spent, 0))
// 景品があって、最後に引いた後に受け取りページを開いていない
const unopened = (t: Target) => {
  if (!t.prize_count) return false
  const r = lastRoll.value.get(t.id)
  return !t.receive_last_opened_at || (!!r && t.receive_last_opened_at < r)
}

// 名簿の人: もう参加者／ほかのプロジェクトだけ。打った名前で全員から探す
const here = computed(() => new Set(active.value.map((t) => t.listener_id).filter((x) => x != null)))
const hits = computed(() => (nameKey(name.value) ? searchNames(people.value, name.value).slice(0, 8) : []))
const exactPerson = computed(() => sameName(people.value, name.value))
const where = (p: Person) => (here.value.has(p.id) ? '参加者' : p.project_ids.map((x) => projectNames.value.get(x)).filter(Boolean).join('・') || 'ほかのプロジェクト')
function showHere(p: Person) { q.value = p.name; name.value = ''; toast(`${p.name} はもう参加者です`) }

async function join(p: Person) {
  if (here.value.has(p.id)) { showHere(p); return }
  error.value = ''; busy.value = true
  try {
    const t = await api.createTarget(props.pid, p.name, null, p.id)
    all.value = [t, ...(all.value ?? [])]; name.value = ''
    p.project_ids = [...p.project_ids, props.pid]
    toast(`${t.name} を参加者に追加しました`)
  } catch (e) { error.value = errText(e, '追加できませんでした') } finally { busy.value = false }
}

async function add() {
  error.value = ''
  if (!nameKey(name.value)) { error.value = '名前を入れてください'; return }
  // 名簿にいる名前（空白・全角半角・大文字小文字だけ違う物も同じ人）はその人を参加させる。いなければ名簿に作って参加
  const same = exactPerson.value
  if (same) { await join(same); return }
  const d = bot.value ? dpick.value : null
  if (d && 'channel_id' in d && !d.channel_id) { error.value = '送り先のチャンネルを選んでください'; return }
  busy.value = true
  try {
    const t = await api.createTarget(props.pid, name.value, d)
    all.value = [t, ...(all.value ?? [])]; name.value = ''; dpick.value = null
    api.listPeople().then((ps) => (people.value = ps)).catch(() => {})
    toast(t.discord_channel_id ? `${t.name} を名簿に作って参加者に追加し、Discord の送り先を設定しました` : `${t.name} を名簿に作って参加者に追加しました`)
  } catch (e) { error.value = errText(e, '追加できませんでした') } finally { busy.value = false }
}
async function copy(t: Target) {
  const url = t.share_url ?? t.dl_url
  toast(url && (await copyText(url)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした')
}
</script>

<template>
  <section class="section" aria-labelledby="tg-h">
    <h2 id="tg-h" class="sr-only">参加者</h2>
    <div class="addbox stack">
      <form class="row end" novalidate @submit.prevent="add">
        <label class="field grow">参加者を追加
          <input v-model="name" type="search" maxlength="40" autocomplete="off" enterkeyhint="done" placeholder="名前を入力" :aria-invalid="!!error" aria-describedby="tg-err" @input="error = ''" />
        </label>
        <button class="btn primary" type="submit" :disabled="busy">{{ exactPerson ? '追加' : nameKey(name) ? '作成して追加' : '追加' }}</button>
      </form>
      <ul v-if="hits.length" class="hits" aria-label="名簿で見つかったメンバー">
        <li v-for="p in hits" :key="p.id">
          <button class="hit" type="button" :disabled="busy" @click="join(p)">
            <span class="grow">{{ p.name }}<span class="hsub">{{ where(p) }}</span></span>
            <span v-if="here.has(p.id)" class="small muted">参加中</span><span v-else class="small add"><Icon name="plus" size="sm" />追加</span>
          </button>
        </li>
      </ul>
      <DiscordPick v-if="bot" v-model="dpick" class="dp" :can-create="!!dstate?.can_create" :name="name" :current-guild="pguild" />
      <p id="tg-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
    </div>
    <div v-if="wide && active.length" class="tools">
      <label class="field q">名前で検索<input v-model="q" type="search" autocomplete="off" /></label>
      <div class="row sorts">
        <label class="check"><input v-model="onlyUnopened" type="checkbox" />未開封のみ</label>
      </div>
    </div>
    <label v-else-if="active.length > 8" class="field">名前で検索<input v-model="q" type="search" autocomplete="off" /></label>
    <details v-if="active.length" class="fold tfilter" :open="filterOpen">
      <summary>絞り込み<span v-if="nFilters" class="val num">{{ nFilters }}</span></summary>
      <div class="row tf-in">
        <label class="check"><input v-model="filters.pt" type="checkbox" />pt の残高がある人</label>
        <label class="check"><input v-model="filters.real" type="checkbox" />リアグが当たった人</label>
      </div>
    </details>
    <ul v-if="all == null" class="list" aria-busy="true" aria-label="読み込み中"><li v-for="i in 3" :key="i" class="item"><span class="sk" /></li></ul>
    <div v-else-if="wide && shown.length" class="tablewrap">
      <table class="tbl">
        <caption class="sr-only">参加者</caption>
        <thead><tr><SortTh v-model="sort" k="name" label="名前" /><SortTh v-model="sort" k="prizes" label="景品" first="desc" right /><SortTh v-model="sort" k="pt" label="pt" first="desc" right /><SortTh v-model="sort" k="opened" label="受け取り" /><SortTh v-model="sort" k="created_at" label="登録日" first="desc" /><th scope="col"><span class="sr-only">操作</span></th></tr></thead>
        <tbody>
          <template v-for="t in shown" :key="t.id">
            <tr :class="{ on: openId === t.id }">
              <td class="nm" :title="t.name"><RouterLink :to="`/p/${pid}/t/${t.id}`">{{ t.name }}</RouterLink><span v-if="t.discord_channel_id" class="badge dc">Discord</span></td>
              <td class="r num">{{ num(t.prize_count) }}</td>
              <td class="r num">{{ num(t.total_pt_spent) }}</td>
              <td><span v-if="unopened(t)" class="badge">未開封</span><span v-else-if="t.prize_count" class="small muted">開封済み</span></td>
              <td class="num">{{ dateText(t.created_at) }}</td>
              <td class="r">
                <button v-if="bot" class="btn icon quiet" type="button" :aria-label="`${t.name} の Discord の送信先`" :aria-expanded="openId === t.id" :aria-controls="`dp-${t.id}`" @click="toggleRow(t)"><Icon name="mail" /></button>
                <button class="btn icon quiet" type="button" :aria-label="`${t.name} の受け取りリンクをコピー`" @click="copy(t)"><Icon name="link" /></button>
              </td>
            </tr>
            <tr v-if="bot && openId === t.id" :id="`dp-${t.id}`"><td colspan="6"><div class="stack">
              <DiscordPick v-model="rowPick" :can-create="!!dstate?.can_create" :name="t.name" :current="t.discord_channel_id ?? null" :current-guild="pguild" />
              <p v-if="rowErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ rowErr }}</p>
              <div class="row">
                <button class="btn primary" type="button" :disabled="rowBusy || rowSame(t)" @click="saveRow(t)">保存</button>
                <button class="btn quiet" type="button" @click="openId = null">閉じる</button>
              </div>
            </div></td></tr>
          </template>
        </tbody>
      </table>
    </div>
    <p v-else-if="wide && active.length" class="small muted">該当なし</p>
    <ul v-else-if="shown.length" class="list">
      <li v-for="t in shown" :key="t.id" class="tg">
        <RouterLink class="item grow" :to="`/p/${pid}/t/${t.id}`">
          <span class="grow"><span class="title">{{ t.name }}</span>
            <span class="sub num">景品 {{ num(t.prize_count) }} · {{ num(t.total_pt_spent) }}pt · {{ dateText(t.created_at) }}</span></span>
          <span v-if="t.discord_channel_id" class="badge" title="Discord の送信先あり">Discord</span>
          <span v-if="unopened(t)" class="badge">未開封</span>
        </RouterLink>
        <button v-if="bot" class="btn icon quiet" type="button" :aria-label="`${t.name} の Discord の送信先`" :aria-expanded="openId === t.id" :aria-controls="`dp-${t.id}`" @click="toggleRow(t)"><Icon name="mail" /></button>
        <button class="btn icon quiet" type="button" :aria-label="`${t.name} の受け取りリンクをコピー`" @click="copy(t)"><Icon name="link" /></button>
        <div v-if="bot && openId === t.id" :id="`dp-${t.id}`" class="rowpick stack">
          <DiscordPick v-model="rowPick" :can-create="!!dstate?.can_create" :name="t.name" :current="t.discord_channel_id ?? null" :current-guild="pguild" />
          <p v-if="rowErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ rowErr }}</p>
          <div class="row">
            <button class="btn primary" type="button" :disabled="rowBusy || rowSame(t)" @click="saveRow(t)">保存</button>
            <button class="btn quiet" type="button" @click="openId = null">閉じる</button>
          </div>
        </div>
      </li>
    </ul>
    <div v-else-if="!q && !nFilters && !active.length" class="empty"><Icon name="users" /><p>参加者なし</p></div>
    <p v-else class="small muted">該当なし</p>


    <footer v-if="wide && active.length" class="statusbar num" aria-label="参加者の状態"><span>{{ num(active.length) }} 人</span><span :class="{ warn: unopenedCount }">未開封 {{ num(unopenedCount) }}</span><span>{{ num(ptTotal) }}pt</span><span>アーカイブ {{ num(archived.length) }}</span></footer>
    <details v-if="archived.length" class="fold arch">
      <summary>アーカイブ済み<span class="val num">{{ archived.length }} 人</span></summary>
      <ul class="list body-list">
        <li v-for="t in archived" :key="t.id" class="item">
          <span class="grow"><span class="title">{{ t.archived_name ?? t.name }}</span>
            <span class="sub num">景品 {{ num(t.prize_count) }}<template v-if="t.archived_at"> · {{ dateText(t.archived_at) }} にアーカイブ</template></span></span>
        </li>
      </ul>
    </details>
  </section>
</template>

<style scoped>
.tg { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-1); padding-right: var(--space-2); }
.rowpick { flex-basis: 100%; padding: 0 var(--space-3) var(--space-3); }
.tg .item { min-width: 0; }
.end { align-items: flex-end; }
.check { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; }
.dc { margin-left: var(--space-2); }
.dp { margin-top: var(--space-3); }
.hits { list-style: none; margin: var(--space-2) 0 0; padding: var(--space-1) 0; max-height: 280px; overflow-y: auto; border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-card); }
.hit { display: flex; align-items: center; gap: var(--space-2); width: 100%; min-height: 44px; padding: 0 var(--space-4); text-align: left; background: none; border: 0; font: inherit; font-weight: 600; color: var(--color-foreground); cursor: pointer; }
.hit:focus-visible { background: var(--color-muted); }
@media (hover: hover) and (pointer: fine) { .hit:hover { background: var(--color-muted); } }
.hsub { margin-left: var(--space-2); font-size: var(--text-sm); font-weight: 400; color: var(--color-muted-foreground); }
.hit .add { display: inline-flex; align-items: center; gap: 2px; color: var(--color-primary-text); }
.sk { display: block; height: 16px; width: 50%; }
.arch { border-radius: var(--radius-lg); margin-top: var(--space-4); }
.tfilter { border-radius: var(--radius-lg); }
.tf-in { flex-wrap: wrap; column-gap: var(--space-6); padding: 0 var(--space-4) var(--space-2); }
.body-list { border-radius: 0; border-left: 0; border-right: 0; border-bottom: 0; }
.addbox { gap: var(--space-2); max-width: 720px; padding-bottom: var(--space-4); border-bottom: 1px solid var(--color-border); margin-bottom: var(--space-2); }
</style>
