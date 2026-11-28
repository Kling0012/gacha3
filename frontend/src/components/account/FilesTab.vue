<script setup lang="ts">
import SortTh from '../SortTh.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { useWide } from '../../composables/wide.ts'
import Icon from '../Icon.vue'
import { api, type FileItem, type FileListSummary, type FileQuery } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText, fileIcon, fmtBytes, isUrl, num, optInt } from './util.ts'
import { middleName } from '../../domain/middle.ts'
import { SHARE_LINK_NOTE } from '../../domain/files.ts'
import { KIND_LABEL, KINDS as ITEM_KINDS, kindOfFile, type ItemKind } from '../../domain/prizeKind.ts'

// 景品ファイルは配信者全体の景品ライブラリ（2026-11-22）。pid が無ければ全体の口から
const props = defineProps<{ pid?: number | null }>()
const files = ref<FileItem[] | null>(null)
const summary = ref<FileListSummary | null>(null)
const q = ref('')
const open = ref<number | null>(null)
const editName = ref('')
const editStock = ref('')
const editCost = ref('')
const rowErr = ref('')
const uploading = ref<{ done: number; total: number } | null>(null)
const textOpen = ref(false)
const tLabel = ref('')
const tContent = ref('')
const addErr = ref('')

// 絞り込み（今の本番と同じ 5 項目、畳まずに出す。設計案 見本 2c・P4）。サーバーで絞ってページ送り（#132）
const wide = useWide()
const kind = ref<'' | 'file' | 'text'>('')
const stockSt = ref<NonNullable<FileQuery['stock_status']>>('all')
const sort = ref('created_at:desc')
const size = ref(50)
const page = ref(1)
const total = ref(0)
const pages = ref(0)
const loading = ref(false)
async function load() {
  loading.value = true
  const [sort_by, sort_order] = sort.value.split(':') as [FileQuery['sort_by'], FileQuery['sort_order']]
  try {
    const r = await api.listFiles(props.pid ?? null, { search: q.value.trim() || undefined, file_type: kind.value || undefined, stock_status: stockSt.value, sort_by, sort_order, page: page.value, page_size: size.value })
    files.value = r.items; summary.value = r.summary; total.value = r.total; pages.value = r.pages
  } catch (e) { files.value = []; toast(errText(e, '景品を読めませんでした')) } finally { loading.value = false }
}
onMounted(load)
let timer: ReturnType<typeof setTimeout> | undefined
watch(q, () => { clearTimeout(timer); timer = setTimeout(() => { page.value = 1; void load() }, 250) })
watch([kind, stockSt, sort, size], () => { page.value = 1; void load() })
const go = (p: number) => { page.value = p; void load() }
const shown = computed(() => files.value ?? [])
const filtered = computed(() => !!q.value.trim() || !!kind.value || stockSt.value !== 'all')
const from = computed(() => (total.value ? (page.value - 1) * size.value + 1 : 0))
const to = computed(() => Math.min(total.value, page.value * size.value))
const stockText = (f: FileItem) => (f.stock_quantity == null ? '無制限' : f.stock_quantity === 0 ? '在庫切れ' : `残り ${num(f.stock_quantity)}`) + (f.cost_yen == null ? '' : ` · 原価 ${num(f.cost_yen)}円`)
const int0 = (v: string) => (v.trim() === '0' ? 0 : optInt(v))
const KINDS = [{ v: '', l: 'すべて' }, { v: 'file', l: 'ファイル' }, { v: 'text', l: 'テキスト' }] as const
const STOCKS = [{ v: 'all', l: 'すべて' }, { v: 'unlimited', l: '無制限' }, { v: 'finite', l: '有限' }, { v: 'out_of_stock', l: '在庫切れ' }] as const

