<script setup lang="ts">
// イベントの中の参加者。新しいデザインのモック（members.js の viewMembers、2026-11-28）の形: 追加のカード・名簿のカード（検索・並べ替え・絞り込み・行）・アーカイブのカード
import { sortBy } from '../../domain/sort.ts'
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import DiscordPick from './DiscordPick.vue'
import { nameKey, sameName, searchNames } from '../../domain/names.ts'
import { api, type DiscordForTarget, type DiscordState, type Person, type Target } from '../../api/index.ts'
import { copyText, toast } from '../../toast.ts'
import { dateText, errText, num } from './util.ts'
import { activeCount, filterTargets, loadFilters, saveFilters } from '../../domain/targetFilters.ts'

const props = defineProps<{ pid: number }>()
const sort = ref('created_at:desc') // 並べ替えの選択（モック 2026-11-28 の名簿と同じく表でなく行の一覧）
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
// Bot をつないだイベントだけ、作るときに送り先を選べる（#114）
const dstate = ref<DiscordState | null>(null)
const dpick = ref<DiscordForTarget | null>(null)
const bot = computed(() => !!dstate.value?.enabled && !!dstate.value.guild)
// このイベントが結果を送るサーバー（2026-11-23 案 A）。送り先を選ぶときの最初のサーバー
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

// 足す欄は共通の名簿（全部のイベントのリスナー）から探す（2026-11-22）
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

