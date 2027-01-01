<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type Project, type ProjectDoc } from '../../api/index.ts'
import { ready, snapshot, ws } from '../../store/workspace.ts'
import { user } from '../../store/session.ts'
import { toast } from '../../toast.ts'
import { dateText, errText, num } from '../../components/account/util.ts'
import { importedProject, rememberImport } from '../../domain/imported.ts'
import { useFocusReturn } from '../../composables/focusReturn.ts'

const router = useRouter()
// 多いときの一覧（#352）: 探す・並べ替え・開催中／終了・ピン留めを先に・30 件ずつ。
// 新しいデザインのモック（2026-11-28）: 道具は 1 件目から出し、カードを並べる。「終了」はサーバーのアーカイブ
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
    // 「終了」の札は 0 件でも押せる（押した札が勝手に戻らないように、開催中へは戻さない）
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
const newBtn = ref<HTMLButtonElement>()
const createForm = ref<HTMLFormElement>()
const { restoreFocus: restoreCreateFocus } = useFocusReturn(newBtn, { panel: createForm })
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
function closeCreate() {
  creating.value = false
  void restoreCreateFocus()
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
// 書き出したファイルを新しいイベントとして取り込む（参加者・記録は入っていて、選んだときだけ）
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
    <div class="ph">
      <div class="ph-t">
        <h1>イベント</h1>
        <p class="ph-lead">配信のイベントごとに、ガチャと pt の記録をまとめます。参加者とファイルはすべてのイベントで共通です。</p>
      </div>
      <div class="ph-acts"><button ref="newBtn" class="btn primary" type="button" :aria-expanded="creating" aria-controls="ev-create-form" @click="openCreate"><Icon name="plus" size="sm" />新しいイベント</button></div>
    </div>

    <LoadError v-if="loadErr" :error="loadErr" />

    <template v-else>
      <form v-if="creating" id="ev-create-form" ref="createForm" class="card ev-create" novalidate aria-labelledby="pj-new-h" @submit.prevent="create">
        <div class="card-h"><h2 id="pj-new-h">新しいイベント</h2></div>
        <div class="card-b stack">
          <label class="field">イベント名
            <input ref="nameEl" v-model="name" maxlength="60" autocomplete="off" enterkeyhint="done" :aria-invalid="!!error" aria-describedby="pj-err" @input="error = ''" />
            <span id="pj-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></span>
          </label>
          <div class="grid2">
            <button class="btn quiet" type="button" @click="closeCreate">キャンセル</button>
            <button class="btn primary" type="submit" :disabled="busy">作成</button>
          </div>
        </div>
      </form>

      <!-- 道具は 1 件目から・件数で出し分けない（利用者 2026-11-27「最初から出しておく」） -->
      <section class="card toolbar ev-tools" aria-label="イベントを検索・並べ替える">
        <label class="field ev-q">検索<input v-model="pq" type="search" autocomplete="off" enterkeyhint="search" placeholder="イベント名" /></label>
        <label class="field ev-sort">並べ替え
          <select v-model="sort"><option v-for="x in SORTS" :key="x.v" :value="x.v">{{ x.label }}</option></select>
        </label>
        <div class="chips ev-chips" role="group" aria-label="表示するイベント">
          <button class="fchip" type="button" :aria-pressed="view === 'active'" @click="view = 'active'">開催中<span class="num">{{ num(counts.active) }}</span></button>
          <button class="fchip" type="button" :aria-pressed="view === 'archived'" @click="view = 'archived'">終了<span class="num">{{ num(counts.archived) }}</span></button>
        </div>
      </section>

      <ul v-if="projects == null" class="ev-grid" aria-busy="true" aria-label="読み込み中">
        <li v-for="i in 2" :key="i" class="card ev-card"><span class="sk l1" /><span class="sk l2" /></li>
      </ul>
      <div v-else-if="!all" class="card empty ev-empty" role="status">
        <Icon name="folder" />
        <p class="ev-empty-t">イベントがありません</p>
        <p class="small muted">配信の企画ごとにイベントを作成すると、ガチャと抽選の記録を一括管理できます。</p>
      </div>
      <div v-else-if="!projects.length" class="card empty ev-empty" role="status">
        <Icon name="search" />
        <p class="ev-empty-t">{{ pq.trim() ? `「${pq.trim()}」に合うイベントはありません` : view === 'archived' ? '終了したイベントはありません' : '開催中のイベントはありません' }}</p>
        <p v-if="pq.trim()" class="small muted">イベント名の一部でも検索できます。</p>
      </div>
      <template v-else>
        <ul class="ev-grid">
          <li v-for="p in projects" :key="p.id" class="ev-card-li">
            <RouterLink class="card ev-card" :to="`/p/${p.id}`">
              <span class="ev-card-name">{{ p.name }}</span>
              <span v-if="p.status === 'archived'"><span class="ev-tag">終了</span></span>
              <span class="small num">ガチャ {{ num(p.gacha_set_count) }} · 参加者 {{ num(p.target_count) }}</span>
              <span class="small muted num">{{ p.last_used_at ? `最後に使った日 ${dateText(p.last_used_at)}` : '未使用' }}</span>
            </RouterLink>
            <button class="btn icon quiet ev-pin" type="button" :aria-pressed="!!p.pinned" :aria-label="`「${p.name}」をピン留め`" :title="p.pinned ? 'ピン留めを外す' : 'ピン留めする'" @click="togglePin(p)"><Icon name="star" /></button>
          </li>
        </ul>
        <div class="ev-more">
          <span class="small muted num" role="status">{{ projects.length < total ? `${num(projects.length)} / ${num(total)} 件` : `${num(total)} 件` }}</span>
          <button v-if="projects.length < total" class="btn" type="button" :disabled="more" @click="load(false)">さらに表示</button>
        </div>
      </template>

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
.l1 { width: 50%; height: 20px; }
.l2 { width: 75%; }
.check { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; }
.start { justify-self: start; }
.fold { border-radius: var(--radius-lg); }
</style>
