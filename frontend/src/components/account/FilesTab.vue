<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Icon from '../Icon.vue'
import { api, type FileItem, type FileListSummary } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText, fileIcon, fmtBytes, isUrl, num, optInt } from './util.ts'

const props = defineProps<{ pid: number }>()
const files = ref<FileItem[] | null>(null)
const summary = ref<FileListSummary | null>(null)
const q = ref('')
const open = ref<number | null>(null)
const editName = ref('')
const editStock = ref('')
const rowErr = ref('')
const uploading = ref<{ done: number; total: number } | null>(null)
const textOpen = ref(false)
const tLabel = ref('')
const tContent = ref('')
const addErr = ref('')

async function load() {
  try { const r = await api.listFiles(props.pid, { page_size: 200 }); files.value = r.items; summary.value = r.summary } catch (e) { files.value = []; toast(errText(e, '景品を読めませんでした')) }
}
onMounted(load)
const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return (files.value ?? []).filter((f) => !s || f.original_name.toLowerCase().includes(s))
})

function toggle(f: FileItem) {
  rowErr.value = ''
  if (open.value === f.id) { open.value = null; return }
  open.value = f.id; editName.value = f.original_name; editStock.value = f.stock_quantity == null ? '' : String(f.stock_quantity)
}
function replace(f: FileItem) { files.value = (files.value ?? []).map((x) => (x.id === f.id ? f : x)) }
async function rename(f: FileItem) {
  rowErr.value = ''
  try { replace(await api.renameFile(props.pid, f.id, editName.value)); toast('名前を変えました') } catch (e) { rowErr.value = errText(e, '変えられませんでした') }
}
async function stock(f: FileItem) {
  rowErr.value = ''
  const v = editStock.value.trim() === '0' ? 0 : optInt(editStock.value)
  try { replace(await api.updateFileStock(props.pid, f.id, v)); toast(v == null ? '在庫を無制限にしました' : `在庫を ${v} 個にしました`) } catch (e) { rowErr.value = errText(e, '変えられませんでした') }
}
async function del(f: FileItem) {
  if (!confirm(`「${f.original_name}」を消します`)) return
  rowErr.value = ''
  try { await api.deleteFile(props.pid, f.id); open.value = null; toast('消しました'); await load() } catch (e) { rowErr.value = errText(e, '消せませんでした') }
}

async function upload(e: Event) {
  const input = e.target as HTMLInputElement
  const list = [...(input.files ?? [])]
  if (!list.length) return
  addErr.value = ''
  uploading.value = { done: 0, total: list.length }
  const failed: string[] = []
  for (const f of list) {
    try { await api.uploadFile(props.pid, f) } catch (err) { failed.push(`${f.name}: ${errText(err, '上げられませんでした')}`) }
    uploading.value.done++
  }
  uploading.value = null
  input.value = ''
  if (failed.length) addErr.value = failed.join(' / ')
  if (list.length > failed.length) toast(`${list.length - failed.length} 件を足しました`)
  await load()
}
async function createText() {
  addErr.value = ''
  if (!tLabel.value.trim() || !tContent.value.trim()) { addErr.value = '名前と中身を入れてください'; return }
  try { await api.createTextFile(props.pid, { label: tLabel.value, content: tContent.value }); tLabel.value = ''; tContent.value = ''; textOpen.value = false; toast('足しました'); await load() } catch (e) { addErr.value = errText(e, '足せませんでした') }
}
</script>

<template>
  <section class="section" aria-labelledby="fl-h">
    <h2 id="fl-h"><span v-if="summary" class="num">{{ num(summary.total_files) }} 件 · {{ fmtBytes(summary.total_bytes) }}<template v-if="summary.out_of_stock_count"> · 在庫切れ {{ summary.out_of_stock_count }}</template></span><span v-else>景品</span></h2>
    <label v-if="(files?.length ?? 0) > 8" class="field">探す<input v-model="q" type="search" autocomplete="off" /></label>
    <ul v-if="files == null" class="list" aria-busy="true" aria-label="読み込み中"><li v-for="i in 3" :key="i" class="item"><span class="sk" /></li></ul>
    <ul v-else-if="shown.length" class="list">
      <li v-for="f in shown" :key="f.id">
        <div class="item">
          <Icon :name="fileIcon(f)" class="muted" />
          <span class="grow"><span class="title">{{ f.original_name }}</span>
            <span class="sub num">
              <template v-if="f.file_type === 'text'"><a v-if="isUrl(f.text_content)" class="btn quiet" :href="f.text_content!" target="_blank" rel="noopener">リンク<Icon name="external" size="sm" /></a><template v-else>テキスト</template></template>
              <template v-else>{{ fmtBytes(f.file_size) }}</template>
              · {{ f.stock_quantity == null ? '無制限' : f.stock_quantity === 0 ? '在庫切れ' : `残り ${num(f.stock_quantity)}` }}</span></span>
          <button class="btn icon quiet" type="button" :aria-label="`${f.original_name} の操作`" :aria-expanded="open === f.id" :aria-controls="`fl-${f.id}`" @click="toggle(f)"><Icon name="more" /></button>
        </div>
        <div v-if="open === f.id" :id="`fl-${f.id}`" class="ops stack">
          <form class="row end" novalidate @submit.prevent="rename(f)">
            <label class="field grow">名前<input v-model="editName" maxlength="120" autocomplete="off" /></label>
            <button class="btn" type="submit" :disabled="!editName.trim() || editName.trim() === f.original_name">変える</button>
          </form>
          <form class="row end" novalidate @submit.prevent="stock(f)">
            <label class="field grow">在庫<span class="unit"><input v-model="editStock" class="pt" inputmode="numeric" placeholder="無制限" /><span>個</span></span></label>
            <button class="btn" type="submit">決める</button>
          </form>
          <p class="err" role="alert"><template v-if="rowErr"><Icon name="alert" size="sm" />{{ rowErr }}</template></p>
          <button class="btn quiet danger del" type="button" @click="del(f)"><Icon name="trash" size="sm" />消す</button>
        </div>
      </li>
    </ul>
    <div v-else-if="!q" class="empty"><Icon name="gift" /><p>景品のファイルがありません</p></div>
    <p v-else class="small muted">見つかりません</p>

    <div class="grid2 add">
      <label class="btn file" :class="{ primary: files != null && !files.length }" :aria-disabled="!!uploading">
        <Icon name="upload" size="sm" /><span aria-live="polite">{{ uploading ? `上げています ${uploading.done}/${uploading.total}` : 'ファイルを足す' }}</span>
        <input class="sr-only" type="file" multiple :disabled="!!uploading" @change="upload" />
      </label>
      <button class="btn" type="button" :aria-expanded="textOpen" aria-controls="fl-text" @click="textOpen = !textOpen"><Icon name="text" size="sm" />テキスト・リンクを足す</button>
    </div>
    <form v-if="textOpen" id="fl-text" class="stack" novalidate @submit.prevent="createText">
      <label class="field">名前<input v-model="tLabel" maxlength="80" autocomplete="off" /></label>
      <label class="field">中身（URL ならリンク）<input v-model="tContent" maxlength="2000" autocomplete="off" /></label>
      <button class="btn primary" type="submit">足す</button>
    </form>
    <p class="err" role="alert"><template v-if="addErr"><Icon name="alert" size="sm" />{{ addErr }}</template></p>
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
</style>