function toggle(f: FileItem) {
  rowErr.value = ''
  if (open.value === f.id) { open.value = null; return }
  open.value = f.id; editName.value = f.original_name; editStock.value = f.stock_quantity == null ? '' : String(f.stock_quantity); editCost.value = f.cost_yen == null ? '' : String(f.cost_yen)
}
function replace(f: FileItem) { files.value = (files.value ?? []).map((x) => (x.id === f.id ? f : x)) }
async function rename(f: FileItem) {
  rowErr.value = ''
  try { replace(await api.renameFile(props.pid ?? null, f.id, editName.value)); toast('名前を変えました') } catch (e) { rowErr.value = errText(e, '変えられませんでした') }
}
async function stock(f: FileItem) {
  rowErr.value = ''
  const v = int0(editStock.value)
  try { replace(await api.updateFileStock(props.pid ?? null, f.id, v)); toast(v == null ? '在庫を無制限にしました' : `在庫を ${v} 個にしました`) } catch (e) { rowErr.value = errText(e, '変えられませんでした') }
}
// 発注原価（B-6）。入れた景品だけダッシュボードの原価・利益に入る
async function cost(f: FileItem) {
  rowErr.value = ''
  const v = int0(editCost.value)
  try { replace(await api.updateFileCost(props.pid ?? null, f.id, v)); toast(v == null ? '原価を外しました' : `原価を ${num(v)} 円にしました`) } catch (e) { rowErr.value = errText(e, '変えられませんでした') }
}
// 選んだらすぐ保存する（押す手数を増やさない）
async function setKind(f: FileItem, v: string) {
  rowErr.value = ''
  const k = (v || null) as ItemKind | null
  try { replace(await api.updateFileKind(props.pid ?? null, f.id, k)); toast(k ? `種類を${KIND_LABEL[k]}にしました` : '種類を未設定にしました') } catch (e) { rowErr.value = errText(e, '変えられませんでした') }
}
const typeText = (f: FileItem) => (f.item_kind ? KIND_LABEL[f.item_kind] : f.mime_type?.split('/')[0] ?? 'ファイル')
async function del(f: FileItem) {
  if (!confirm(`「${f.original_name}」を削除します`)) return
  rowErr.value = ''
  try { await api.deleteFile(props.pid ?? null, f.id); open.value = null; toast('削除しました'); await load() } catch (e) { rowErr.value = errText(e, '削除できませんでした') }
}

async function upload(e: Event) {
  const input = e.target as HTMLInputElement
  const list = [...(input.files ?? [])]
  if (!list.length) return
  addErr.value = ''
  uploading.value = { done: 0, total: list.length }
  const failed: string[] = []
  for (const f of list) {
    try { await api.uploadFile(props.pid ?? null, f, null, await kindOfFile(f)) } catch (err) { failed.push(`${f.name}: ${errText(err, '上げられませんでした')}`) }
    uploading.value.done++
  }
  uploading.value = null
  input.value = ''
  if (failed.length) addErr.value = failed.join(' / ')
  if (list.length > failed.length) toast(`${list.length - failed.length} 件を追加しました`)
  await load()
}
async function createText() {
  addErr.value = ''
  if (!tLabel.value.trim() || !tContent.value.trim()) { addErr.value = '名前と中身を入れてください'; return }
  try { await api.createTextFile(props.pid ?? null, { label: tLabel.value, content: tContent.value }); tLabel.value = ''; tContent.value = ''; textOpen.value = false; toast('追加しました'); await load() } catch (e) { addErr.value = errText(e, '追加できませんでした') }
}
</script>

