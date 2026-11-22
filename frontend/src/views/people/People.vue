<script setup lang="ts">
// 配信者全体のリスナー（人、D1）。同じ名前の人は並ぶだけで、まとめるのは人の画面から配信者が選ぶ。
import { computed, onMounted, ref } from 'vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import DiscordPick from '../../components/account/DiscordPick.vue'
import { api, type DiscordForTarget, type DiscordState, type Person } from '../../api/index.ts'
import { nameKey, sameName, searchNames } from '../../domain/names.ts'
import { errText, num } from '../../components/account/util.ts'
import { fromLocalInput, localInput, shortText } from '../../domain/ptEntries.ts'
import type { PtBulkResult } from '../../api/index.ts'
import { toast } from '../../toast.ts'

const people = ref<Person[] | null>(null)
const archived = ref<Person[]>([])
const projects = ref(new Map<number, string>())
const loadErr = ref<unknown>(null)
const q = ref('')
const sort = ref<'name' | 'pt' | 'new'>('name')

async function load() {
  try {
    const [all, ps] = await Promise.all([api.listPeople(true), api.myProjects()])
    people.value = all.filter((p) => !p.is_archived); archived.value = all.filter((p) => p.is_archived)
    projects.value = new Map(ps.map((p) => [p.id, p.name]))
  } catch (e) { loadErr.value = e }
}
onMounted(load)

// 足す（2026-11-22）: 名前だけで共通の名簿に。どのプロジェクトにも参加させない。同じ名前の人がいれば止めてその人を開けるようにする
const newName = ref('')
const addErr = ref('')
const adding = ref(false)
const dstate = ref<DiscordState | null>(null)
const dpick = ref<DiscordForTarget | null>(null)
const bot = computed(() => !!dstate.value?.enabled && !!dstate.value.guild)
api.discordState().then((d) => (dstate.value = d)).catch(() => (dstate.value = null))
const samePerson = computed(() => (nameKey(newName.value) ? sameName(people.value ?? [], newName.value) : null))
async function add() {
  addErr.value = ''
  if (!nameKey(newName.value)) { addErr.value = '名前を入れてください'; return }
  if (samePerson.value) { addErr.value = `「${samePerson.value.name}」と同じ名前のメンバーがいます`; return }
  const d = bot.value ? dpick.value : null
  if (d && 'channel_id' in d && !d.channel_id) { addErr.value = '送り先のチャンネルを選んでください'; return }
  adding.value = true
  try {
    const p = await api.createPerson(newName.value, d)
    people.value = [p, ...(people.value ?? [])]; newName.value = ''; dpick.value = null
    toast(`${p.name} を追加しました`)
  } catch (e) { addErr.value = errText(e, '追加できませんでした') } finally { adding.value = false }
}

// まとめて登録（A-3）: 1 行「名前 pt」。名前は検索と同じ比べ方でサーバーが当てる。当たらない行は登録せず行ごとに出す
const bulkText = ref('')
const bulkAt = ref(localInput())
const bulkMemo = ref('')
const bulkBusy = ref(false)
const bulkRes = ref<PtBulkResult | null>(null)
async function addBulk() {
  const when = fromLocalInput(bulkAt.value)
  if (!bulkText.value.trim() || !when) return
  bulkBusy.value = true
  try {
    const r = await api.ptBulk({ text: bulkText.value, occurred_at: when, memo: bulkMemo.value.trim() || null })
    bulkRes.value = r
    if (r.added.length) toast(`${num(r.added.length)} 件を登録しました`)
    // 登録できなかった行だけ欄に残す（直してもう一度押せる）
    const bad = new Set(r.errors.map((e) => e.line))
    bulkText.value = bulkText.value.split(/\r?\n/).filter((_, i) => bad.has(i + 1)).join('\n')
    await load()
  } catch (e) { toast(errText(e, '登録できませんでした')) } finally { bulkBusy.value = false }
}

const shown = computed(() => {
  const list = people.value ?? []
  const hit = nameKey(q.value) ? searchNames(list, q.value) : [...list]
  if (sort.value === 'pt') hit.sort((a, b) => b.total_pt_spent - a.total_pt_spent)
  else if (sort.value === 'new') hit.sort((a, b) => b.id - a.id)
  else if (!nameKey(q.value)) hit.sort((a, b) => nameKey(a.name).localeCompare(nameKey(b.name), 'ja'))
  return hit
})
const where = (p: Person) => (p.project_ids.length > 1 ? `${p.project_ids.length} プロジェクト` : projects.value.get(p.project_ids[0]) ?? '参加なし')
async function restore(p: Person) {
  try { await api.restorePerson(p.id); toast(`${p.name} さんを戻しました`); await load() } catch (e) { toast(errText(e, '戻せませんでした')) }
}
</script>

