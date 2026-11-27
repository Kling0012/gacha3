<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import AccountMenu from '../../components/AccountMenu.vue'
import { api, type Project, type ProjectDoc } from '../../api/index.ts'
import { ready, snapshot, ws } from '../../store/workspace.ts'
import { user } from '../../store/session.ts'
import { toast } from '../../toast.ts'
import { errText, num } from '../../components/account/util.ts'
import { importedProject, rememberImport } from '../../domain/imported.ts'

const router = useRouter()
// 多いときの一覧（#352）: 探す・並べ替え・開催中／アーカイブ・ピン留めを先に・30 件ずつ
type Sort = 'used' | 'created' | 'name'
const SORTS: { v: Sort; label: string }[] = [{ v: 'used', label: '最近使った順' }, { v: 'created', label: '作成順' }, { v: 'name', label: '名前順' }]
const SORT_KEY = 'gacha3-project-sort'
const PAGE = 30
const saved = localStorage.getItem(SORT_KEY) as Sort | null
const sort = ref<Sort>(SORTS.some((x) => x.v === saved) ? saved! : 'used')
const view = ref<'active' | 'archived'>('active')
const pq = ref('')
// 読んだ分だけ（さらに表示で足す）。null は読み込み中
const projects = ref<Project[] | null>(null)
const total = ref(0)
const counts = ref({ active: 0, archived: 0 })
const all = computed(() => counts.value.active + counts.value.archived)
const more = ref(false)
let seq = 0
async function load(reset = true) {
  const my = ++seq
  const page = reset ? 1 : Math.floor((projects.value?.length ?? 0) / PAGE) + 1
  if (reset) loadErr.value = null; else more.value = true
  try {
    const r = await api.myProjectsPage({ q: pq.value.trim() || undefined, status: view.value, sort: sort.value, page, page_size: PAGE })
    if (my !== seq) return
    projects.value = reset ? r.projects : [...(projects.value ?? []), ...r.projects]
    total.value = r.total; counts.value = r.status_counts
    // アーカイブが無くなったら開催中に戻す
    if (view.value === 'archived' && !r.status_counts.archived) view.value = 'active'
  } catch (e) { if (my === seq) { if (reset) loadErr.value = e; else toast(errText(e, '読み込めませんでした')) } } finally { if (my === seq) more.value = false }
}
watch(sort, (v) => { localStorage.setItem(SORT_KEY, v); void load() })
watch(view, () => void load())
let qTimer: ReturnType<typeof setTimeout> | undefined
watch(pq, () => { clearTimeout(qTimer); qTimer = setTimeout(() => void load(), 250) })
// ピン留めはその場で印だけ変える（並びは次に読んだときに変わる。押した行が動かないように）
async function togglePin(p: Project) {
  const v = !p.pinned
  p.pinned = v
  try { await api.updateProject(p.id, { pinned: v }) } catch (e) { p.pinned = !v; toast(errText(e, '変更できませんでした')) }
}
const loadErr = ref<unknown>(null)
const creating = ref(false)
const name = ref('')
const error = ref('')
const busy = ref(false)
const nameEl = ref<HTMLInputElement>()
const importedId = computed(() => (user.value ? importedProject(localStorage, user.value.id) : null))
// 取り込んだ先がまだあれば「開く」にする（消していたらまた取り込める）。一覧は 30 件ずつなので別に確かめる
const imported = ref<Project | null>(null)

onMounted(async () => {
  await load()
  if (importedId.value != null) imported.value = await api.getProject(importedId.value).catch(() => null)
})

async function openCreate() {
  creating.value = true
  await nextTick()
  nameEl.value?.focus()
}
async function create() {
  error.value = ''
  if (!name.value.trim()) { error.value = '名前を入力してください'; nameEl.value?.focus(); return }
  busy.value = true
  try {
    const p = await api.createProject({ name: name.value })
    router.push(`/p/${p.id}`)
  } catch (e) { error.value = errText(e, '作成できませんでした') } finally { busy.value = false }
}
// 書き出したファイルを新しいプロジェクトとして取り込む（参加者・記録は入っていて、選んだときだけ）
const doc = ref<ProjectDoc | null>(null)
const docName = ref('')
const imPeople = ref(false)
const imRecords = ref(false)
const imErr = ref('')
async function pickDoc(e: Event) {
  imErr.value = ''; doc.value = null
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  try {
    const d = JSON.parse(await f.text())
    if (d?.format !== 'gacha3-project') throw new Error('x')
    doc.value = d; docName.value = d.project?.name ?? f.name; imPeople.value = false; imRecords.value = false
  } catch { imErr.value = 'ガチャボックスで書き出したファイルを選んでください' }
}
async function importDoc() {
  if (!doc.value) return
  imErr.value = ''; busy.value = true
  try {
    const r = await api.importProject(doc.value, { participants: imPeople.value || imRecords.value, records: imRecords.value })
    toast(`「${docName.value}」を取り込みました`)
    router.push(`/p/${r.project_id}`)
  } catch (e) { imErr.value = errText(e, '取り込めませんでした') } finally { busy.value = false }
}
async function importLocal() {
  busy.value = true
  try {
    const r = await api.importLocal(snapshot())
    if (user.value) rememberImport(localStorage, user.value.id, r.project_id)
    toast(`${Object.keys(r.gacha_set_ids).length} 個のガチャを取り込みました`)
    router.push(`/p/${r.project_id}`)
  } catch (e) { toast(errText(e, '取り込めませんでした')) } finally { busy.value = false }
}
</script>

