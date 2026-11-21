<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useWide } from '../../composables/wide.ts'
import Icon from '../Icon.vue'
import DiscordPick from './DiscordPick.vue'
import { nameKey, sameName, searchNames } from '../../domain/names.ts'
import { api, type DiscordForTarget, type DiscordState, type Target } from '../../api/index.ts'
import { copyText, toast } from '../../toast.ts'
import { dateText, errText, num } from './util.ts'

const props = defineProps<{ pid: number }>()
const wide = useWide()
const sort = ref<'new' | 'name' | 'pt' | 'prizes'>('new')
const onlyUnopened = ref(false)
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
    toast(r.discord_channel_id ? `${t.name} の送り先を付けました` : `${t.name} の送り先を外しました`)
  } catch (e) { rowErr.value = errText(e, '変えられませんでした') } finally { rowBusy.value = false }
}

onMounted(async () => {
  api.discordState(props.pid).then((d) => (dstate.value = d)).catch(() => (dstate.value = null))
  try {
    const [ts, h] = await Promise.all([api.listTargets(props.pid, true), api.history(props.pid, { page_size: 200 })])
    all.value = ts
    for (const r of h.items) if (!lastRoll.value.has(r.target_id)) lastRoll.value.set(r.target_id, r.rolled_at)
  } catch (e) { all.value = []; toast(errText(e, 'リスナーを読めませんでした')) }
})
const active = computed(() => (all.value ?? []).filter((t) => !t.is_archived))
const archived = computed(() => (all.value ?? []).filter((t) => t.is_archived))
const shown = computed(() => {
  let list = nameKey(q.value) ? searchNames(active.value, q.value) : [...active.value]
  if (onlyUnopened.value) list = list.filter((t) => unopened(t))
  if (sort.value === 'name') list.sort((a, b) => nameKey(a.name).localeCompare(nameKey(b.name), 'ja'))
  else if (sort.value === 'pt') list.sort((a, b) => b.total_pt_spent - a.total_pt_spent)
  else if (sort.value === 'prizes') list.sort((a, b) => b.prize_count - a.prize_count)
  return list
})
const unopenedCount = computed(() => active.value.filter((t) => unopened(t)).length)
const ptTotal = computed(() => active.value.reduce((a, t) => a + t.total_pt_spent, 0))
// 景品があって、最後に引いた後に受け取りページを開いていない
const unopened = (t: Target) => {
  if (!t.prize_count) return false
  const r = lastRoll.value.get(t.id)
  return !t.receive_last_opened_at || (!!r && t.receive_last_opened_at < r)
}

