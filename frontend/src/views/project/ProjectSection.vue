<script setup lang="ts">
// イベントの 1 ページ（設計案 6 章: 今の本番の 8 ページを 1 対 1 で持つ）。
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter } from 'vue-router'
import ConfirmSheet from '../../components/ConfirmSheet.vue'
import Icon from '../../components/Icon.vue'
import SaveStatus from '../../components/SaveStatus.vue'
import LoadError from '../../components/account/LoadError.vue'
import SetsTab from '../../components/account/SetsTab.vue'
import TargetsTab from '../../components/account/TargetsTab.vue'
import HistoryTab from '../../components/account/HistoryTab.vue'
import DiscordFeed from '../../components/account/DiscordFeed.vue'
import WatchShare from '../../components/account/WatchShare.vue'
import { useSaveStatus } from '../../composables/saveStatus.ts'
import { api, type GachaSet, type Project } from '../../api/index.ts'
import { validateRequiredName } from '../../domain/validate.ts'
import { features } from '../../store/features.ts'
import { toast } from '../../toast.ts'
import { errText, num } from '../../components/account/util.ts'

type Section = 'sets' | 'run' | 'targets' | 'history' | 'settings'
const props = defineProps<{ pid: number; section: Section }>()
const router = useRouter()
const TITLES: Record<Section, string> = { sets: 'ガチャ', run: 'ガチャ実行', targets: '参加者', history: '履歴', settings: 'イベントの設定' }
const title = computed(() => TITLES[props.section])

const project = ref<Project | null>(null)
const loadErr = ref<unknown>(null)
const confirmSheet = ref<InstanceType<typeof ConfirmSheet>>()
const save = useSaveStatus()
const bypassLeave = ref(false)
const newName = ref('')
const descDraft = ref('')
const nameErr = ref('')
const actionErr = ref('')
const busy = ref(false)
watch(() => props.pid, async () => {
  project.value = null; loadErr.value = null; nameErr.value = ''; actionErr.value = ''; save.reset()
  try {
    project.value = await api.getProject(props.pid)
    newName.value = project.value.name
    descDraft.value = project.value.description ?? ''
  } catch (e) { loadErr.value = e }
}, { immediate: true })

// アーカイブ（#352、画面ではモック 2026-11-28 に合わせて「終了」）: 一覧の「開催中」から外すだけ。回す・記録・受け取りリンクはそのまま。すぐ戻せるので確認は挟まない
async function setArchived(v: boolean) {
  actionErr.value = ''
  busy.value = true
  try {
    if (v) await api.archiveProject(props.pid); else await api.unarchiveProject(props.pid)
    if (project.value) project.value.status = v ? 'archived' : 'active'
    toast(v ? '終了したイベントにしました' : '開催中に戻しました', v ? { label: '元に戻す', run: () => void setArchived(false) } : undefined)
  } catch (e) { actionErr.value = errText(e, '変更できませんでした'); toast(actionErr.value) } finally { busy.value = false }
}
// ---- ガチャ実行: 前に回したガチャがあればそこへ、無ければ有効なガチャを選ぶ
// 企画を終える（D9）: まだのガチャを全部終える。回せなくなるだけで受け取りリンクはそのまま
async function finishAll() {
  const ok = await confirmSheet.value?.ask({
    title: 'すべてのガチャの終了',
    message: 'この企画のガチャを全部終えます。回せなくなります。受け取りリンクと記録はそのまま残ります。',
    confirmLabel: 'すべて終了',
  })
  if (!ok) return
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
  actionErr.value = ''
  busy.value = true
  try {
    const doc = await api.exportProject(props.pid, { participants: exPeople.value, records: exRecords.value })
    const url = URL.createObjectURL(new Blob([JSON.stringify(doc)], { type: 'application/json' }))
    const a = Object.assign(document.createElement('a'), { href: url, download: `${project.value?.name ?? 'project'}.gachabox.json` })
    a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
    toast('書き出しました')
  } catch (e) { actionErr.value = errText(e, '書き出せませんでした'); toast(actionErr.value) } finally { busy.value = false }
}

