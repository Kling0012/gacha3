<script setup lang="ts">
// メンバーごとの pt の記録（2026-11-22 利用者「日付 時間 PT 数 メモ」）。既定は畳む。
// 追加と消費（A-3）: pt は正の数で打ち、消費はマイナスで入る。残高より多い消費は 0 にする所まで記録し、足りない分を 1 行で出す
import { ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import { api, type PtEntry } from '../../api/index.ts'
import { errText, num, timeText } from '../../components/account/util.ts'
import { fromLocalInput, localInput, ptInput, shortText } from '../../domain/ptEntries.ts'
import { toast } from '../../toast.ts'

const props = defineProps<{ lid: number; disabled?: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const items = ref<PtEntry[]>([])
const editing = ref<number | null>(null)
const at = ref('')
const pt = ref('')
const memo = ref('')
const error = ref('')
const note = ref('')
const busy = ref(false)
// 編集中の行の向き（消費の行は正の数で見せてマイナスで保存）
const editUse = ref(false)

async function load() { items.value = await api.listPtEntries(props.lid) }
function reset() { editing.value = null; editUse.value = false; at.value = localInput(); pt.value = ''; memo.value = ''; error.value = '' }
watch(() => props.lid, () => { reset(); void load().catch(() => undefined) }, { immediate: true })

function edit(e: PtEntry) { editing.value = e.id; editUse.value = e.pt < 0; at.value = localInput(e.occurred_at); pt.value = String(Math.abs(e.pt)); memo.value = e.memo ?? ''; error.value = ''; note.value = '' }
async function save(use: boolean) {
  const n = ptInput(pt.value)
  const when = fromLocalInput(at.value)
  error.value = n == null ? '1 以上の整数の pt を入力してください' : when == null ? '日時を入力してください' : ''
  note.value = ''
  if (n == null || when == null) return
  busy.value = true
  try {
    const body = { occurred_at: when, pt: use ? -n : n, memo: memo.value.trim() || null }
    const r = editing.value != null ? await api.editPtEntry(props.lid, editing.value, body) : await api.addPtEntry(props.lid, body)
    if (r.short) note.value = shortText(r.short)
    if (r.id != null) toast(editing.value != null ? '保存しました' : use ? `${num(-r.pt)}pt を消費しました` : `${num(n)}pt を追加しました`)
    reset(); await load(); emit('changed')
  } catch (e) { error.value = errText(e, '登録できませんでした') } finally { busy.value = false }
}
async function remove(e: PtEntry) {
  if (!confirm(`${timeText(e.occurred_at)} の ${num(e.pt)}pt を削除します`)) return
  try { await api.removePtEntry(props.lid, e.id); if (editing.value === e.id) reset(); await load(); emit('changed'); toast('削除しました') } catch (err) { toast(errText(err, '削除できませんでした')) }
}
</script>

<template>
  <details class="fold">
    <summary>pt の記録<span class="val num">{{ items.length ? `${num(items.length)} 件` : '' }}</span></summary>
    <div class="body">
      <ul v-if="items.length" class="list">
        <li v-for="e in items" :key="e.id" class="item">
          <span class="grow" :class="{ void: e.voided }"><span class="title num">{{ e.pt > 0 ? '+' : '' }}{{ num(e.pt) }}pt</span><span class="sub"><span class="num">{{ timeText(e.occurred_at) }}</span><template v-if="e.memo"> · {{ e.memo }}</template></span></span>
          <span v-if="e.voided" class="badge">取り消し</span>
          <button class="btn quiet" type="button" :aria-label="`${timeText(e.occurred_at)} の記録を編集`" :disabled="disabled" @click="edit(e)">編集</button>
          <button class="btn quiet danger" type="button" :aria-label="`${timeText(e.occurred_at)} の記録を削除`" :disabled="disabled" @click="remove(e)">削除</button>
        </li>
      </ul>
      <form class="row end" novalidate @submit.prevent="save(editing != null ? editUse : false)">
        <label class="field at">日時<input v-model="at" type="datetime-local" required :disabled="disabled" /></label>
        <label class="field pt">{{ editing != null && editUse ? '消費 pt' : 'pt' }}<input v-model="pt" autocomplete="off" required :disabled="disabled" :aria-invalid="!!error" aria-describedby="pt-err" /></label>
        <label class="field memo">メモ<input v-model="memo" maxlength="200" autocomplete="off" :disabled="disabled" /></label>
        <template v-if="editing != null">
          <button class="btn" type="submit" :disabled="disabled || busy || !pt.trim()">保存</button>
          <button class="btn quiet" type="button" @click="reset">やめる</button>
        </template>
        <template v-else>
          <button class="btn" type="submit" :disabled="disabled || busy || !pt.trim()">追加</button>
          <button class="btn" type="button" :disabled="disabled || busy || !pt.trim()" @click="save(true)">消費</button>
        </template>
      </form>
      <p id="pt-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
      <p class="small muted num" role="status">{{ note }}</p>
    </div>
  </details>
</template>

<style scoped>
.at { flex: none; }
.pt { width: 8em; }
.memo { flex: 1 1 10em; }
.void .title { color: var(--color-muted-foreground); text-decoration: line-through; }
</style>
