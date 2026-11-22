<script setup lang="ts">
// プロジェクトの景品ファイルから 1 つ選ぶ（その場で上げる・テキストを作るもここ）。景品の添付と、リスナーへの個別の景品で使う。
import { computed, onMounted, ref } from 'vue'
import Icon from '../Icon.vue'
import { allFiles } from '../../domain/files.ts'
import { toggle } from '../../domain/pickMany.ts'
import { api, type FileItem } from '../../api/index.ts'
import { errText, fileIcon, fmtBytes } from './util.ts'

// multiple: チェックで複数選んでまとめて渡す（リスナーの個別の景品）
const props = defineProps<{ pid: number; label: string; exclude?: number[]; multiple?: boolean }>()
const emit = defineEmits<{ pick: [f: FileItem]; pickMany: [fs: FileItem[]] }>()
const sel = ref<number[]>([])
function addSelected() { const fs = (files.value ?? []).filter((f) => sel.value.includes(f.id)); sel.value = []; if (fs.length) emit('pickMany', fs) }

const files = ref<FileItem[] | null>(null)
const q = ref('')
const busy = ref(false)
const error = ref('')
const textOpen = ref(false)
const tLabel = ref('')
const tContent = ref('')
const uid = Math.random().toString(36).slice(2, 8)

onMounted(async () => {
  try { files.value = await allFiles((q) => api.listFiles(props.pid, q)) } catch (e) { error.value = errText(e, 'ファイルを読めませんでした'); files.value = [] }
})
const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return (files.value ?? []).filter((f) => !props.exclude?.includes(f.id) && (!s || f.original_name.toLowerCase().includes(s))).slice(0, 30)
})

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
  <div class="picker" role="group" :aria-label="label" :aria-busy="busy || files == null">
    <label v-if="(files?.length ?? 0) > 8" class="field">探す
      <input v-model="q" type="search" autocomplete="off" />
    </label>
    <ul v-if="files == null" class="list" aria-hidden="true"><li v-for="i in 3" :key="i" class="item"><span class="sk line" /></li></ul>
    <ul v-else-if="shown.length" class="list">
      <li v-for="f in shown" :key="f.id">
        <label v-if="multiple" class="item pick check">
          <input type="checkbox" :checked="sel.includes(f.id)" @change="sel = toggle(sel, f.id)" />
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
    <p v-else class="small muted">ファイルがありません</p>
    <button v-if="multiple && shown.length" class="btn primary" type="button" :disabled="!sel.length" @click="addSelected">{{ sel.length ? `選んだ ${sel.length} 件を追加` : '選んで追加' }}</button>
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
.pick { width: 100%; border: 0; background: transparent; color: inherit; font: inherit; text-align: left; min-height: 52px; }
@media (hover: hover) and (pointer: fine) { .pick:hover { background: var(--color-muted); } }
.line { display: block; height: 16px; width: 60%; }
.wrap { flex-wrap: wrap; }
.file:focus-within { outline: 3px solid var(--color-ring); outline-offset: 2px; }
.tx { gap: var(--space-2); }
</style>
