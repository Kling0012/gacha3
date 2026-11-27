<script setup lang="ts">
// プロジェクトの 1 ページ（設計案 6 章: 今の本番の 8 ページを 1 対 1 で持つ）。
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import SetsTab from '../../components/account/SetsTab.vue'
import TargetsTab from '../../components/account/TargetsTab.vue'
import HistoryTab from '../../components/account/HistoryTab.vue'
import DiscordFeed from '../../components/account/DiscordFeed.vue'
import { api, type GachaSet, type Project } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText, num } from '../../components/account/util.ts'

type Section = 'sets' | 'run' | 'targets' | 'history' | 'settings'
const props = defineProps<{ pid: number; section: Section }>()
const router = useRouter()
const TITLES: Record<Section, string> = { sets: 'ガチャ設定', run: 'ガチャ実行', targets: '参加者', history: '履歴', settings: 'プロジェクトの設定' }
const title = computed(() => TITLES[props.section])

const project = ref<Project | null>(null)
const loadErr = ref<unknown>(null)
watch(() => props.pid, async () => {
  project.value = null; loadErr.value = null
  try { project.value = await api.getProject(props.pid); newName.value = project.value.name } catch (e) { loadErr.value = e }
}, { immediate: true })

// アーカイブ（#352）: 一覧の「開催中」から外すだけ。回す・記録・受け取りリンクはそのまま。すぐ戻せるので確認は挟まない
async function setArchived(v: boolean) {
  busy.value = true
  try {
    if (v) await api.archiveProject(props.pid); else await api.unarchiveProject(props.pid)
    if (project.value) project.value.status = v ? 'archived' : 'active'
    toast(v ? 'アーカイブしました' : 'アーカイブから戻しました', v ? { label: '元に戻す', run: () => void setArchived(false) } : undefined)
  } catch (e) { error.value = errText(e, '変更できませんでした') } finally { busy.value = false }
}
// ---- ガチャ実行: 前に回したガチャがあればそこへ、無ければ有効なガチャを選ぶ
// 企画を終える（D9）: まだのガチャを全部終える。回せなくなるだけで受け取りリンクはそのまま
async function finishAll() {
  if (!confirm('この企画のガチャを全部終えます。回せなくなります。受け取りリンクと記録はそのまま残ります')) return
  try {
    const r = await api.finishProject(props.pid)
    toast(r.finished ? `${r.finished} 個のガチャを終えました` : '終えていないガチャはありません', r.finished ? { label: '元に戻す', run: () => void Promise.all(r.gacha_set_ids.map((id) => api.reopenSet(props.pid, id))).then(() => toast('戻しました')).catch((e) => toast(errText(e, '戻せませんでした'))) } : undefined)
  } catch (e) { toast(errText(e, '終えられませんでした')) }
}
const runSets = ref<GachaSet[] | null>(null)
watch(() => [props.pid, props.section], async () => {
  if (props.section !== 'run') return
  runSets.value = null
  try {
    const all = (await api.listSets(props.pid)).filter((s) => s.prizes.length && s.status !== 'distributed')
    const last = Number(localStorage.getItem(`gacha3-last-run-${props.pid}`))
    if (last && all.some((s) => s.id === last)) { router.replace(`/p/${props.pid}/g/${last}/run`); return }
    if (all.length === 1) { router.replace(`/p/${props.pid}/g/${all[0].id}/run`); return }
    runSets.value = all
  } catch (e) { runSets.value = []; toast(errText(e, 'ガチャを読めませんでした')) }
}, { immediate: true })

// ---- 書き出す（既定はひな形だけ。参加者・記録はチェックしたときだけ）
const exPeople = ref(false)
const exRecords = ref(false)
async function exportFile() {
  busy.value = true
  try {
    const doc = await api.exportProject(props.pid, { participants: exPeople.value, records: exRecords.value })
    const url = URL.createObjectURL(new Blob([JSON.stringify(doc)], { type: 'application/json' }))
    const a = Object.assign(document.createElement('a'), { href: url, download: `${project.value?.name ?? 'project'}.gachabox.json` })
    a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
    toast('書き出しました')
  } catch (e) { error.value = errText(e, '書き出せませんでした') } finally { busy.value = false }
}

// ---- プロジェクトの設定
const newName = ref('')
const error = ref('')
const busy = ref(false)
async function rename() {
  error.value = ''; busy.value = true
  try { project.value = await api.updateProject(props.pid, { name: newName.value }); toast('名前を変更しました') } catch (e) { error.value = errText(e, '変更できませんでした') } finally { busy.value = false }
}
async function setPublic(v: boolean) {
  busy.value = true
  try { await api.updateProject(props.pid, { allow_search: v }); if (project.value) project.value.allow_search = v; toast(v ? '公開一覧に掲載しました' : '公開一覧への掲載を停止しました') } catch (e) { error.value = errText(e, '変更できませんでした') } finally { busy.value = false }
}
// 公開ページ（D8）と説明文（D11）
async function setPage(v: boolean) {
  busy.value = true
  try { await api.updateProject(props.pid, { is_public: v }); if (project.value) project.value.is_public = v; toast(v ? '公開しました' : '非公開にしました') } catch (e) { error.value = errText(e, '変更できませんでした') } finally { busy.value = false }
}
async function setDesc(v: string) {
  const d = v.trim() || null
  if (!project.value || d === (project.value.description ?? null)) return
  try { await api.updateProject(props.pid, { description: d }); project.value.description = d; toast('説明を保存しました') } catch (e) { error.value = errText(e, '保存できませんでした') }
}
async function del() {
  if (!project.value || !confirm(`「${project.value.name}」を削除します。ガチャ・レアリティ・参加者・履歴が消えます。景品ファイルとメンバーは残ります`)) return
  try { await api.deleteProject(props.pid); toast('削除しました'); router.replace('/p') } catch (e) { error.value = errText(e, '削除できませんでした') }
}
</script>