// ---- イベントの設定
async function saveName() {
  if (!project.value) return
  const res = validateRequiredName(newName.value, 'イベント名')
  if (!res.ok) { nameErr.value = res.error; return }
  nameErr.value = ''
  if (res.value === project.value.name) { newName.value = project.value.name; return }
  const r = await save.run(() => api.updateProject(props.pid, { name: res.value }), '変更できませんでした')
  if (r.ok) { project.value = r.value; newName.value = r.value.name }
  else nameErr.value = r.error
}
async function setPublic(v: boolean) {
  actionErr.value = ''
  busy.value = true
  try { await api.updateProject(props.pid, { allow_search: v }); if (project.value) project.value.allow_search = v; toast(v ? '公開一覧に掲載しました' : '公開一覧への掲載を停止しました') } catch (e) { actionErr.value = errText(e, '変更できませんでした'); toast(actionErr.value) } finally { busy.value = false }
}
// 公開ページ（D8）と説明文（D11）
async function setPage(v: boolean) {
  actionErr.value = ''
  busy.value = true
  try { await api.updateProject(props.pid, { is_public: v }); if (project.value) project.value.is_public = v; toast(v ? '公開しました' : '非公開にしました') } catch (e) { actionErr.value = errText(e, '変更できませんでした'); toast(actionErr.value) } finally { busy.value = false }
}
async function saveDesc() {
  const d = descDraft.value.trim() || null
  if (!project.value || d === (project.value.description ?? null)) return
  const r = await save.run(() => api.updateProject(props.pid, { description: d }), '保存できませんでした')
  if (r.ok && project.value) project.value.description = d
  else if (!r.ok) toast(r.error)
}
async function del() {
  if (!project.value) return
  const ok = await confirmSheet.value?.ask({
    title: 'イベントの削除',
    message: `「${project.value.name}」を削除します。ガチャ・レアリティ・参加者・履歴が消えます。景品ファイルとメンバーは残ります。`,
    confirmLabel: '削除',
    danger: true,
  })
  if (!ok) return
  try { bypassLeave.value = true; await api.deleteProject(props.pid); toast('削除しました'); router.replace('/p') } catch (e) { bypassLeave.value = false; actionErr.value = errText(e, '削除できませんでした'); toast(actionErr.value) }
}

const hasPendingOrInvalid = computed(() =>
  props.section === 'settings' &&
  !bypassLeave.value &&
  (save.isPending.value ||
    !!nameErr.value ||
    (project.value != null &&
      (newName.value.trim() !== project.value.name || (descDraft.value.trim() || null) !== (project.value.description ?? null)))),
)

async function confirmLeave() {
  return (await confirmSheet.value?.ask({
    title: '未保存の変更',
    message: '保存中または入力に誤りのある項目があります。このまま移動すると、反映されていない変更は失われます。',
    confirmLabel: 'このまま移動',
    danger: true,
  })) ?? false
}

onBeforeRouteLeave(async () => {
  if (!hasPendingOrInvalid.value) return true
  return await confirmLeave()
})
onBeforeRouteUpdate(async (to, from) => {
  if (to.params.section === from.params.section && to.params.pid === from.params.pid) return true
  if (!hasPendingOrInvalid.value) return true
  return await confirmLeave()
})
function onBeforeUnload(e: BeforeUnloadEvent) {
  if (!hasPendingOrInvalid.value) return
  e.preventDefault()
  e.returnValue = ''
}
onMounted(() => window.addEventListener('beforeunload', onBeforeUnload))
onUnmounted(() => window.removeEventListener('beforeunload', onBeforeUnload))
</script>

