<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import Rarity from '../../components/Rarity.vue'
import FilePicker from '../../components/account/FilePicker.vue'
import { addEach } from '../../domain/pickMany.ts'
import LoadError from '../../components/account/LoadError.vue'
import { api, type DLPage, type DLTagColor, type FileItem, type Target } from '../../api/index.ts'
import { copyText, toast } from '../../toast.ts'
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
    const found = (await api.listTargets(props.pid)).find((x) => x.id === props.tid)
    if (!found) throw Object.assign(new Error('メンバーが見つかりません'), { status: 404 })
    t.value = found; newName.value = found.name
    await loadPage()
  } catch (e) { loadErr.value = e }
}, { immediate: true })

const shareUrl = computed(() => t.value?.share_url ?? t.value?.dl_url ?? null)
async function copy() { toast(shareUrl.value && (await copyText(shareUrl.value)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした') }
async function rename() {
  error.value = ''
  try { t.value = await api.renameTarget(props.pid, props.tid, newName.value); toast('名前を変えました') } catch (e) { error.value = errText(e, '変えられませんでした') }
}
async function rotate() {
  if (!confirm('リンクを作り直します。前のリンクは使えなくなります')) return
  error.value = ''
  try { t.value = await api.rotateToken(props.pid, props.tid); await loadPage(); toast('新しいリンクを作りました', { label: 'コピー', run: () => void copy() }) } catch (e) { error.value = errText(e, '作り直せませんでした') }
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
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink :to="back" label="メンバー一覧へ" />
      <h1>{{ t?.name ?? 'メンバー' }}</h1>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!t" class="stack" aria-busy="true" aria-label="読み込み中"><span class="sk a" /><span class="sk b" /></div>

    <div v-else class="stack">
      <div class="linkrow">
        <p class="small muted url">{{ shareUrl }}</p>
        <div class="grid2">
          <button class="btn primary" type="button" @click="copy"><Icon name="copy" size="sm" />リンクをコピー</button>
          <a class="btn" :href="shareUrl ?? undefined" target="_blank" rel="noopener"><Icon name="external" size="sm" />開く</a>
        </div>
      </div>
      <dl class="stats">
        <div><dt class="small muted">景品</dt><dd class="num">{{ num(t.prize_count) }}</dd></div>
        <div><dt class="small muted">使った pt</dt><dd class="num">{{ num(t.total_pt_spent) }}</dd></div>
      </dl>
      <RouterLink v-if="t.listener_id" class="btn quiet start" :to="`/listeners/${t.listener_id}`"><Icon name="users" size="sm" />この人の全部のプロジェクト</RouterLink>

      <details class="fold manage">
        <summary>管理</summary>
        <div class="body">
          <form class="row end" novalidate @submit.prevent="rename">
            <label class="field grow">名前<input v-model="newName" maxlength="40" autocomplete="off" :aria-invalid="!!error" aria-describedby="tg-err" /></label>
            <button class="btn" type="submit" :disabled="!newName.trim() || newName.trim() === t.name">変える</button>
          </form>
          <p id="tg-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
          <button class="btn quiet start" type="button" @click="rotate"><Icon name="refresh" size="sm" />リンクを作り直す</button>
          <button class="btn quiet danger start" type="button" @click="archive"><Icon name="archive" size="sm" />アーカイブ</button>
        </div>
      </details>


      <section class="section" aria-labelledby="cm-h">
        <h2 id="cm-h">個別の景品</h2>
        <ul v-if="common.length" class="list">
          <li v-for="c in common" :key="c.id" class="item">
            <Icon :name="c.text != null ? 'text' : fileIcon({ file_type: 'file', mime_type: c.mime_type })" class="muted" />
            <span class="grow"><span class="title">{{ c.original_name }}</span>
              <span class="sub"><a v-if="isUrl(c.text)" :href="c.text!" target="_blank" rel="noopener">{{ c.text }}</a><template v-else>{{ c.text ?? fmtBytes(c.file_size) }}</template></span></span>
            <button class="btn icon quiet" type="button" :aria-label="`${c.original_name} を外す`" @click="removeCommon(c.id, c.original_name)"><Icon name="x" /></button>
          </li>
        </ul>
        <button class="btn" type="button" :aria-expanded="picking" aria-controls="cm-pick" @click="picking = !picking"><Icon name="plus" size="sm" />個別に景品を追加</button>
        <div v-if="picking" id="cm-pick" class="pick">
          <FilePicker :pid="pid" label="個別に追加する景品" multiple :exclude="common.map((c) => c.id)" @pick="addCommon" @pick-many="addCommonMany" />
        </div>
      </section>

      <section class="section" aria-labelledby="won-h">
        <h2 id="won-h">獲得した景品</h2>
        <ul v-if="page == null" class="list" aria-hidden="true"><li v-for="i in 3" :key="i" class="item"><span class="sk l" /></li></ul>
        <div v-else-if="!won.length" class="empty"><Icon name="inbox" /><p>まだありません</p></div>
        <section v-for="g in won" :key="g.set" class="group" :aria-label="g.set">
          <h3 class="h3">{{ g.set }}</h3>
          <ul class="list">
            <li v-for="it in g.items" :key="it.key" class="item">
              <span class="rar"><Rarity :name="it.tag" :color="it.tag ? colors[it.tag] : null" /></span>
              <span class="grow"><span class="title">{{ it.name }}</span>
                <span class="sub"><a v-if="isUrl(it.text)" :href="it.text!" target="_blank" rel="noopener">{{ it.text }}</a><template v-else>{{ it.text ?? it.sub }}</template></span></span>
            </li>
          </ul>
        </section>
      </section>
    </div>
  </main>
</template>

<style scoped>
.sk.a { display: block; height: 100px; }
.sk.b { display: block; height: 240px; }
.sk.l { display: block; height: 16px; width: 60%; }
.linkrow { display: grid; gap: var(--space-2); }
.url { overflow-wrap: anywhere; }
.stats { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-2); margin: 0; }
.stats > div { padding: var(--space-3) var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.stats dd { margin: 0; font-size: var(--text-xl); font-weight: 700; }
.manage { border-radius: var(--radius-lg); }
.end { align-items: flex-end; }
.start { justify-self: start; }
.pick { padding: var(--space-3); background: var(--color-muted); border-radius: var(--radius-lg); }
.group { display: grid; gap: var(--space-2); }
.group + .group { margin-top: var(--space-2); }
.h3 { margin: 0; padding: 0 var(--space-1); font-size: var(--text-sm); font-weight: 600; color: var(--color-foreground); }
.rar { width: 56px; flex: none; }
.sub a { overflow-wrap: anywhere; }
</style>
