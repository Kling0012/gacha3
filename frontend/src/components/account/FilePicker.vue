<script setup lang="ts">
// イベントの景品ファイルから 1 つ選ぶ（その場で上げる・テキストを作るもここ）。景品の添付と、リスナーへの個別の景品で使う。
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import { api, type FileItem } from '../../api/index.ts'
import { errText, fileIcon, fmtBytes } from './util.ts'

// multiple: チェックで複数選んでまとめて渡す（リスナーの個別の景品）
const props = defineProps<{ pid: number; label: string; exclude?: number[]; multiple?: boolean }>()
const emit = defineEmits<{ pick: [f: FileItem]; pickMany: [fs: FileItem[]] }>()

const STEP = 50
const files = ref<FileItem[] | null>(null)
const total = ref(0)
const page = ref(1)
const pages = ref(0)
const q = ref('')
const loading = ref(false)
const loadingMore = ref(false)
const busy = ref(false)
const error = ref('')
const textOpen = ref(false)
const tLabel = ref('')
const tContent = ref('')
const uid = Math.random().toString(36).slice(2, 8)

const selected = ref<Map<number, FileItem>>(new Map())
const selectedCount = computed(() => selected.value.size)
function toggleFile(f: FileItem) {
  const next = new Map(selected.value)
  if (next.has(f.id)) next.delete(f.id)
  else next.set(f.id, f)
  selected.value = next
}
function addSelected() {
  const fs = [...selected.value.values()]
  selected.value = new Map()
  if (fs.length) emit('pickMany', fs)
}

let seq = 0
async function load(nextPage: number, append: boolean) {
  const mySeq = ++seq
  if (append) loadingMore.value = true
  else loading.value = true
  error.value = ''
  try {
    const r = await api.listFiles(props.pid, {
      search: q.value.trim() || undefined,
      exclude_ids: props.exclude?.length ? props.exclude : undefined,
      page: nextPage,
      page_size: STEP,
      include_summary: false,
      include_text_content: false,
    })
    if (mySeq !== seq) return
    files.value = append ? [...(files.value ?? []), ...r.items] : r.items
    total.value = r.total
    page.value = r.page
    pages.value = r.pages
  } catch (e) {
    if (mySeq !== seq) return
    error.value = errText(e, 'ファイルを読めませんでした')
    if (!append) files.value = []
  } finally {
    if (mySeq === seq) {
      loading.value = false
      loadingMore.value = false
    }
  }
}

onMounted(() => { void load(1, false) })

let timer: ReturnType<typeof setTimeout> | undefined
watch(q, () => {
  clearTimeout(timer)
  timer = setTimeout(() => { void load(1, false) }, 250)
})
const excludeKey = computed(() => (props.exclude ?? []).join(','))
watch(excludeKey, () => {
  clearTimeout(timer)
  if (props.exclude?.length) {
    const ex = new Set(props.exclude)
    const next = new Map(selected.value)
    let changed = false
    for (const id of ex) if (next.delete(id)) changed = true
    if (changed) selected.value = next
  }
  void load(1, false)
})
onBeforeUnmount(() => clearTimeout(timer))

const shown = computed(() => files.value ?? [])
const rest = computed(() => Math.max(0, total.value - shown.value.length))
const allShownOn = computed(() => shown.value.length > 0 && shown.value.every((f) => selected.value.has(f.id)))
function selectShown() {
  const next = new Map(selected.value)
  if (allShownOn.value) {
    for (const f of shown.value) next.delete(f.id)
  } else {
    for (const f of shown.value) next.set(f.id, f)
  }
  selected.value = next
}
function loadMore() {
  if (loadingMore.value || loading.value || rest.value <= 0) return
  void load(page.value + 1, true)
}

async function upload(e: Event) {
  const input = e.target as HTMLInputElement
  const f = input.files?.[0]
  if (!f) return
  busy.value = true; error.value = ''
  try { emit('pick', await api.uploadFile(props.pid, f)) } catch (err) { error.value = errText(err, '上げられませんでした') } finally { busy.value = false; input.value = '' }
}
async function createText() {
  if (!tLabel.value.trim() || !tContent.value.trim()) { error.value = '名前と中身を入れてください'; return }
  busy.value = true; error.value = ''
  try { emit('pick', await api.createTextFile(props.pid, { label: tLabel.value, content: tContent.value })) } catch (err) { error.value = errText(err, '作れませんでした') } finally { busy.value = false }
}
</script>