// 名簿の人: もう参加者／ほかのイベントだけ。打った名前で全員から探す
const here = computed(() => new Set(active.value.map((t) => t.listener_id).filter((x) => x != null)))
const hits = computed(() => (nameKey(name.value) ? searchNames(people.value, name.value).slice(0, 8) : []))
const exactPerson = computed(() => sameName(people.value, name.value))
const where = (p: Person) => (here.value.has(p.id) ? '参加者' : p.project_ids.map((x) => projectNames.value.get(x)).filter(Boolean).join('・') || 'ほかのイベント')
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
    <div class="pe-stack">
      <section class="card" aria-labelledby="tg-add-h">
        <div class="card-h"><h2 id="tg-add-h">参加者を追加</h2></div>
        <div class="card-b pe-stack-md">
          <form class="pe-addrow" novalidate @submit.prevent="add">
            <label class="field grow">名前
              <input v-model="name" type="search" maxlength="40" autocomplete="off" enterkeyhint="done" placeholder="名前を入力" :aria-invalid="!!error" aria-describedby="tg-hint tg-err" @input="error = ''" />
            </label>
            <button class="btn primary" type="submit" :disabled="busy"><Icon name="plus" size="sm" />{{ exactPerson ? '追加' : nameKey(name) ? '作成して追加' : '追加' }}</button>
          </form>
          <p id="tg-hint" class="hint">名簿にいる人はそのまま参加し、いない名前は名簿に作成して参加します。</p>
          <ul v-if="hits.length" class="pe-rows pe-box" aria-label="名簿で見つかった参加者">
            <li v-for="p in hits" :key="p.id" class="pe-rowbtn">
              <button class="pe-link" type="button" :disabled="busy" @click="join(p)">
                <span class="pe-main"><span class="pe-title">{{ p.name }} さん</span><span class="pe-sub">{{ where(p) }}</span></span>
                <span v-if="here.has(p.id)" class="pe-tag">参加中</span><span v-else class="pe-tag hot"><Icon name="plus" size="sm" />追加</span>
              </button>
            </li>
          </ul>
          <DiscordPick v-if="bot" v-model="dpick" :can-create="!!dstate?.can_create" :name="name" :current-guild="pguild" />
          <p id="tg-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
        </div>
      </section>

      <section class="card" aria-labelledby="tg-l-h">
        <div class="card-h"><h2 id="tg-l-h">このイベントの参加者</h2><span v-if="all" class="pe-count">{{ num(active.length) }} 人 · 未開封 {{ num(unopenedCount) }} · {{ num(ptTotal) }}pt</span></div>
        <div v-if="active.length" class="toolbar" role="search" aria-label="参加者の絞り込み">
          <label class="field">名前で検索<input v-model="q" type="search" autocomplete="off" enterkeyhint="search" /></label>
          <label class="field pe-sort">並べ替え
            <select v-model="sort"><option value="created_at:desc">追加した日の新しい順</option><option value="name:asc">名前順</option><option value="prizes:desc">景品の多い順</option><option value="pt:desc">使った pt の多い順</option><option value="opened:asc">未開封を先に</option></select>
          </label>
          <fieldset class="pe-tbfit"><legend>絞り込み<span v-if="nFilters + (onlyUnopened ? 1 : 0)" class="num"> · {{ num(nFilters + (onlyUnopened ? 1 : 0)) }} 件</span></legend>
            <div class="pe-tabs">
              <label class="fchip"><input v-model="onlyUnopened" type="checkbox" />未開封だけ</label>
              <label class="fchip"><input v-model="filters.pt" type="checkbox" />pt の残高がある人</label>
              <label class="fchip"><input v-model="filters.real" type="checkbox" />リアグが当たった人</label>
            </div>
          </fieldset>
        </div>
        <ul v-if="all == null" class="pe-rows" aria-busy="true" aria-label="読み込み中"><li v-for="i in 3" :key="i"><span class="pe-sk pe-w60" /></li></ul>
        <ul v-else-if="shown.length" class="pe-rows">
          <li v-for="t in shown" :key="t.id" class="pe-rowbtn pe-wrap">
            <RouterLink class="pe-link" :to="`/p/${pid}/t/${t.id}`">
              <span class="pe-main"><span class="pe-title">{{ t.name }} さん</span>
                <span class="pe-sub num">景品 {{ num(t.prize_count) }} 件 · 使った {{ num(t.total_pt_spent) }}pt · 追加した日 {{ dateText(t.created_at) }}</span></span>
              <span v-if="t.discord_channel_id" class="pe-tag">Discord</span>
              <span v-if="unopened(t)" class="pe-tag hot">未開封</span>
              <Icon name="chevron" size="sm" />
            </RouterLink>
            <span class="pe-ops">
              <button v-if="bot" class="btn icon quiet" type="button" :aria-label="`${t.name} の Discord の送り先`" :aria-expanded="openId === t.id" :aria-controls="`dp-${t.id}`" @click="toggleRow(t)"><Icon name="mail" /></button>
              <button class="btn icon quiet" type="button" :aria-label="`${t.name} の受け取りリンクをコピー`" @click="copy(t)"><Icon name="link" /></button>
            </span>
            <div v-if="bot && openId === t.id" :id="`dp-${t.id}`" class="pe-open pe-stack-md">
              <DiscordPick v-model="rowPick" :can-create="!!dstate?.can_create" :name="t.name" :current="t.discord_channel_id ?? null" :current-guild="pguild" />
              <p v-if="rowErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ rowErr }}</p>
              <div class="pe-act">
                <button class="btn primary" type="button" :disabled="rowBusy || rowSame(t)" @click="saveRow(t)">保存</button>
                <button class="btn quiet" type="button" @click="openId = null">閉じる</button>
              </div>
            </div>
          </li>
        </ul>
        <div v-else-if="!active.length" class="pe-empty"><Icon name="users" /><p class="small muted">まだ参加者がいません。上の欄から追加するか、ガチャ実行画面でその場で追加できます。</p></div>
        <div v-else class="card-b"><p class="small muted">{{ nameKey(q) ? `「${q.trim()}」に当てはまる参加者はいません。` : 'この絞り込みに当てはまる参加者はいません。' }}</p></div>
      </section>

      <section v-if="archived.length" class="card" aria-labelledby="tg-ar-h">
        <div class="card-h"><h2 id="tg-ar-h">アーカイブした参加者</h2><span class="pe-count">{{ num(archived.length) }} 人</span></div>
        <ul class="pe-rows">
          <li v-for="t in archived" :key="t.id">
            <span class="pe-main"><span class="pe-title">{{ t.archived_name ?? t.name }} さん</span>
              <span class="pe-sub num">景品 {{ num(t.prize_count) }} 件<template v-if="t.archived_at"> · {{ dateText(t.archived_at) }} にアーカイブ</template></span></span>
          </li>
        </ul>
      </section>
    </div>
  </section>
</template>
