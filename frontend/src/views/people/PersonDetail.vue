<script setup lang="ts">
// 人の詳細（D1・D2）: 参加したプロジェクト・pt（全部／プロジェクトごと）・受け取りリンク（このプロジェクト／全部）・まとめる・名前・アーカイブ。
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import PtLog from './PtLog.vue'
import { api, type Person, type PersonDetail } from '../../api/index.ts'
import { nameKey, searchNames } from '../../domain/names.ts'
import { errText, num } from '../../components/account/util.ts'
import { copyText, toast } from '../../toast.ts'

const props = defineProps<{ lid: number }>()
const router = useRouter()
const p = ref<PersonDetail | null>(null)
const loadErr = ref<unknown>(null)
const newName = ref('')
const error = ref('')
const others = ref<Person[]>([])
const mq = ref('')
const merging = ref(false)

async function load() {
  try { p.value = await api.getPerson(props.lid); newName.value = p.value.name } catch (e) { loadErr.value = e }
}
watch(() => props.lid, () => { p.value = null; loadErr.value = null; merging.value = false; void load() }, { immediate: true })

const active = computed(() => p.value?.participations.filter((x) => !x.is_archived) ?? [])
const stopped = computed(() => p.value?.participations.filter((x) => x.is_archived) ?? [])
async function copy(url: string | null, what: string) { toast(url && (await copyText(url)) ? `${what}をコピーしました` : 'コピーできませんでした') }
async function rename() {
  error.value = ''
  if (!p.value) return
  try { await api.renamePerson(p.value.id, newName.value); await load(); toast('名前を変えました') } catch (e) { error.value = errText(e, '変えられませんでした') }
}
async function openMerge() {
  merging.value = !merging.value
  if (merging.value && !others.value.length) others.value = (await api.listPeople()).filter((x) => x.id !== props.lid)
}
const candidates = computed(() => (nameKey(mq.value) ? searchNames(others.value, mq.value) : others.value).slice(0, 30))
async function merge(o: Person) {
  if (!p.value || !confirm(`「${o.name}」を「${p.value.name}」にまとめます。参加したプロジェクトと受け取りリンクはそのまま残ります`)) return
  try { await api.mergePeople(p.value.id, o.id); merging.value = false; others.value = []; await load(); toast(`${o.name} さんをまとめました`) } catch (e) { toast(errText(e, 'まとめられませんでした')) }
}
async function archive() {
  if (!p.value || !confirm(`「${p.value.name}」をアーカイブします。名前で探しても出なくなります。各プロジェクトの受け取りリンクはそのままです`)) return
  try { await api.archivePerson(p.value.id); toast('アーカイブしました'); router.replace('/listeners') } catch (e) { error.value = errText(e, 'アーカイブできませんでした') }
}
async function restore() {
  if (!p.value) return
  try { await api.restorePerson(p.value.id); await load(); toast('戻しました') } catch (e) { error.value = errText(e, '戻せませんでした') }
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/listeners" label="メンバー一覧へ" />
      <h1>{{ p?.name ?? 'メンバー' }}</h1>
    </header>
    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!p" class="stack" aria-busy="true" aria-label="読み込み中"><span class="sk a" /></div>
    <div v-else class="stack">
      <p v-if="p.is_archived" class="small muted">アーカイブ中 <button class="btn quiet" type="button" @click="restore">戻す</button></p>
      <dl class="stats">
        <div><dt class="small muted">引いた pt</dt><dd class="num">{{ num(p.total_pt_spent) }}</dd></div>
        <div><dt class="small muted">登録した pt</dt><dd class="num">{{ num(p.total_pt_registered) }}</dd></div>
        <div><dt class="small muted">プロジェクト</dt><dd class="num">{{ active.length }}</dd></div>
      </dl>

      <PtLog :lid="p.id" :disabled="p.is_archived" @changed="load" />

      <section class="section" aria-labelledby="pj-h">
        <h2 id="pj-h">参加したプロジェクト</h2>
        <ul v-if="active.length" class="list">
          <li v-for="x in active" :key="x.target_id" class="item">
            <span class="grow"><RouterLink class="title" :to="`/p/${x.project_id}/t/${x.target_id}`">{{ x.project_name }}</RouterLink><span class="sub num">景品 {{ num(x.prize_count) }} · {{ num(x.total_pt_spent) }}pt</span></span>
            <button class="btn quiet" type="button" :aria-label="`${x.project_name} の受け取りリンクをコピー`" @click="copy(x.share_url ?? x.dl_url, '受け取りリンク')"><Icon name="link" size="sm" />コピー</button>
          </li>
        </ul>
        <p v-else class="small muted">参加しているプロジェクトはありません</p>
        <details v-if="active.length > 1" class="fold">
          <summary>全部のプロジェクトを 1 本のリンクで</summary>
          <div class="body">
            <p class="small muted url">{{ p.share_url ?? p.dl_url }}</p>
            <button class="btn start" type="button" @click="copy(p.share_url ?? p.dl_url, '全部のリンク')"><Icon name="copy" size="sm" />全部のリンクをコピー</button>
          </div>
        </details>
        <details v-if="stopped.length" class="fold">
          <summary>止めたリンク<span class="val num">{{ stopped.length }}</span></summary>
          <ul class="list body-list"><li v-for="x in stopped" :key="x.target_id" class="item"><span class="grow">{{ x.project_name }}</span><span class="sub num">{{ num(x.total_pt_spent) }}pt</span></li></ul>
        </details>
      </section>

      <details class="fold manage">
        <summary>管理</summary>
        <div class="body">
          <form class="row end" novalidate @submit.prevent="rename">
            <label class="field grow">名前<input v-model="newName" maxlength="40" autocomplete="off" :aria-invalid="!!error" aria-describedby="ps-err" /></label>
            <button class="btn" type="submit" :disabled="!newName.trim() || newName === p.name || p.is_archived">変える</button>
          </form>
          <p id="ps-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
          <button class="btn quiet start" type="button" :aria-expanded="merging" aria-controls="merge-box" :disabled="p.is_archived" @click="openMerge"><Icon name="users" size="sm" />別の人とまとめる…</button>
          <div v-if="merging" id="merge-box" class="stack">
            <label class="field">まとめる人を探す<input v-model="mq" type="search" autocomplete="off" /></label>
            <ul v-if="candidates.length" class="list">
              <li v-for="o in candidates" :key="o.id" class="item">
                <span class="grow"><span class="title">{{ o.name }}</span><span class="sub num">{{ o.project_ids.length }} プロジェクト · {{ num(o.total_pt_spent) }}pt</span></span>
                <button class="btn quiet" type="button" :aria-label="`${o.name} をまとめる`" @click="merge(o)">まとめる</button>
              </li>
            </ul>
            <p v-else class="small muted">見つかりません</p>
          </div>
          <button v-if="!p.is_archived" class="btn quiet danger start" type="button" @click="archive"><Icon name="archive" size="sm" />アーカイブ</button>
        </div>
      </details>
    </div>
  </main>
</template>

<style scoped>
.sk.a { display: block; height: 160px; }
.stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: var(--space-3); margin: 0; }
.stats dd { margin: 0; font-size: var(--text-xl); font-weight: 700; }
.url { overflow-wrap: anywhere; }
.start { justify-self: start; }
</style>