<template>
  <main id="main" class="page has-nav" :class="{ wide: section === 'sets' || section === 'history' || section === 'targets' }" tabindex="-1">
    <!-- 設定・ガチャ・実行は新しいデザインの見出し（.ph）。ガチャの説明の 1 文と操作は SetsTab が #ph-t・#bar-acts へ入れる。参加者・履歴は今の帯のまま -->
    <div v-if="section === 'settings'" class="ph"><div class="ph-t"><h1>設定</h1><SaveStatus :status="save.status.value" :error-text="save.errorText.value" /></div></div>
    <header v-else-if="section === 'sets'" class="ph"><div id="ph-t" class="ph-t"><h1>{{ title }}</h1></div><div id="bar-acts" class="ph-acts" /></header>
    <div v-else-if="section === 'run'" class="ph"><div class="ph-t"><h1>ガチャ実行</h1><p class="ph-lead">抽選するガチャを選択してください。</p></div></div>
    <header v-else class="bar">
      <h1>{{ title }}<span v-if="project" class="sub">{{ project.name }}</span></h1>
      <div id="bar-acts" class="acts" />
    </header>
    <LoadError v-if="loadErr" :error="loadErr" />
    <template v-else>
      <SetsTab v-if="section === 'sets'" :key="`s${pid}`" :pid="pid" />
      <TargetsTab v-else-if="section === 'targets'" :key="`t${pid}`" :pid="pid" />
      <HistoryTab v-else-if="section === 'history'" :key="`h${pid}`" :pid="pid" :project-name="project?.name ?? 'イベント'" />
      <template v-else-if="section === 'run'">
        <ul v-if="runSets == null" class="list" aria-busy="true" aria-label="読み込み中"><li class="item"><span class="sk" style="height: 20px; width: 50%" /></li></ul>
        <ul v-else-if="runSets.length" class="list card">
          <li v-for="s in runSets" :key="s.id">
            <RouterLink class="item" :to="`/p/${pid}/g/${s.id}/run`"><span class="grow"><span class="title">{{ s.name }}</span><span class="sub num">景品 {{ num(s.prizes.length) }}<template v-if="s.pt_per_roll"> · 1回 {{ num(s.pt_per_roll) }}pt</template></span></span><Icon name="play" /></RouterLink>
          </li>
        </ul>
        <div v-else class="card empty run-none"><Icon name="play" /><p class="ev-empty-t">有効なガチャがありません</p><p class="small muted">ガチャを作成して有効にすると、ここで抽選できます。</p><RouterLink class="btn primary" :to="`/p/${pid}/sets`">ガチャへ</RouterLink></div>
      </template>
      <!-- イベントの設定（新しいデザインのモック 2026-11-28 の viewSettings）: 1 つの用事を 1 枚のカードに -->
      <div v-else-if="section === 'settings' && project" class="ev-set">
        <p id="pj-action-err" class="err" role="alert"><template v-if="actionErr"><Icon name="alert" size="sm" />{{ actionErr }}</template></p>
        <section class="card" aria-labelledby="pj-h">
          <div class="card-h"><h2 id="pj-h">イベント</h2></div>
          <form class="card-b ev-set-b" novalidate @submit.prevent="saveName">
            <label class="field"><span>イベント名<span class="ev-req">必須</span></span>
              <input v-model="newName" maxlength="60" autocomplete="off" required :aria-invalid="!!nameErr" aria-describedby="pj-err" @change="saveName" />
            </label>
            <p id="pj-err" class="err" role="alert"><template v-if="nameErr"><Icon name="alert" size="sm" />{{ nameErr }}</template></p>
          </form>
        </section>

        <section class="card" aria-labelledby="pub-h">
          <div class="card-h"><h2 id="pub-h">公開ページ</h2><span class="ev-tag" :class="{ hot: project.is_public }">{{ project.is_public ? '公開中' : '非公開' }}</span></div>
          <div class="card-b ev-set-b">
            <label class="check"><input type="checkbox" :checked="project.is_public === true" :disabled="busy" @change="setPage(($event.target as HTMLInputElement).checked)" />公開ページでガチャと履歴を公開する</label>
            <a v-if="project.is_public" class="linkish" :href="`/pp/${pid}`" target="_blank" rel="noopener">公開ページを開く<Icon name="external" size="sm" /></a>
            <label class="check"><input type="checkbox" :checked="project.allow_search === true" :disabled="busy" @change="setPublic(($event.target as HTMLInputElement).checked)" />公開一覧に掲載する</label>
            <label class="field">説明<textarea v-model="descDraft" rows="3" maxlength="1000" @change="saveDesc" /></label>
          </div>
        </section>

        <!-- 中の WatchShare が同じ名前の section なので、外は section にしない（landmark を重ねない） -->
        <div class="card">
          <div class="card-h"><h2 id="wp-h">ウォッチパーティー</h2></div>
          <div class="card-b ev-set-b">
            <p class="muted">視聴者に配布すると、抽選の結果を併せて確認できる画面です。</p>
            <WatchShare :key="`w${pid}`" :pid="pid" />
          </div>
        </div>

        <DiscordFeed :key="`d${pid}`" :pid="pid" />

        <section class="card" aria-labelledby="ax-h">
          <div class="card-h"><h2 id="ax-h">アカウント全体の設定</h2><span class="small muted">すべてのイベントに使われます</span></div>
          <ul class="list">
            <li v-if="features.billing"><RouterLink class="item" to="/design"><span class="ev-kind" aria-hidden="true"><Icon name="image" size="sm" /></span><span class="grow"><span class="title">受け取りページのデザイン</span><span class="sub">色・フォント・背景の模様</span></span><Icon name="chevron" class="chev" /></RouterLink></li>
            <li><RouterLink class="item" to="/discord"><span class="ev-kind" aria-hidden="true"><Icon name="mail" size="sm" /></span><span class="grow"><span class="title">Discord 連携</span><span class="sub">抽選結果と受け取りリンクを Discord で送ります</span></span><Icon name="chevron" class="chev" /></RouterLink></li>
            <li v-if="features.billing"><RouterLink class="item" to="/plan"><span class="ev-kind" aria-hidden="true"><Icon name="card" size="sm" /></span><span class="grow"><span class="title">プラン</span><span class="sub">容量や連携を増やせます</span></span><Icon name="chevron" class="chev" /></RouterLink></li>
          </ul>
        </section>

        <section class="card" aria-labelledby="dn-h">
          <div class="card-h"><h2 id="dn-h">イベントを終了</h2><span v-if="project.status === 'archived'" class="ev-tag">終了</span></div>
          <div class="card-b ev-set-b">
            <p class="small">終了したイベントは、イベント一覧の「開催中」と、すべてのイベントの履歴から外れます。ガチャ・抽選の記録・受け取りリンクはそのまま残り、いつでも戻せます。</p>
            <button v-if="project.status === 'archived'" class="btn ev-start" type="button" :disabled="busy" @click="setArchived(false)"><Icon name="archive" size="sm" />開催中に戻す</button>
            <button v-else class="btn ev-start" type="button" :disabled="busy" @click="setArchived(true)"><Icon name="archive" size="sm" />終了したイベントにする</button>
            <p class="small">ガチャだけを止めたい場合は、有効なガチャをすべて終了できます。下書きのガチャはそのまま残ります。抽選できなくなりますが、受け取りリンクと記録は残ります。</p>
            <button class="btn ev-start" type="button" :disabled="busy" @click="finishAll">ガチャをすべて終了</button>
          </div>
        </section>

        <section class="card ev-danger" aria-labelledby="dz-h">
          <div class="card-h"><h2 id="dz-h">取り消せない操作</h2></div>
          <div class="card-b ev-set-b">
            <p class="small">このイベントを削除すると、ガチャ・レアリティ・参加者・抽選の記録が削除されます。景品ファイルとメンバーは残ります。</p>
            <button class="btn danger ev-start" type="button" @click="del"><Icon name="trash" size="sm" />イベントを削除</button>
          </div>
        </section>
      </div>
    </template>
    <ConfirmSheet ref="confirmSheet" />
  </main>
</template>

<style scoped>
.check { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; }
</style>