<template>
  <main id="main" class="page has-nav" :class="{ wide: section === 'sets' || section === 'history' || section === 'targets' }" tabindex="-1">
    <header class="bar">
      <h1>{{ title }}<span v-if="project" class="sub">{{ project.name }}</span></h1>
      <div id="bar-acts" class="acts" />
    </header>
    <LoadError v-if="loadErr" :error="loadErr" />
    <template v-else>
      <SetsTab v-if="section === 'sets'" :key="`s${pid}`" :pid="pid" />
      <TargetsTab v-else-if="section === 'targets'" :key="`t${pid}`" :pid="pid" />
      <HistoryTab v-else-if="section === 'history'" :key="`h${pid}`" :pid="pid" :project-name="project?.name ?? 'プロジェクト'" />
      <template v-else-if="section === 'run'">
        <ul v-if="runSets == null" class="list" aria-busy="true" aria-label="読み込み中"><li class="item"><span class="sk" style="height: 20px; width: 50%" /></li></ul>
        <ul v-else-if="runSets.length" class="list">
          <li v-for="s in runSets" :key="s.id">
            <RouterLink class="item" :to="`/p/${pid}/g/${s.id}/run`"><span class="grow"><span class="title">{{ s.name }}</span><span class="sub num">景品 {{ num(s.prizes.length) }}<template v-if="s.pt_per_roll"> · 1回 {{ num(s.pt_per_roll) }}pt</template></span></span><Icon name="play" /></RouterLink>
          </li>
        </ul>
        <div v-else class="empty"><Icon name="box" /><p>有効なガチャなし</p><RouterLink class="btn primary" :to="`/p/${pid}/sets`">ガチャ一覧へ</RouterLink></div>
      </template>
      <section v-else-if="section === 'settings' && project" class="stack narrow" aria-label="プロジェクトの設定">
        <form class="row end" novalidate @submit.prevent="rename">
          <label class="field grow">プロジェクト名
            <input v-model="newName" maxlength="60" autocomplete="off" :aria-invalid="!!error" aria-describedby="pj-err" />
          </label>
          <button class="btn" type="submit" :disabled="busy || !newName.trim() || newName.trim() === project.name">変更</button>
        </form>
        <details class="fold">
          <summary>公開<span class="val">{{ project.is_public ? '公開中' : '非公開' }}</span></summary>
          <div class="body stack">
            <label class="check"><input type="checkbox" :checked="project.is_public === true" :disabled="busy" @change="setPage(($event.target as HTMLInputElement).checked)" />公開ページでガチャと履歴を公開する</label>
            <a v-if="project.is_public" class="small" :href="`/pp/${pid}`" target="_blank" rel="noopener">公開ページを開く</a>
            <label class="check"><input type="checkbox" :checked="project.allow_search === true" :disabled="busy" @change="setPublic(($event.target as HTMLInputElement).checked)" />公開一覧に掲載する</label>
            <label class="field">説明<textarea :value="project.description ?? ''" rows="3" maxlength="1000" @change="setDesc(($event.target as HTMLTextAreaElement).value)" /></label>
          </div>
        </details>
        <DiscordFeed :key="`d${pid}`" :pid="pid" />
        <p id="pj-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
        <section class="ends" aria-labelledby="end-h">
          <h2 id="end-h">終了と削除</h2>
          <div class="row">
            <button class="btn" type="button" :disabled="busy" @click="finishAll">企画を終了</button>
            <button v-if="project.status === 'archived'" class="btn" type="button" :disabled="busy" @click="setArchived(false)"><Icon name="archive" size="sm" />アーカイブから戻す</button>
            <button v-else class="btn" type="button" :disabled="busy" @click="setArchived(true)"><Icon name="archive" size="sm" />アーカイブ</button>
            <button class="btn danger" type="button" @click="del"><Icon name="trash" size="sm" />このプロジェクトを削除</button>
          </div>
        </section>
      </section>
    </template>
  </main>
</template>

<style scoped>
.end { align-items: flex-end; }
.start { justify-self: start; }
.check { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; }
.narrow { max-width: 720px; }
.ends { display: grid; gap: var(--space-2); padding-top: var(--space-6); border-top: 1px solid var(--color-border); margin-top: var(--space-4); }
.ends .row { flex-wrap: wrap; }
</style>