<template>
  <main id="main" class="page has-nav" tabindex="-1">
    <header class="bar">
      <h1>プロジェクト</h1>
      <div v-if="all" class="acts"><button class="btn primary" type="button" @click="openCreate"><Icon name="plus" size="sm" />プロジェクトを作成</button></div>
      <AccountMenu />
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />

    <template v-else>
      <form v-if="creating" class="stack create" novalidate @submit.prevent="create">
        <label class="field">プロジェクト名
          <input ref="nameEl" v-model="name" maxlength="60" autocomplete="off" enterkeyhint="done" :aria-invalid="!!error" aria-describedby="pj-err" @input="error = ''" />
          <span id="pj-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></span>
        </label>
        <div class="grid2">
          <button class="btn quiet" type="button" @click="creating = false">キャンセル</button>
          <button class="btn primary" type="submit" :disabled="busy">作成</button>
        </div>
      </form>
      <div v-if="all > 1" class="tools">
        <fieldset v-if="counts.archived || view === 'archived'" class="seg">
          <legend class="sr-only">表示</legend>
          <label><input v-model="view" type="radio" name="pv" value="active" />開催中 {{ num(counts.active) }}</label>
          <label><input v-model="view" type="radio" name="pv" value="archived" />アーカイブ {{ num(counts.archived) }}</label>
        </fieldset>
        <label v-if="all > 5 || pq" class="field q">プロジェクトを検索<input v-model="pq" type="search" autocomplete="off" enterkeyhint="search" /></label>
        <label class="field">並べ替え
          <select v-model="sort"><option v-for="x in SORTS" :key="x.v" :value="x.v">{{ x.label }}</option></select>
        </label>
      </div>
      <ul v-if="projects == null" class="list" aria-busy="true" aria-label="読み込み中">
        <li v-for="i in 2" :key="i" class="item"><span class="grow"><span class="sk l1" /><span class="sk l2" /></span></li>
      </ul>
      <p v-else-if="all && !projects.length" class="small muted" role="status">{{ pq.trim() ? '該当なし' : view === 'archived' ? 'アーカイブなし' : '開催中のプロジェクトなし' }}</p>
      <template v-else-if="projects.length">
        <ul class="list">
          <li v-for="p in projects" :key="p.id" class="prow">
            <RouterLink class="item" :to="`/p/${p.id}`">
              <span class="grow"><span class="title">{{ p.name }}</span>
                <span class="sub num">ガチャ {{ num(p.gacha_set_count) }} · 参加者 {{ num(p.target_count) }}</span></span>
              <Icon name="chevron" class="chev" />
            </RouterLink>
            <button class="btn icon quiet pin" type="button" :aria-pressed="!!p.pinned" :aria-label="`${p.name}をピン留め`" @click="togglePin(p)"><Icon name="star" /></button>
          </li>
        </ul>
        <div v-if="projects.length < total" class="more">
          <span class="small muted num" role="status">{{ num(projects.length) }} / {{ num(total) }} 件</span>
          <button class="btn" type="button" :disabled="more" @click="load(false)">さらに表示</button>
        </div>
      </template>
      <div v-else-if="!creating" class="empty"><Icon name="folder" /><p>プロジェクトなし</p><button class="btn primary" type="button" @click="openCreate"><Icon name="plus" size="sm" />プロジェクトを作成</button></div>

      <div v-if="projects" class="section">
        <RouterLink v-if="imported" class="btn quiet block" :to="`/p/${imported.id}`"><Icon name="chevron" size="sm" />取り込んだ「{{ imported.name }}」を開く</RouterLink>
        <button v-else-if="ready && ws.gachas.length && projects" class="btn quiet block" type="button" :disabled="busy" @click="importLocal">
          <Icon name="upload" size="sm" />この端末のガチャ {{ ws.gachas.length }} 個を取り込む
        </button>
        <details class="fold">
          <summary>ファイルから取り込む</summary>
          <div class="body stack">
            <label class="field">書き出したファイル<input type="file" accept="application/json,.json" @change="pickDoc" /></label>
            <template v-if="doc">
              <label v-if="doc.participants" class="check"><input v-model="imPeople" type="checkbox" :disabled="imRecords" />参加者を含める</label>
              <label v-if="doc.records" class="check"><input v-model="imRecords" type="checkbox" />履歴を含める</label>
              <button class="btn start" type="button" :disabled="busy" @click="importDoc">「{{ docName }}」を取り込む</button>
            </template>
            <p class="err" role="alert"><template v-if="imErr"><Icon name="alert" size="sm" />{{ imErr }}</template></p>
          </div>
        </details>
      </div>

    </template>
  </main>
</template>

<style scoped>
.sk { display: block; height: 14px; }
.l1 { width: 50%; margin-bottom: 6px; }
.l2 { width: 75%; }
.check { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; }
.start { justify-self: start; }
.create { max-width: 560px; margin-bottom: var(--space-4); }
.fold { border-radius: var(--radius-lg); }
.tools { display: grid; gap: var(--space-2); margin-bottom: var(--space-3); }
@media (min-width: 720px) {
  .tools { grid-template-columns: auto minmax(200px, 1fr) minmax(160px, 200px); align-items: end; }
  .tools .seg { min-width: 240px; }
  .tools .q { grid-column: 2; }
  .tools > .field:last-child { grid-column: 3; }
}
.prow { display: flex; align-items: center; min-width: 0; }
.prow .item { flex: 1; min-width: 0; }
.pin { flex: none; margin-right: var(--space-2); color: var(--color-muted-foreground); }
.pin[aria-pressed="true"] { color: var(--color-primary-text); }
.pin[aria-pressed="true"] :deep(svg) { fill: currentColor; }
.more { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2); margin-top: var(--space-3); }
</style>