<template>
  <section class="section" aria-labelledby="fl-h">
    <h2 id="fl-h" class="sr-only">景品ファイル</h2>
    <div class="grid2 add">
      <label class="btn file primary" :aria-disabled="!!uploading">
        <Icon name="upload" size="sm" /><span aria-live="polite">{{ uploading ? `アップロード中 ${uploading.done}/${uploading.total}` : 'ファイルを追加' }}</span>
        <input class="sr-only" type="file" multiple :disabled="!!uploading" @change="upload" />
      </label>
      <button class="btn" type="button" :aria-expanded="textOpen" aria-controls="fl-text" @click="textOpen = !textOpen"><Icon name="text" size="sm" />テキスト・リンクを追加</button>
    </div>
    <p class="small muted share"><Icon name="link" size="sm" /><span><b>{{ SHARE_LINK_NOTE.title }}</b>{{ SHARE_LINK_NOTE.body }}</span></p>
    <form v-if="textOpen" id="fl-text" class="stack tform" novalidate @submit.prevent="createText">
      <label class="field">名前<input v-model="tLabel" maxlength="80" autocomplete="off" /></label>
      <label class="field">内容<input v-model="tContent" maxlength="2000" autocomplete="off" placeholder="URL または文章" /></label>
      <button class="btn primary" type="submit">追加</button>
    </form>
    <p class="err" role="alert"><template v-if="addErr"><Icon name="alert" size="sm" />{{ addErr }}</template></p>
    <div class="tools fl-tools" role="search" aria-label="景品の絞り込み">
      <label class="field q">名前・内容で検索<input v-model="q" type="search" autocomplete="off" enterkeyhint="search" /></label>
      <div class="row chiprow">
      <fieldset class="chips"><legend class="small muted">種類</legend>
        <label v-for="k in KINDS" :key="k.v" class="fchip"><input v-model="kind" type="radio" name="fl-kind" :value="k.v" />{{ k.l }}<template v-if="summary && k.v"><span class="num"> {{ k.v === 'file' ? summary.uploaded_file_count : summary.text_entry_count }}</span></template></label>
      </fieldset>
      <fieldset class="chips"><legend class="small muted">在庫</legend>
        <label v-for="k in STOCKS" :key="k.v" class="fchip"><input v-model="stockSt" type="radio" name="fl-stock" :value="k.v" />{{ k.l }}</label>
      </fieldset>
      </div>
      <div class="row sorts">
        <label v-if="!wide" class="field">並べ替え<select v-model="sort">
          <option value="created_at:desc">登録日 新しい順</option><option value="created_at:asc">登録日 古い順</option>
          <option value="original_name:asc">名前 昇順</option><option value="original_name:desc">名前 降順</option>
          <option value="file_size:desc">サイズ 大きい順</option><option value="file_size:asc">サイズ 小さい順</option>
          <option value="stock_quantity:asc">在庫 少ない順</option>
        </select></label>
        <label class="field">表示件数<select v-model.number="size"><option :value="20">20 件</option><option :value="50">50 件</option><option :value="100">100 件</option><option :value="200">200 件</option></select></label>
      </div>
    </div>
    <p class="small muted num" aria-live="polite">{{ num(total) }} 件中 {{ num(from) }}–{{ num(to) }}</p>

    <ul v-if="files == null" class="list" aria-busy="true" aria-label="読み込み中"><li v-for="i in 3" :key="i" class="item"><span class="sk" /></li></ul>
    <div v-else-if="shown.length && wide" class="tablewrap" :aria-busy="loading">
      <table class="tbl">
        <caption class="sr-only">景品ファイル</caption>
        <thead><tr><SortTh v-model="sort" k="original_name" label="名前" /><th scope="col">種類</th><SortTh v-model="sort" k="file_size" label="サイズ" first="desc" right /><SortTh v-model="sort" k="stock_quantity" label="在庫" right /><SortTh v-model="sort" k="created_at" label="登録日" first="desc" /><th scope="col"><span class="sr-only">操作</span></th></tr></thead>
        <tbody>
          <template v-for="f in shown" :key="f.id">
            <tr :class="{ on: open === f.id }">
              <td class="nm" :title="f.original_name"><Icon :name="fileIcon(f)" size="sm" class="muted" /><span>{{ f.file_type === 'file' ? middleName(f.original_name, 40) : f.original_name }}</span></td>
              <td><template v-if="f.file_type === 'text'"><a v-if="isUrl(f.text_content)" :href="f.text_content!" target="_blank" rel="noopener">リンク</a><template v-else>テキスト</template></template><template v-else>{{ typeText(f) }}</template></td>
              <td class="r num">{{ f.file_type === 'text' ? '—' : fmtBytes(f.file_size) }}</td>
              <td class="r num" :class="{ warn: f.stock_quantity === 0 }">{{ stockText(f) }}</td>
              <td class="num">{{ new Date(f.created_at).toLocaleDateString('ja-JP', { month: '2-digit', day: '2-digit' }) }}</td>
              <td class="r"><button class="btn icon quiet" type="button" :aria-label="`${f.original_name} の操作`" :aria-expanded="open === f.id" :aria-controls="`fl-${f.id}`" @click="toggle(f)"><Icon name="more" /></button></td>
            </tr>
            <tr v-if="open === f.id" :id="`fl-${f.id}`"><td colspan="6"><div class="ops row">
              <form class="row end" novalidate @submit.prevent="rename(f)"><label class="field">名前<input v-model="editName" maxlength="120" autocomplete="off" /></label><button class="btn" type="submit" :disabled="!editName.trim() || editName.trim() === f.original_name">変更</button></form>
              <form class="row end" novalidate @submit.prevent="stock(f)"><label class="field">在庫<span class="unit"><input v-model="editStock" class="pt" inputmode="numeric" placeholder="無制限" /><span>個</span></span></label><button class="btn" type="submit">保存</button></form>
              <form class="row end" novalidate @submit.prevent="cost(f)"><label class="field">原価<span class="unit"><input v-model="editCost" class="pt" inputmode="numeric" autocomplete="off" /><span>円</span></span></label><button class="btn" type="submit">保存</button></form>
              <label v-if="f.file_type === 'file'" class="field">種類<select :value="f.item_kind ?? ''" @change="setKind(f, ($event.target as HTMLSelectElement).value)"><option value="">未設定</option><option v-for="k in ITEM_KINDS" :key="k" :value="k">{{ KIND_LABEL[k] }}</option></select></label>
              <button class="btn quiet danger" type="button" @click="del(f)"><Icon name="trash" size="sm" />削除</button>
              <p class="err" role="alert"><template v-if="rowErr"><Icon name="alert" size="sm" />{{ rowErr }}</template></p>
            </div></td></tr>
          </template>
        </tbody>
      </table>
    </div>
    <ul v-else-if="shown.length" class="list" :aria-busy="loading">
      <li v-for="f in shown" :key="f.id">
        <div class="item">
          <Icon :name="fileIcon(f)" class="muted" />
          <span class="grow"><span class="title">{{ f.original_name }}</span>
            <span class="sub num">
              <template v-if="f.file_type === 'text'"><a v-if="isUrl(f.text_content)" class="btn quiet" :href="f.text_content!" target="_blank" rel="noopener">リンク<Icon name="external" size="sm" /></a><template v-else>テキスト</template></template>
              <template v-else><template v-if="f.item_kind">{{ KIND_LABEL[f.item_kind] }} · </template>{{ fmtBytes(f.file_size) }}</template>
              · {{ stockText(f) }}</span></span>
          <button class="btn icon quiet" type="button" :aria-label="`${f.original_name} の操作`" :aria-expanded="open === f.id" :aria-controls="`fl-${f.id}`" @click="toggle(f)"><Icon name="more" /></button>
        </div>
        <div v-if="open === f.id" :id="`fl-${f.id}`" class="ops stack">
          <form class="row end" novalidate @submit.prevent="rename(f)">
            <label class="field grow">名前<input v-model="editName" maxlength="120" autocomplete="off" /></label>
            <button class="btn" type="submit" :disabled="!editName.trim() || editName.trim() === f.original_name">変更</button>
          </form>
          <form class="row end" novalidate @submit.prevent="stock(f)">
            <label class="field grow">在庫<span class="unit"><input v-model="editStock" class="pt" inputmode="numeric" placeholder="無制限" /><span>個</span></span></label>
            <button class="btn" type="submit">保存</button>
          </form>
          <form class="row end" novalidate @submit.prevent="cost(f)">
            <label class="field grow">原価<span class="unit"><input v-model="editCost" class="pt" inputmode="numeric" autocomplete="off" /><span>円</span></span></label>
            <button class="btn" type="submit">保存</button>
          </form>
          <label v-if="f.file_type === 'file'" class="field grow">種類<select :value="f.item_kind ?? ''" @change="setKind(f, ($event.target as HTMLSelectElement).value)"><option value="">未設定</option><option v-for="k in ITEM_KINDS" :key="k" :value="k">{{ KIND_LABEL[k] }}</option></select></label>
          <p class="err" role="alert"><template v-if="rowErr"><Icon name="alert" size="sm" />{{ rowErr }}</template></p>
          <button class="btn quiet danger del" type="button" @click="del(f)"><Icon name="trash" size="sm" />削除</button>
        </div>
      </li>
    </ul>
    <div v-else-if="!filtered" class="empty"><Icon name="gift" /><p>景品ファイルなし</p></div>
    <p v-else class="small muted">該当なし</p>
    <nav v-if="pages > 1" class="pager row" aria-label="ページ">
      <button class="btn quiet" type="button" :disabled="page <= 1 || loading" @click="go(page - 1)"><Icon name="back" size="sm" />前</button>
      <span class="num small">{{ page }} / {{ pages }}</span>
      <button class="btn quiet" type="button" :disabled="page >= pages || loading" @click="go(page + 1)">次<Icon name="chevron" size="sm" /></button>
    </nav>

    <footer v-if="wide && summary" class="statusbar num" aria-label="景品ファイルの状態">
      <span>{{ num(summary.total_files) }} 件</span><span>{{ fmtBytes(summary.total_bytes) }}</span><span>無制限 {{ num(summary.unlimited_stock_count) }}</span>
      <span :class="{ warn: summary.out_of_stock_count }">在庫切れ {{ num(summary.out_of_stock_count) }}</span>
    </footer>
  </section>
</template>

<style scoped>
.sk { display: block; height: 16px; width: 60%; }
.ops { padding: 0 var(--space-4) var(--space-4); gap: var(--space-2); }
.end { align-items: flex-end; }
.del { justify-self: start; }
.add { margin-top: var(--space-2); }
.add .btn { white-space: normal; text-align: center; }
.file:focus-within { outline: 3px solid var(--color-ring); outline-offset: 2px; }
.add { margin-bottom: var(--space-2); }
.share { display: flex; gap: var(--space-2); align-items: flex-start; margin: 0 0 var(--space-2); }
.share > :first-child { flex: none; margin-top: 2px; }
@media (min-width: 720px) { .add { display: flex; gap: var(--space-2); } .tform { max-width: 560px; } }
.chiprow { flex-wrap: wrap; gap: var(--space-2) var(--space-6); }
@media (min-width: 1024px) {
  .fl-tools { grid-template-columns: minmax(240px, 1fr) auto; }
  .fl-tools .q { grid-column: 1; grid-row: 1; }
  .fl-tools .sorts { grid-column: 2; grid-row: 1; }
  .fl-tools .chiprow { grid-column: 1 / -1; }
}
</style>