<template>
  <div class="picker" role="group" :aria-label="label" :aria-busy="busy || loading || loadingMore || files == null">
    <label v-if="total > 8 || q !== ''" class="field">探す
      <input v-model="q" type="search" autocomplete="off" />
    </label>
    <ul v-if="files == null" class="list" aria-hidden="true"><li v-for="i in 3" :key="i" class="item"><span class="sk line" /></li></ul>
    <div v-if="multiple && shown.length" class="row phead">
      <label class="check small"><input type="checkbox" :checked="allShownOn" @change="selectShown" />表示中をすべて選択</label>
      <span class="small muted num grow r">{{ total }} 件</span>
    </div>
    <ul v-if="files != null && shown.length" class="list scroll">
      <li v-for="f in shown" :key="f.id">
        <label v-if="multiple" class="item pick check">
          <input type="checkbox" :checked="selected.has(f.id)" @change="toggleFile(f)" />
          <Icon :name="fileIcon(f)" class="muted" />
          <span class="grow"><span class="title">{{ f.original_name }}</span>
            <span class="sub num">{{ f.file_type === 'text' ? 'テキスト・リンク' : fmtBytes(f.file_size) }}</span></span>
        </label>
        <button v-else class="item pick" type="button" @click="emit('pick', f)">
          <Icon :name="fileIcon(f)" class="muted" />
          <span class="grow"><span class="title">{{ f.original_name }}</span>
            <span class="sub num">{{ f.file_type === 'text' ? 'テキスト・リンク' : fmtBytes(f.file_size) }}</span></span>
        </button>
      </li>
    </ul>
    <p v-else-if="files != null" class="small muted">{{ q.trim() ? '見つかりません' : 'ファイルがありません' }}</p>
    <button v-if="rest > 0" class="btn quiet more" type="button" :disabled="loadingMore || loading" @click="loadMore">さらに表示<span class="num muted">残り {{ rest }} 件</span></button>
    <button v-if="multiple && (shown.length || selectedCount)" class="btn primary" type="button" :disabled="!selectedCount" @click="addSelected">{{ selectedCount ? `選んだ ${selectedCount} 件を追加` : '選んで追加' }}</button>
    <div class="row wrap">
      <label class="btn file" :aria-disabled="busy"><Icon name="upload" size="sm" />{{ busy ? '上げています…' : '新しいファイル' }}
        <input class="sr-only" type="file" :disabled="busy" @change="upload" /></label>
      <button class="btn quiet" type="button" :aria-expanded="textOpen" :aria-controls="`tx-${uid}`" @click="textOpen = !textOpen"><Icon name="text" size="sm" />テキスト・リンク</button>
    </div>
    <form v-if="textOpen" :id="`tx-${uid}`" class="stack tx" novalidate @submit.prevent="createText">
      <label class="field">名前<input v-model="tLabel" maxlength="80" autocomplete="off" /></label>
      <label class="field">中身<input v-model="tContent" maxlength="2000" autocomplete="off" placeholder="URL か文章" /></label>
      <button class="btn" type="submit" :disabled="busy">作って選ぶ</button>
    </form>
    <p class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
  </div>
</template>

<style scoped>
.picker { display: grid; gap: var(--space-2); }
.pick.check { cursor: pointer; }
.pick.check input { width: 20px; height: 20px; flex: none; margin: 0; }
.scroll { max-height: min(56vh, 480px); overflow-y: auto; }
.phead { align-items: center; gap: var(--space-2); }
.phead .check { display: inline-flex; align-items: center; gap: var(--space-2); min-height: 44px; cursor: pointer; }
.phead .check input { width: 20px; height: 20px; margin: 0; }
.r { text-align: right; }
.more { justify-self: start; gap: var(--space-2); }
.pick { width: 100%; border: 0; background: transparent; color: inherit; font: inherit; text-align: left; min-height: 52px; }
@media (hover: hover) and (pointer: fine) { .pick:hover { background: var(--color-muted); } }
.line { display: block; height: 16px; width: 60%; }
.wrap { flex-wrap: wrap; }
.file:focus-within { outline: 3px solid var(--color-ring); outline-offset: 2px; }
.tx { gap: var(--space-2); }
</style>
