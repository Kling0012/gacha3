<script setup lang="ts">
// ファイルの画面（docs/design/mock の viewFiles、2026-11-28）: 見出し・「ファイル景品のしくみ」・使用容量・絞り込み・ファイルのカード。
// カードの「編集」で、名前・在庫・原価・種類をその場で変える（前の表と一覧の操作をそのまま持つ）。
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import PlanHint from '../PlanHint.vue'
import { storageHint } from '../../domain/planHint.ts'
import { api, type FileItem, type FileListSummary, type FileQuery } from '../../api/index.ts'
import { paid, type MyPlan } from '../../api/paid.ts'
import { features } from '../../store/features.ts'
import { toast } from '../../toast.ts'
import { errText, fileIcon, fmtBytes, isUrl, num, optInt } from './util.ts'
import { middleName } from '../../domain/middle.ts'
import { SHARE_LINK_NOTE, capName, guideOpenAt } from '../../domain/files.ts'
import { usagePct } from '../../domain/listing.ts'
import { bytesLabel } from '../../domain/plan.ts'
import { KIND_LABEL, KINDS as ITEM_KINDS, kindOfFile, type ItemKind } from '../../domain/prizeKind.ts'
import { mediaOf } from '../../domain/receive.ts'

// 景品ファイルは配信者全体の景品ライブラリ（2026-11-22）。pid が無ければ全体の口から
const props = defineProps<{ pid?: number | null }>()
// 使用容量の上限は /api/me/plan（課金の無い設置でも読める）。読めなければ棒を出さず、使った量だけ出す
const plan = ref<MyPlan | null>(null)
onMounted(() => { paid.plan().then((p) => { plan.value = p }).catch(() => {}) })
const used = computed(() => summary.value?.total_bytes ?? 0)
const pct = computed(() => usagePct(used.value, plan.value?.quota_bytes ?? null))
// 「ファイル景品のしくみ」は閉じたらそのまま（次に開いた時も閉じて出す）。狭い画面だけ最初から畳む
const GUIDE_KEY = 'gacha3-files-guide'
const guideOpen = ref(guideOpenAt(localStorage.getItem(GUIDE_KEY), window.innerWidth <= 767))
// 狭い画面の絞り込み（並べ替え・表示件数・札）は畳んでおく。PC では元の並びのまま出す
const moreOpen = ref(false)
const mqNarrow = matchMedia('(max-width: 767px)')
const narrow = ref(mqNarrow.matches)
const onNarrow = (e: MediaQueryListEvent) => { narrow.value = e.matches }
mqNarrow.addEventListener('change', onNarrow)
onBeforeUnmount(() => mqNarrow.removeEventListener('change', onNarrow))
function onGuide(e: Event) { guideOpen.value = (e.target as HTMLDetailsElement).open; localStorage.setItem(GUIDE_KEY, guideOpen.value ? 'open' : 'closed') }
const files = ref<FileItem[] | null>(null)
const summary = ref<FileListSummary | null>(null)
const q = ref('')
const open = ref<number | null>(null)
const editName = ref('')
const editStock = ref('')
const editCost = ref('')
const editTranscript = ref('')
const captionBusy = ref(false)
const rowErr = ref('')
const uploading = ref<{ done: number; total: number } | null>(null)
const textOpen = ref(false)
const tLabel = ref('')
const tContent = ref('')
const addErr = ref('')

// 絞り込み（今の本番と同じ 5 項目、畳まずに出す。設計案 見本 2c・P4）。サーバーで絞ってページ送り（#132）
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
// 種類の札の数はライブラリ全体の数（絞り込みに関係なく同じ）
const kindCount = (v: '' | 'file' | 'text') => (!summary.value ? 0 : v === 'file' ? summary.value.uploaded_file_count : v === 'text' ? summary.value.text_entry_count : summary.value.total_files)

