<script setup lang="ts">
// 配信者全体のリスナー（人、D1）。同じ名前の人は並ぶだけで、まとめるのは人の画面から配信者が選ぶ。
import { computed, onMounted, ref } from 'vue'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import DiscordPick from '../../components/account/DiscordPick.vue'
import { api, type DiscordForTarget, type DiscordState, type Person } from '../../api/index.ts'
import { nameKey, sameName, searchNames } from '../../domain/names.ts'
import { errText, num } from '../../components/account/util.ts'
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
  if (samePerson.value) { addErr.value = `「${samePerson.value.name}」と同じ名前のリスナーがいます`; return }
  const d = bot.value ? dpick.value : null
  if (d && 'channel_id' in d && !d.channel_id) { addErr.value = '送り先のチャンネルを選んでください'; return }
  adding.value = true
  try {
    const p = await api.createPerson(newName.value, d)
    people.value = [p, ...(people.value ?? [])]; newName.value = ''; dpick.value = null
    toast(`${p.name} を足しました`)
  } catch (e) { addErr.value = errText(e, '足せませんでした') } finally { adding.value = false }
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
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/p" label="プロジェクトへ" />
      <h1>リスナー</h1>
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
        <label class="field grow">リスナーを足す
          <input v-model="newName" maxlength="40" autocomplete="off" enterkeyhint="done" :aria-invalid="!!addErr" aria-describedby="add-err" @input="addErr = ''" />
        </label>
        <button class="btn" type="submit" :disabled="adding">足す</button>
      </form>
      <DiscordPick v-if="bot" v-model="dpick" class="dp" :can-create="!!dstate?.can_create" :name="newName" />
      <p id="add-err" class="err" role="alert"><template v-if="addErr"><Icon name="alert" size="sm" />{{ addErr }}<RouterLink v-if="samePerson" class="open" :to="`/listeners/${samePerson.id}`">{{ samePerson.name }} を開く</RouterLink></template></p>
      <ul v-if="shown.length" class="list">
        <li v-for="p in shown" :key="p.id">
          <RouterLink class="item" :to="`/listeners/${p.id}`">
            <span class="grow"><span class="title">{{ p.name }}</span><span class="sub num">{{ where(p) }} · {{ num(p.total_pt_spent) }}pt</span></span>
            <span v-if="p.discord_channel_id" class="badge">Discord</span>
            <Icon name="chevron" />
          </RouterLink>
        </li>
      </ul>
      <div v-else-if="!q" class="empty"><Icon name="users" /><p>リスナーがいません</p></div>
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
.open { margin-left: var(--space-2); }
.sk.row { display: block; width: 60%; height: 20px; }
</style>
