<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import AccountMenu from '../../components/AccountMenu.vue'
import { api, type Project, type ProjectDoc } from '../../api/index.ts'
import { ready, snapshot, ws } from '../../store/workspace.ts'
import { user } from '../../store/session.ts'
import { toast } from '../../toast.ts'
import { errText, num } from '../../components/account/util.ts'
import { importedProject, rememberImport } from '../../domain/imported.ts'
import { filterProjects } from '../../domain/listing.ts'

const router = useRouter()
const projects = ref<Project[] | null>(null)
// 一覧を探す（6 つ以上のときだけ出す）
const pq = ref('')
const shownProjects = computed(() => filterProjects(projects.value ?? [], pq.value))
const loadErr = ref<unknown>(null)
const creating = ref(false)
const name = ref('')
const error = ref('')
const busy = ref(false)
const nameEl = ref<HTMLInputElement>()
const importedId = computed(() => (user.value ? importedProject(localStorage, user.value.id) : null))
// 取り込んだ先がまだあれば「開く」にする（消していたらまた取り込める）
const imported = computed(() => projects.value?.find((p) => p.id === importedId.value) ?? null)

onMounted(async () => {
  try { projects.value = await api.myProjects() } catch (e) { loadErr.value = e }
})

async function openCreate() {
  creating.value = true
  await nextTick()
  nameEl.value?.focus()
}
async function create() {
  error.value = ''
  if (!name.value.trim()) { error.value = '名前を入れてください'; nameEl.value?.focus(); return }
  busy.value = true
  try {
    const p = await api.createProject({ name: name.value })
    router.push(`/p/${p.id}`)
  } catch (e) { error.value = errText(e, '作れませんでした') } finally { busy.value = false }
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
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/" label="トップへ" />
      <h1>プロジェクト</h1>
      <AccountMenu />
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />

    <template v-else>
      <label v-if="(projects?.length ?? 0) > 5" class="field">プロジェクトを探す<input v-model="pq" type="search" autocomplete="off" /></label>
      <ul v-if="projects == null" class="list" aria-busy="true" aria-label="読み込み中">
        <li v-for="i in 2" :key="i" class="item"><span class="grow"><span class="sk l1" /><span class="sk l2" /></span></li>
      </ul>
      <p v-else-if="projects.length && !shownProjects.length" class="small muted">見つかりません</p>
      <ul v-else-if="projects.length" class="list">
        <li v-for="p in shownProjects" :key="p.id">
          <RouterLink class="item" :to="`/p/${p.id}`">
            <span class="grow"><span class="title">{{ p.name }}</span>
              <span class="sub num">ガチャ {{ num(p.gacha_set_count) }} · 参加者 {{ num(p.target_count) }}</span></span>
            <Icon name="chevron" class="chev" />
          </RouterLink>
        </li>
      </ul>
      <div v-else-if="!creating" class="empty"><Icon name="folder" /><p>プロジェクトがありません</p></div>

      <div v-if="projects" class="section">
        <form v-if="creating" class="stack" novalidate @submit.prevent="create">
          <label class="field">プロジェクトの名前
            <input ref="nameEl" v-model="name" maxlength="60" autocomplete="off" enterkeyhint="done" :aria-invalid="!!error" aria-describedby="pj-err" @input="error = ''" />
            <span id="pj-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></span>
          </label>
          <div class="grid2">
            <button class="btn quiet" type="button" @click="creating = false">やめる</button>
            <button class="btn primary" type="submit" :disabled="busy">作る</button>
          </div>
        </form>
        <button v-else class="btn primary block" type="button" @click="openCreate"><Icon name="plus" size="sm" />新しいプロジェクト</button>
        <RouterLink v-if="imported" class="btn quiet block" :to="`/p/${imported.id}`"><Icon name="chevron" size="sm" />取り込んだ「{{ imported.name }}」を開く</RouterLink>
        <button v-else-if="ready && ws.gachas.length && projects" class="btn quiet block" type="button" :disabled="busy" @click="importLocal">
          <Icon name="upload" size="sm" />この端末のガチャ {{ ws.gachas.length }} 個を取り込む
        </button>
        <details class="fold">
          <summary>ファイルから取り込む</summary>
          <div class="body stack">
            <label class="field">書き出したファイル<input type="file" accept="application/json,.json" @change="pickDoc" /></label>
            <template v-if="doc">
              <label v-if="doc.participants" class="check"><input v-model="imPeople" type="checkbox" :disabled="imRecords" />参加者も入れる</label>
              <label v-if="doc.records" class="check"><input v-model="imRecords" type="checkbox" />回した記録も入れる</label>
              <button class="btn start" type="button" :disabled="busy" @click="importDoc">「{{ docName }}」を新しいプロジェクトにする</button>
            </template>
            <p class="err" role="alert"><template v-if="imErr"><Icon name="alert" size="sm" />{{ imErr }}</template></p>
          </div>
        </details>
      </div>

      <nav class="section more" aria-label="ほかの設定">
        <RouterLink class="btn quiet" to="/listeners"><Icon name="users" size="sm" />リスナー</RouterLink>
        <RouterLink class="btn quiet" to="/files"><Icon name="folder" size="sm" />景品ファイル</RouterLink>
        <RouterLink v-if="user?.site_role === 'super_admin'" class="btn quiet" to="/admin"><Icon name="settings" size="sm" />サイト管理</RouterLink>
      </nav>
    </template>
  </main>
</template>

<style scoped>
.sk { display: block; height: 14px; }
.l1 { width: 50%; margin-bottom: 6px; }
.l2 { width: 75%; }
.check { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; }
.start { justify-self: start; }
.fold { border-radius: var(--radius-lg); }
.more { display: flex; gap: var(--space-2); flex-wrap: wrap; }
</style>
