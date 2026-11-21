<script setup lang="ts">
// 配信者全体のリスナー（人、D1）。同じ名前の人は並ぶだけで、まとめるのは人の画面から配信者が選ぶ。
import { computed, onMounted, ref } from 'vue'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type Person } from '../../api/index.ts'
import { nameKey, searchNames } from '../../domain/names.ts'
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
.sk.row { display: block; width: 60%; height: 20px; }
</style>
