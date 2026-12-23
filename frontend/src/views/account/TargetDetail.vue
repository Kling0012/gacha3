<script setup lang="ts">
// イベントの中の参加者 1 人。新しいデザインのモック（members.js の viewMember、2026-11-28）の形: 見出し・数字のカード・受け取りリンク・当たった景品・個別の景品・名前の変更・アーカイブ
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import Rarity from '../../components/Rarity.vue'
import FilePicker from '../../components/account/FilePicker.vue'
import { addEach } from '../../domain/pickMany.ts'
import LoadError from '../../components/account/LoadError.vue'
import { api, type DLPage, type DLTagColor, type FileItem, type Target } from '../../api/index.ts'
import { saveBlob, saveRanges } from '../../domain/receive.ts'
import { copyText, toast } from '../../toast.ts'
import { openPreview } from '../../composables/adsHint.ts'
import { useActState } from '../../composables/actState.ts'
import { errText, fileIcon, fmtBytes, isUrl, num } from '../../components/account/util.ts'

const props = defineProps<{ pid: number; tid: number }>()
const router = useRouter()
const back = computed(() => `/p/${props.pid}/targets`)

const t = ref<Target | null>(null)
const page = ref<DLPage | null>(null)
const colors = ref<DLTagColor>({})
const loadErr = ref<unknown>(null)
const newName = ref('')
const error = ref('')
const picking = ref(false)

async function loadPage() {
  if (!t.value) return
  try { page.value = await api.dlPage(t.value.dl_token); colors.value = api.tagColors(t.value.dl_token) } catch (e) { toast(errText(e, '景品を読めませんでした')) }
}
watch(() => props.tid, async () => {
  t.value = null; page.value = null; loadErr.value = null; picking.value = false
  try {
    const found = (await api.listTargets(props.pid, true)).find((x) => x.id === props.tid)
    if (!found) throw Object.assign(new Error('参加者が見つかりません'), { status: 404 })
    t.value = found; newName.value = found.name
    if (!found.is_archived) await loadPage()
  } catch (e) { loadErr.value = e }
}, { immediate: true })

const displayName = computed(() => (t.value ? (t.value.is_archived ? t.value.archived_name ?? t.value.name : t.value.name) : ''))