function toggle(f: FileItem) {
  rowErr.value = ''
  if (open.value === f.id) { open.value = null; return }
  open.value = f.id; editName.value = f.original_name; editStock.value = f.stock_quantity == null ? '' : String(f.stock_quantity); editCost.value = f.cost_yen == null ? '' : String(f.cost_yen); editTranscript.value = f.transcript ?? ''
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
const mediaKind = (f: FileItem) => (f.file_type === 'file' ? mediaOf(f.item_kind, f.mime_type) : null)
async function saveTranscript(f: FileItem) {
  rowErr.value = ''
  const v = editTranscript.value.trim() || null
  try {
    const updated = await api.updateFileTranscript(props.pid ?? null, f.id, v)
    replace(updated)
    editTranscript.value = updated.transcript ?? ''
    toast(v ? '文字起こしを保存しました' : '文字起こしを削除しました')
  } catch (e) { rowErr.value = errText(e, '文字起こしを保存できませんでした') }
}
async function uploadCaption(f: FileItem, e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  rowErr.value = ''
  captionBusy.value = true
  try {
    replace(await api.uploadFileCaption(props.pid ?? null, f.id, file))
    toast('字幕（.vtt）をアップロードしました')
  } catch (err) {
    rowErr.value = errText(err, '字幕をアップロードできませんでした')
  } finally {
    captionBusy.value = false
    input.value = ''
  }
}
async function removeCaption(f: FileItem) {
  rowErr.value = ''
  captionBusy.value = true
  try {
    replace(await api.deleteFileCaption(props.pid ?? null, f.id))
    toast('字幕を削除しました')
  } catch (err) {
    rowErr.value = errText(err, '字幕を削除できませんでした')
  } finally {
    captionBusy.value = false
  }
}
const MEDIA: Record<string, string> = { image: '画像', video: '動画', audio: '音声' }
const typeText = (f: FileItem) => (f.item_kind ? KIND_LABEL[f.item_kind] : MEDIA[f.mime_type?.split('/')[0] ?? ''] ?? 'その他')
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
  <header class="ph">
    <div class="ph-t">
      <h1>ファイル</h1>
      <p class="ph-lead">景品として渡す画像・音声などを置いておく場所です。どのイベントの景品にも使えます。</p>
    </div>
    <div class="ph-acts">
      <button class="btn" type="button" :aria-expanded="textOpen" aria-controls="fl-text" @click="textOpen = !textOpen"><Icon name="text" size="sm" />テキスト・リンクを追加</button>
      <label class="btn file primary" :aria-disabled="!!uploading">
        <Icon name="upload" size="sm" /><span aria-live="polite">{{ uploading ? `アップロード中 ${uploading.done}/${uploading.total}` : 'アップロード' }}</span>
        <input class="sr-only" type="file" multiple :disabled="!!uploading" @change="upload" />
      </label>
    </div>
  </header>

  <div class="fl-stack">
    <form v-if="textOpen" id="fl-text" class="card card-b stack tform" novalidate @submit.prevent="createText">
      <label class="field">名前<input v-model="tLabel" maxlength="80" autocomplete="off" /></label>
      <label class="field">内容<input v-model="tContent" maxlength="2000" autocomplete="off" placeholder="URL または文章" /></label>
      <button class="btn primary" type="submit">追加</button>
    </form>
    <p class="err" role="alert"><template v-if="addErr"><Icon name="alert" size="sm" />{{ addErr }}</template></p>

    <details class="card fguide" :open="guideOpen" @toggle="onGuide">
      <summary><Icon name="chevron" size="sm" class="chev" /><span class="fg-t">ファイル景品のしくみ</span><span class="small muted fg-s">置いておけば、当たった人が自分で受け取ります</span></summary>
      <div class="fguide-b">
        <ol class="fguide-steps">
          <li><span class="step-n num">1</span><div><p class="fg-st">ここにアップロード</p><p class="small muted">ボイス・画像・動画・PDF などを置きます。一度置けば、すべてのイベントのガチャで使えます。</p></div></li>
          <li><span class="step-n num">2</span><div><p class="fg-st">景品に割り当てる</p><p class="small muted">ガチャの中身で、景品に渡すファイルを選びます。同じファイルをいくつの景品に使っても、容量は 1 つ分です。</p></div></li>
          <li><span class="step-n num">3</span><div><p class="fg-st">当たった人が自分で受け取る</p><p class="small muted">抽選すると、その人の受け取りページに当たったファイルが並びます。リンクを送れば配り終わりです。期限はなく、まとめて保存もできます。</p></div></li>
        </ol>
        <p class="free-note"><Icon name="check" size="sm" /><span><b>テキストの景品は無制限です。</b>肩書き・シリアルコード・メッセージなどの文字だけの景品は容量を使いません。この画面の「テキスト・リンクを追加」か、ガチャの中身でファイルを選ぶ所の「テキスト・リンク」で作ります。</span></p>
        <p class="free-note share"><Icon name="link" size="sm" /><span><b>{{ SHARE_LINK_NOTE.title }}</b>{{ SHARE_LINK_NOTE.body }}</span></p>
      </div>
    </details>

    <section class="card card-b meter" aria-label="容量">
      <span class="meter-top"><span class="fg-st">使用容量</span><span class="num">{{ fmtBytes(used) }}<template v-if="plan"> / {{ bytesLabel(plan.quota_bytes) }}</template></span></span>
      <span v-if="pct != null" class="meter-bar" role="img" :aria-label="`容量の ${pct}% を使用`"><i :style="{ '--w': `${pct}%` }" /></span>
      <span class="small muted"><template v-if="plan">{{ capName(plan.tier) }}の容量です。</template><template v-if="summary">{{ num(summary.uploaded_file_count) }} 件の合計です。</template>テキスト・リンクの景品は数えません。大きなファイルは、クラウドストレージの共有リンクで渡せます。<RouterLink v-if="features.billing" class="linkish inline" to="/plan">プランを表示</RouterLink></span>
    </section>
    <PlanHint kind="storage" :text="storageHint(features.billing, plan, used)" />

    <div class="card toolbar fl-tools" role="search" aria-label="ファイルを検索・並べ替える">
      <label class="field q">検索<input v-model="q" type="search" autocomplete="off" enterkeyhint="search" placeholder="名前・内容" /></label>
      <button class="btn quiet fl-more-btn" type="button" :aria-expanded="moreOpen" @click="moreOpen = !moreOpen">絞り込み<Icon name="chevron" size="sm" class="chev" /></button>
      <label v-show="moreOpen || !narrow" class="field">並べ替え<select v-model="sort">
        <option value="created_at:desc">新しい順</option><option value="created_at:asc">古い順</option>
        <option value="original_name:asc">名前順</option><option value="original_name:desc">名前の逆順</option>
        <option value="file_size:desc">大きい順</option><option value="file_size:asc">小さい順</option>
        <option value="stock_quantity:asc">在庫の少ない順</option>
      </select></label>
      <label v-show="moreOpen || !narrow" class="field">表示件数<select v-model.number="size"><option :value="20">20 件</option><option :value="50">50 件</option><option :value="100">100 件</option><option :value="200">200 件</option></select></label>
      <div v-show="moreOpen || !narrow" class="chiprow">
        <fieldset class="chips"><legend class="small muted">種類</legend>
          <label v-for="k in KINDS" :key="k.v" class="fchip"><input v-model="kind" type="radio" name="fl-kind" :value="k.v" />{{ k.l }}<span v-if="summary" class="num muted">{{ num(kindCount(k.v)) }}</span></label>
        </fieldset>
        <fieldset class="chips"><legend class="small muted">在庫</legend>
          <label v-for="k in STOCKS" :key="k.v" class="fchip"><input v-model="stockSt" type="radio" name="fl-stock" :value="k.v" />{{ k.l }}</label>
        </fieldset>
      </div>
    </div>

    <p class="small muted num" aria-live="polite">{{ num(total) }} 件中 {{ num(from) }}–{{ num(to) }}<template v-if="summary"> · 無制限 {{ num(summary.unlimited_stock_count) }} · <span :class="{ warn: summary.out_of_stock_count }">在庫切れ {{ num(summary.out_of_stock_count) }}</span></template></p>

    <ul v-if="files == null" class="files" aria-busy="true" aria-label="読み込み中"><li v-for="i in 4" :key="i" class="card ftile"><span class="fthumb sk" /><span class="sk l1" /></li></ul>
    <ul v-else-if="shown.length" class="files" :aria-busy="loading" aria-label="ファイルの一覧">
      <li v-for="f in shown" :key="f.id" class="card ftile" :class="{ open: open === f.id }">
        <span class="fthumb" aria-hidden="true"><Icon :name="fileIcon(f)" /></span>
        <span class="ft-main">
          <span class="ft-name" :title="f.original_name">{{ f.file_type === 'file' ? middleName(f.original_name, 40) : f.original_name }}</span>
          <span class="small muted num ft-sub">
            <template v-if="f.file_type === 'text'"><a v-if="isUrl(f.text_content)" :href="f.text_content!" target="_blank" rel="noopener">リンク<Icon name="external" size="sm" /></a><template v-else>テキスト</template></template>
            <template v-else>{{ typeText(f) }} · {{ fmtBytes(f.file_size) }}</template>
          </span>
          <span class="small num" :class="{ warn: f.stock_quantity === 0 }">{{ stockText(f) }}</span>
        </span>
        <span class="ft-acts">
          <button class="btn quiet" type="button" :aria-label="`${f.original_name} を編集`" :aria-expanded="open === f.id" :aria-controls="`fl-${f.id}`" @click="toggle(f)"><Icon name="edit" size="sm" />編集</button>
          <button class="btn quiet danger" type="button" :aria-label="`${f.original_name} を削除`" @click="del(f)"><Icon name="trash" size="sm" />削除</button>
        </span>
        <div v-if="open === f.id" :id="`fl-${f.id}`" class="ops">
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
          <label v-if="f.file_type === 'file'" class="field">種類<select :value="f.item_kind ?? ''" @change="setKind(f, ($event.target as HTMLSelectElement).value)"><option value="">未設定</option><option v-for="k in ITEM_KINDS" :key="k" :value="k">{{ KIND_LABEL[k] }}</option></select></label>
          <form v-if="mediaKind(f)" class="ops-wide stack" novalidate @submit.prevent="saveTranscript(f)">
            <label class="field">文字起こし（任意）<textarea v-model="editTranscript" rows="4" placeholder="セリフや音声の内容を入力（受け取りページで表示されます）" /></label>
            <div class="row">
              <button class="btn" type="submit">文字起こしを保存</button>
              <span class="xs muted">空にして保存すると削除されます</span>
            </div>
          </form>
          <div v-if="mediaKind(f) === 'video'" class="ops-wide caption-box">
            <span class="small">字幕（WebVTT / .vtt）: <strong>{{ f.has_caption ? `設定済み（${f.caption_lang || 'ja'}）` : '未設定' }}</strong></span>
            <div class="row">
              <label class="btn file" :aria-disabled="captionBusy">
                <Icon name="upload" size="sm" /><span>{{ captionBusy ? '処理中…' : f.has_caption ? '字幕を差し替え' : '字幕 (.vtt) をアップロード' }}</span>
                <input class="sr-only" type="file" accept=".vtt,text/vtt" :disabled="captionBusy" @change="uploadCaption(f, $event)" />
              </label>
              <button v-if="f.has_caption" class="btn quiet danger" type="button" :disabled="captionBusy" @click="removeCaption(f)"><Icon name="trash" size="sm" />字幕を削除</button>
            </div>
          </div>
          <p class="err ops-wide" role="alert"><template v-if="rowErr"><Icon name="alert" size="sm" />{{ rowErr }}</template></p>
        </div>
      </li>
    </ul>
    <div v-else-if="!filtered" class="card empty">
      <Icon name="folder" />
      <p class="fg-st">ファイルがまだありません</p>
      <p class="small muted">最初の 1 つをアップロードすると、ガチャの景品に選べるようになります。</p>
      <label class="btn file primary" :aria-disabled="!!uploading">
        <Icon name="upload" size="sm" />最初のファイルをアップロード
        <input class="sr-only" type="file" multiple :disabled="!!uploading" @change="upload" />
      </label>
    </div>
    <div v-else class="card empty"><Icon name="search" /><p class="small muted">{{ q.trim() ? `「${q.trim()}」に合うファイルはありません。` : 'この絞り込みに合うファイルはありません。' }}</p></div>
    <nav v-if="pages > 1" class="pager row" aria-label="ページ">
      <button class="btn quiet" type="button" :disabled="page <= 1 || loading" @click="go(page - 1)"><Icon name="back" size="sm" />前</button>
      <span class="num small">{{ page }} / {{ pages }}</span>
      <button class="btn quiet" type="button" :disabled="page >= pages || loading" @click="go(page + 1)">次<Icon name="chevron" size="sm" /></button>
    </nav>
  </div>
</template>

<style scoped>
.fl-stack { display: grid; gap: var(--space-6); }
.fl-stack > .err:empty { display: none; }
.file:focus-within { outline: 3px solid var(--color-ring); outline-offset: 2px; }
.tform { max-width: 560px; }
/* ファイル景品のしくみ: 見出しを押すと開け閉めできる。3 つの手順は狭い画面で縦に並べる */
.fguide > summary { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); min-height: 56px; padding: var(--space-3) var(--space-4); list-style: none; }
.fguide > summary::-webkit-details-marker { display: none; }
.fguide > summary .chev { transition: transform var(--dur-enter) var(--ease-out); }
.fguide[open] > summary .chev { transform: rotate(90deg); }
.fg-t { flex: 1 1 0; min-width: 0; font-weight: 700; }
.fguide > summary { cursor: pointer; }
@media (max-width: 767px) {
  .fguide > summary { flex-wrap: nowrap; min-height: 48px; gap: var(--space-2); }
  .fg-t { flex: 1 1 auto; }
  .fg-s { display: none; }
}
.fg-st { font-weight: 600; }
.fguide-b { display: grid; gap: var(--space-4); padding: 0 var(--space-4) var(--space-4); }
.fguide-steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-4); margin: 0; padding: 0; list-style: none; }
.fguide-steps > li { display: flex; gap: var(--space-3); align-items: flex-start; min-width: 0; padding: var(--space-4); border-radius: var(--radius-md); background: var(--color-muted); }
.fguide-steps > li > div { min-width: 0; display: grid; gap: var(--space-1); }
.step-n { flex: none; display: inline-grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; background: var(--color-primary); color: var(--color-on-primary); font-weight: 700; font-size: var(--text-sm); }
@media (max-width: 899px) { .fguide-steps { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 767px) { .fg-s { display: none; } }
.linkish.inline { min-height: 0; display: inline; }
/* 絞り込み: 検索・並べ替え・表示件数を 1 行、種類と在庫の札をその下 */
.fl-tools > .field:not(.q) { flex: 0 1 180px; }
/* 狭い画面: 検索だけ常に出し、並べ替え・表示件数・札は畳む（一覧の先頭が 1 画面目に入るように） */
.fl-more-btn { display: none; }
.fl-more-btn .chev { transform: rotate(90deg); }
.fl-more-btn[aria-expanded="true"] .chev { transform: rotate(-90deg); }
@media (max-width: 767px) {
  .fl-more-btn { display: inline-flex; }
}
.chiprow { display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-6); flex: 1 1 100%; min-width: 0; }
.fchip .num { margin-left: 2px; }
/* ファイルのカード: 2 列、768px から 3 列、1024px から 4 列。「編集」を開いたカードは 1 行を全部使う */
.files { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-4); }
@media (min-width: 768px) { .files { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (min-width: 1024px) { .files { grid-template-columns: repeat(4, minmax(0, 1fr)); } }
.ftile { display: grid; gap: var(--space-2); align-content: start; padding: var(--space-3); }
.ftile.open { grid-column: 1 / -1; grid-template-columns: minmax(0, 1fr); }
.fthumb { display: grid; place-items: center; aspect-ratio: 4 / 3; border-radius: var(--radius-md); background: var(--color-muted); color: var(--color-muted-foreground); }
.fthumb .i { width: 32px; height: 32px; }
.ftile.open .fthumb { display: none; }
.ft-main { display: grid; gap: 2px; min-width: 0; }
.ft-name { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ft-sub { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ft-sub a { display: inline-flex; align-items: center; gap: 2px; }
.ft-acts { display: flex; flex-wrap: wrap; gap: var(--space-1); margin-left: calc(-1 * var(--space-3)); }
.ops { display: grid; gap: var(--space-3); padding-top: var(--space-3); border-top: 1px solid var(--color-border); }
@media (min-width: 768px) { .ops { grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: end; } .ops-wide { grid-column: 1 / -1; } }
.ops-wide textarea { width: 100%; resize: vertical; }
.caption-box { display: grid; gap: var(--space-2); padding-top: var(--space-2); border-top: 1px dashed var(--color-border); }
.end { align-items: flex-end; }
.sk { display: block; }
.ftile .l1 { height: 14px; width: 70%; }
.empty.card { padding: var(--space-8) var(--space-4); }
</style>