<template>
  <main id="main" class="page has-nav" tabindex="-1">
    <header class="bar">
      <h1>メンバー</h1>
    </header>
    <LoadError v-if="loadErr" :error="loadErr" />
    <ul v-else-if="people == null" class="list" aria-busy="true" aria-label="読み込み中"><li v-for="i in 3" :key="i" class="item"><span class="sk row" /></li></ul>
    <template v-else>
      <div class="tools">
        <label class="field grow">名前で探す<span class="muted num small"> {{ num(people.length) }} 人</span>
          <input v-model="q" type="search" autocomplete="off" enterkeyhint="search" />
        </label>
        <label class="field sort">並び
          <select v-model="sort"><option value="name">名前</option><option value="pt">pt が多い</option><option value="new">新しい</option></select>
        </label>
      </div>
      <form class="add" novalidate @submit.prevent="add">
        <label class="field grow">メンバーを追加
          <input v-model="newName" maxlength="40" autocomplete="off" enterkeyhint="done" :aria-invalid="!!addErr" aria-describedby="add-err" @input="addErr = ''" />
        </label>
        <button class="btn" type="submit" :disabled="adding">追加</button>
      </form>
      <DiscordPick v-if="bot" v-model="dpick" class="dp" :can-create="!!dstate?.can_create" :name="newName" />
      <p id="add-err" class="err" role="alert"><template v-if="addErr"><Icon name="alert" size="sm" />{{ addErr }}<RouterLink v-if="samePerson" class="open" :to="`/listeners/${samePerson.id}`">{{ samePerson.name }} を開く</RouterLink></template></p>
      <details class="fold bulk">
        <summary>pt をまとめて登録</summary>
        <form class="body" novalidate @submit.prevent="addBulk">
          <label class="field">1 行に 名前 と pt<textarea v-model="bulkText" rows="5" autocomplete="off" spellcheck="false" /></label>
          <div class="row end">
            <label class="field at">日時<input v-model="bulkAt" type="datetime-local" required /></label>
            <label class="field grow">メモ<input v-model="bulkMemo" maxlength="200" autocomplete="off" /></label>
            <button class="btn" type="submit" :disabled="bulkBusy || !bulkText.trim()">登録</button>
          </div>
          <div role="status"><ul v-if="bulkRes && (bulkRes.errors.length || bulkRes.short.length)" class="small bulk-out">
            <li v-for="e in bulkRes.errors" :key="`e${e.line}`" class="err"><Icon name="alert" size="sm" /><span class="num">{{ e.line }} 行目</span> {{ e.text }} · {{ e.reason }}</li>
            <li v-for="x in bulkRes.short" :key="`s${x.listener_id}`" class="muted">{{ x.name }} · {{ shortText(x.short) }}</li>
          </ul></div>
        </form>
      </details>
      <ul v-if="shown.length" class="list">
        <li v-for="p in shown" :key="p.id">
          <RouterLink class="item" :to="`/listeners/${p.id}`">
            <span class="grow"><span class="title">{{ p.name }}</span><span class="sub num">{{ where(p) }} · {{ num(p.total_pt_spent) }}pt</span></span>
            <span v-if="p.discord_channel_id" class="badge">Discord</span>
            <Icon name="chevron" />
          </RouterLink>
        </li>
      </ul>
      <div v-else-if="!q" class="empty"><Icon name="users" /><p>メンバーがいません</p></div>
      <p v-else class="small muted">見つかりません</p>

      <details v-if="archived.length" class="fold">
        <summary>アーカイブ<span class="val num">{{ archived.length }} 人</span></summary>
        <ul class="list body-list">
          <li v-for="p in archived" :key="p.id" class="item">
            <span class="grow"><RouterLink class="title" :to="`/listeners/${p.id}`">{{ p.name }}</RouterLink><span class="sub num">{{ num(p.total_pt_spent) }}pt</span></span>
            <button class="btn quiet" type="button" @click="restore(p)">戻す</button>
          </li>
        </ul>
      </details>
    </template>
  </main>
</template>

<style scoped>
.tools { display: flex; gap: var(--space-3); align-items: end; }
.sort { flex: none; width: 128px; }
.add { display: flex; gap: var(--space-2); align-items: flex-end; margin-top: var(--space-3); }
.dp { margin-top: var(--space-2); }
.bulk { margin-bottom: var(--space-3); border-radius: var(--radius-lg); }
.bulk .at { flex: none; }
.bulk-out { display: grid; gap: var(--space-1); margin: 0; padding: 0; list-style: none; overflow-wrap: anywhere; }
.open { margin-left: var(--space-2); }
.sk.row { display: block; width: 60%; height: 20px; }
</style>