const shareUrl = computed(() => t.value?.share_url ?? t.value?.dl_url ?? null)
async function copy() { toast(shareUrl.value && (await copyText(shareUrl.value)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした') }
async function rename() {
  error.value = ''
  try { t.value = await api.renameTarget(props.pid, props.tid, newName.value); toast('名前を変更しました') } catch (e) { error.value = errText(e, '変更できませんでした') }
}
async function rotate() {
  const all = t.value?.listener_id ? '。すべてのイベントをまとめたリンクは新しくなりません。そちらも送った場合は、メンバーのページで作り直します' : ''
  if (!confirm(`リンクを再発行します。前のリンクは使えなくなります${all}`)) return
  error.value = ''
  try { t.value = await api.rotateToken(props.pid, props.tid); await loadPage(); toast('新しいリンクを発行しました', { label: 'コピー', run: () => void copy() }) } catch (e) { toast(errText(e, '再発行できませんでした')) }
}
async function archive() {
  if (!t.value || !confirm(`「${t.value.name}」をアーカイブします。受け取りリンクは使えなくなります`)) return
  try { await api.archiveTarget(props.pid, props.tid); toast('アーカイブしました'); router.replace(back.value) } catch (e) { error.value = errText(e, 'アーカイブできませんでした') }
}

const common = computed(() => (page.value ? [...page.value.common_files.map((f) => ({ ...f, text: null as string | null })), ...page.value.common_text_entries.map((x) => ({ ...x, file_size: 0, mime_type: null, text: x.text_content }))] : []))
async function addCommon(f: FileItem) {
  picking.value = false
  try { await api.addCommonFile(props.pid, props.tid, f.id); await loadPage(); toast(`「${f.original_name}」を追加しました`) } catch (e) { toast(errText(e, '追加できませんでした')) }
}
async function addCommonMany(fs: FileItem[]) {
  picking.value = false
  const r = await addEach(fs.map((f) => ({ id: f.id, name: f.original_name })), (id) => api.addCommonFile(props.pid, props.tid, id))
  await loadPage()
  toast(r.failed.length ? `${r.ok} 件を追加しました。追加できなかった物: ${r.failed.join('、')}` : `${r.ok} 件を追加しました`)
}
async function removeCommon(id: number, name: string) {
  try {
    await api.removeCommonFile(props.pid, props.tid, id); await loadPage()
    toast(`「${name}」を外しました`, { label: '元に戻す', run: () => void api.addCommonFile(props.pid, props.tid, id).then(loadPage) })
  } catch (e) { toast(errText(e, '外せませんでした')) }
}

// 獲得した景品（受け取りページと同じ中身）をガチャごとに
const won = computed(() => {
  if (!page.value) return []
  const m = new Map<string, { set: string; items: { key: string; name: string; tag: string | null; sub: string; text: string | null; icon: string }[] }>()
  const push = (set: string | null, it: { key: string; name: string; tag: string | null; sub: string; text: string | null; icon: string }) => {
    const k = set ?? 'その他'
    const g = m.get(k) ?? { set: k, items: [] }
    g.items.push(it); m.set(k, g)
  }
  for (const f of page.value.files) push(f.gacha_set_name, { key: `f${f.id}:${f.gacha_set_id}`, name: f.original_name, tag: f.tag_name, sub: fmtBytes(f.file_size), text: null, icon: fileIcon({ file_type: 'file', mime_type: f.mime_type }) })
  for (const x of page.value.text_entries) push(x.gacha_set_name, { key: `t${x.id}:${x.gacha_set_id}`, name: x.original_name, tag: x.tag_name, sub: '', text: x.text_content, icon: 'text' })
  return [...m.values()]
})

// まとめて保存（#387）: この人の景品を ZIP で出す。範囲は全部（個別の景品も入る）か、当てたガチャのどれか。保存できるファイルが無い人には出さない
const ranges = computed(() => saveRanges(page.value))
const zipSets = computed(() => ranges.value.sets)
const canZip = computed(() => ranges.value.any)
const zipOpen = ref<HTMLDetailsElement>()
const { st: zipState, act: zipAct } = useActState()
async function saveZip(range?: { gacha_set_id?: number }) {
  if (!t.value) return
  zipOpen.value!.open = false
  zipOpen.value!.querySelector('summary')?.focus()
  const note = toast('保存中…')
  try { await zipAct('zip', async () => saveBlob(await api.memberZip(props.pid, t.value!.id, range))); note.update('保存しました') } catch (e) { note.update(errText(e, '保存できませんでした')) }
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish pe-up" :to="back"><Icon name="back" size="sm" />参加者</RouterLink>
        <h1>{{ t ? `${displayName} さん` : '参加者' }}</h1>
        <p class="ph-lead small">このイベントでの景品と受け取りリンクです。</p>
      </div>
      <div v-if="t?.listener_id" class="ph-acts"><RouterLink class="btn" :to="`/listeners/${t.listener_id}`"><Icon name="users" size="sm" />すべてのイベントの記録</RouterLink></div>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!t" class="pe-stack" aria-busy="true" aria-label="読み込み中"><span class="pe-sk pe-sk-a" /><span class="pe-sk pe-sk-b" /></div>

    <div v-else class="pe-stack">
      <p v-if="t.is_archived" class="free-note pe-note"><Icon name="archive" size="sm" /><span class="grow">アーカイブした参加者です。受け取りリンクは停止中で、記録は変更できません。</span></p>

      <section class="pe-stats two" aria-label="数字の要約、このイベント">
        <div class="card pe-stat"><span class="pe-stat-l">受け取る景品</span><span class="pe-stat-n">{{ num(t.prize_count) }}<small>件</small></span></div>
        <div class="card pe-stat"><span class="pe-stat-l">使った pt</span><span class="pe-stat-n">{{ num(t.total_pt_spent) }}<small>pt</small></span></div>
      </section>

      <section class="card" aria-labelledby="lk-h">
        <div class="card-h"><h2 id="lk-h">受け取りリンク</h2><span class="pe-tag" :class="t.is_archived ? 'bad' : 'ok'">{{ t.is_archived ? 'リンク停止中' : '使える' }}</span></div>
        <div v-if="t.is_archived" class="card-b pe-stack-md">
          <p class="small muted">この参加者はアーカイブされているため、受け取りリンクは停止しています。</p>
        </div>
        <div v-else class="card-b pe-stack-md">
          <p class="small pe-url">{{ shareUrl }}</p>
          <div class="pe-act">
            <button class="btn primary" type="button" @click="copy"><Icon name="link" size="sm" />リンクをコピー</button>
            <a class="btn" :href="shareUrl ?? undefined" target="_blank" rel="noopener" @click="openPreview(t?.dl_url)"><Icon name="eye" size="sm" />参加者向けの表示を確認</a>
            <button class="btn" type="button" @click="rotate"><Icon name="refresh" size="sm" />新しいリンクを発行</button>
          </div>
          <p class="hint">間違った人に送った場合は、新しいリンクを発行します。前のリンクは使えなくなり、当たった景品は新しいリンクで受け取れます。</p>
          <div v-if="t?.listener_id" class="pe-act">
            <p class="grow small muted">すべてのイベントをまとめたリンクは新しくなりません。そちらも送った場合は、メンバーのページで作り直します。</p>
            <RouterLink class="btn" :to="`/listeners/${t.listener_id}`">メンバーのページを開く</RouterLink>
          </div>
        </div>
      </section>

      <section class="card" aria-labelledby="won-h" :aria-busy="!t.is_archived && page == null">
        <div class="card-h"><h2 id="won-h">当たった景品</h2><span v-if="!t.is_archived && page" class="pe-count">{{ num(won.reduce((a, g) => a + g.items.length, 0)) }} 件</span>
          <details v-if="!t.is_archived && canZip" ref="zipOpen" class="pe-pick">
            <summary class="btn"><Icon name="download" size="sm" />まとめて保存<Icon name="chevron" size="sm" class="pe-chev" /></summary>
            <div class="pe-menu pe-menu-r">
              <div class="pe-opts">
                <button class="btn quiet" type="button" :disabled="zipState.zip === 'busy'" @click="saveZip()">すべて</button>
                <button v-for="g in zipSets" :key="g.id" class="btn quiet" type="button" :disabled="zipState.zip === 'busy'" @click="saveZip({ gacha_set_id: g.id })">{{ g.name }}</button>
              </div>
            </div>
          </details>
        </div>
        <div v-if="t.is_archived" class="card-b"><p class="small muted">アーカイブした参加者の景品一覧は表示できません。</p></div>
        <ul v-else-if="page == null" class="pe-rows" aria-hidden="true"><li v-for="i in 3" :key="i"><span class="pe-sk pe-w60" /></li></ul>
        <div v-else-if="!won.length" class="pe-empty"><Icon name="gift" /><p class="small muted">まだ当たった景品はありません。</p></div>
        <ul v-else class="pe-rows">
          <template v-for="g in won" :key="g.set">
            <li class="pe-grp"><span class="grow">{{ g.set }}</span><span class="small muted num">{{ num(g.items.length) }} 件</span></li>
            <li v-for="it in g.items" :key="it.key">
              <Rarity box :name="it.tag" :color="it.tag ? colors[it.tag] : null" />
              <span class="pe-main"><span class="pe-title">{{ it.name }}</span>
                <span class="pe-sub"><a v-if="isUrl(it.text)" :href="it.text!" target="_blank" rel="noopener">{{ it.text }}</a><template v-else>{{ it.text ?? it.sub }}</template></span></span>
            </li>
          </template>
        </ul>
      </section>

      <section v-if="!t.is_archived" class="card" aria-labelledby="cm-h">
        <div class="card-h"><h2 id="cm-h">個別の景品</h2><span class="pe-count">{{ num(common.length) }} 件</span></div>
        <ul v-if="common.length" class="pe-rows">
          <li v-for="c in common" :key="c.id">
            <Icon :name="c.text != null ? 'text' : fileIcon({ file_type: 'file', mime_type: c.mime_type })" class="muted" />
            <span class="pe-main"><span class="pe-title">{{ c.original_name }}</span>
              <span class="pe-sub"><a v-if="isUrl(c.text)" :href="c.text!" target="_blank" rel="noopener">{{ c.text }}</a><template v-else>{{ c.text ?? fmtBytes(c.file_size) }}</template></span></span>
            <button class="btn icon quiet" type="button" :aria-label="`${c.original_name} を外す`" @click="removeCommon(c.id, c.original_name)"><Icon name="x" /></button>
          </li>
        </ul>
        <div class="card-b pe-stack-md">
          <div class="pe-act">
            <p class="grow small muted">抽選とは別に、この人だけに渡す景品です。受け取りページに並びます。</p>
            <button class="btn" type="button" :aria-expanded="picking" aria-controls="cm-pick" @click="picking = !picking"><Icon name="plus" size="sm" />個別に景品を追加</button>
          </div>
          <div v-if="picking" id="cm-pick" class="pe-pickbox">
            <FilePicker :pid="pid" label="個別に追加する景品" multiple :exclude="common.map((c) => c.id)" @pick="addCommon" @pick-many="addCommonMany" />
          </div>
        </div>
      </section>

      <details v-if="!t.is_archived" class="card pe-fold">
        <summary class="card-h"><h2>名前の変更</h2><Icon name="chevron" size="sm" class="pe-chev" /></summary>
        <div class="card-b pe-stack-md">
          <form class="pe-addrow" novalidate @submit.prevent="rename">
            <label class="field grow">名前<input v-model="newName" maxlength="40" autocomplete="off" :aria-invalid="!!error" aria-describedby="tg-err" /></label>
            <button class="btn" type="submit" :disabled="!newName.trim() || newName.trim() === t.name">変更</button>
          </form>
          <p id="tg-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
        </div>
      </details>

      <section v-if="!t.is_archived" class="card" aria-labelledby="mx-h">
        <div class="card-h"><h2 id="mx-h">参加者をアーカイブ</h2></div>
        <div class="card-b pe-act">
          <p class="grow small muted">このイベントの参加者から外します。受け取りリンクは使えなくなります。</p>
          <button class="btn danger" type="button" @click="archive"><Icon name="archive" size="sm" />{{ t.name }} さんをアーカイブ</button>
        </div>
      </section>
    </div>
  </main>
</template>