async function add() {
  error.value = ''
  if (!nameKey(name.value)) { error.value = '名前を入れてください'; return }
  // 空白・全角半角・大文字小文字だけ違う名前は同じ人として止める（サーバーでも止める）
  const same = sameName(active.value, name.value)
  if (same) { error.value = `「${same.name}」と同じ名前のリスナーがいます`; q.value = same.name; return }
  const d = bot.value ? dpick.value : null
  if (d && 'channel_id' in d && !d.channel_id) { error.value = '送り先のチャンネルを選んでください'; return }
  busy.value = true
  try {
    const t = await api.createTarget(props.pid, name.value, d)
    all.value = [t, ...(all.value ?? [])]; name.value = ''; dpick.value = null
    toast(t.discord_channel_id ? `${t.name} を足して、Discord の送り先を付けました` : `${t.name} を足しました`)
  } catch (e) { error.value = errText(e, '足せませんでした') } finally { busy.value = false }
}
async function copy(t: Target) {
  toast(t.dl_url && (await copyText(t.dl_url)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした')
}
</script>

<template>
  <section class="section" aria-labelledby="tg-h">
    <h2 id="tg-h" class="sr-only">リスナー</h2>
    <div v-if="wide && active.length" class="tools">
      <label class="field q">名前で探す<input v-model="q" type="search" autocomplete="off" /></label>
      <div class="row sorts">
        <label class="field">並び<select v-model="sort"><option value="new">新しい順</option><option value="name">名前</option><option value="pt">pt が多い</option><option value="prizes">景品が多い</option></select></label>
        <label class="check"><input v-model="onlyUnopened" type="checkbox" />未開封だけ</label>
      </div>
    </div>
    <label v-else-if="active.length > 8" class="field">探す<input v-model="q" type="search" autocomplete="off" /></label>
    <ul v-if="all == null" class="list" aria-busy="true" aria-label="読み込み中"><li v-for="i in 3" :key="i" class="item"><span class="sk" /></li></ul>
    <div v-else-if="wide && shown.length" class="tablewrap">
      <table class="tbl">
        <caption class="sr-only">リスナー</caption>
        <thead><tr><th scope="col">名前</th><th scope="col" class="r">景品</th><th scope="col" class="r">pt</th><th scope="col">受け取り</th><th scope="col">登録日</th><th scope="col"><span class="sr-only">操作</span></th></tr></thead>
        <tbody>
          <template v-for="t in shown" :key="t.id">
            <tr :class="{ on: openId === t.id }">
              <td class="nm"><RouterLink :to="`/p/${pid}/t/${t.id}`">{{ t.name }}</RouterLink><span v-if="t.discord_channel_id" class="badge dc">Discord</span></td>
              <td class="r num">{{ num(t.prize_count) }}</td>
              <td class="r num">{{ num(t.total_pt_spent) }}</td>
              <td><span v-if="unopened(t)" class="badge">未開封</span><span v-else-if="t.prize_count" class="small muted">開いた</span></td>
              <td class="num">{{ dateText(t.created_at) }}</td>
              <td class="r">
                <button v-if="bot" class="btn icon quiet" type="button" :aria-label="`${t.name} の Discord の送り先`" :aria-expanded="openId === t.id" :aria-controls="`dp-${t.id}`" @click="toggleRow(t)"><Icon name="mail" /></button>
                <button class="btn icon quiet" type="button" :aria-label="`${t.name} の受け取りリンクをコピー`" @click="copy(t)"><Icon name="link" /></button>
              </td>
            </tr>
            <tr v-if="bot && openId === t.id" :id="`dp-${t.id}`"><td colspan="6"><div class="stack">
              <DiscordPick v-model="rowPick" :pid="pid" :can-create="!!dstate?.can_create" :name="t.name" :current="t.discord_channel_id ?? null" />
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
    <p v-else-if="wide && active.length" class="small muted">見つかりません</p>
    <ul v-else-if="shown.length" class="list">
      <li v-for="t in shown" :key="t.id" class="tg">
        <RouterLink class="item grow" :to="`/p/${pid}/t/${t.id}`">
          <span class="grow"><span class="title">{{ t.name }}</span>
            <span class="sub num">景品 {{ num(t.prize_count) }} · {{ num(t.total_pt_spent) }}pt · {{ dateText(t.created_at) }}</span></span>
          <span v-if="t.discord_channel_id" class="badge" title="Discord の送り先あり">Discord</span>
          <span v-if="unopened(t)" class="badge">未開封</span>
        </RouterLink>
        <button v-if="bot" class="btn icon quiet" type="button" :aria-label="`${t.name} の Discord の送り先`" :aria-expanded="openId === t.id" :aria-controls="`dp-${t.id}`" @click="toggleRow(t)"><Icon name="mail" /></button>
        <button class="btn icon quiet" type="button" :aria-label="`${t.name} の受け取りリンクをコピー`" @click="copy(t)"><Icon name="link" /></button>
        <div v-if="bot && openId === t.id" :id="`dp-${t.id}`" class="rowpick stack">
          <DiscordPick v-model="rowPick" :pid="pid" :can-create="!!dstate?.can_create" :name="t.name" :current="t.discord_channel_id ?? null" />
          <p v-if="rowErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ rowErr }}</p>
          <div class="row">
            <button class="btn primary" type="button" :disabled="rowBusy || rowSame(t)" @click="saveRow(t)">保存</button>
            <button class="btn quiet" type="button" @click="openId = null">閉じる</button>
          </div>
        </div>
      </li>
    </ul>
    <div v-else-if="!q" class="empty"><Icon name="users" /><p>リスナーがいません</p></div>
    <p v-else class="small muted">見つかりません</p>

    <form class="row end" novalidate @submit.prevent="add">
      <label class="field grow">リスナーを足す
        <input v-model="name" maxlength="40" autocomplete="off" enterkeyhint="done" :aria-invalid="!!error" aria-describedby="tg-err" @input="error = ''" />
      </label>
      <button class="btn" type="submit" :disabled="busy">足す</button>
    </form>
    <DiscordPick v-if="bot" v-model="dpick" class="dp" :pid="pid" :can-create="!!dstate?.can_create" :name="name" />
    <p id="tg-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>

    <footer v-if="wide && active.length" class="statusbar num" aria-label="リスナーの状態"><span>{{ num(active.length) }} 人</span><span :class="{ warn: unopenedCount }">未開封 {{ num(unopenedCount) }}</span><span>{{ num(ptTotal) }}pt</span><span>アーカイブ {{ num(archived.length) }}</span></footer>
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
.sk { display: block; height: 16px; width: 50%; }
.arch { border-radius: var(--radius-lg); margin-top: var(--space-4); }
.body-list { border-radius: 0; border-left: 0; border-right: 0; border-bottom: 0; }
</style>
