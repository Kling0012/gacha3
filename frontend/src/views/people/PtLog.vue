<script setup lang="ts">
// メンバーごとの pt の記録（2026-11-22 利用者「日付 時間 PT 数 メモ」）。既定は畳む。引いた分とは別に持つ。
import { ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import { api, type PtEntry } from '../../api/index.ts'
import { errText, num, timeText } from '../../components/account/util.ts'
import { fromLocalInput, localInput, ptInput } from '../../domain/ptEntries.ts'
import { toast } from '../../toast.ts'

const props = defineProps<{ lid: number; disabled?: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const items = ref<PtEntry[]>([])
const editing = ref<number | null>(null)
const at = ref('')
const pt = ref('')
const memo = ref('')
const error = ref('')
const busy = ref(false)

async function load() { items.value = await api.listPtEntries(props.lid) }
function reset() { editing.value = null; at.value = localInput(); pt.value = ''; memo.value = ''; error.value = '' }
watch(() => props.lid, () => { reset(); void load().catch(() => undefined) }, { immediate: true })

function edit(e: PtEntry) { editing.value = e.id; at.value = localInput(e.occurred_at); pt.value = String(e.pt); memo.value = e.memo ?? ''; error.value = '' }
async function save() {
  const n = ptInput(pt.value)
  const when = fromLocalInput(at.value)
  error.value = n == null ? '0 以外の整数の pt を入力してください' : when == null ? '日時を入力してください' : ''
  if (n == null || when == null) return
  busy.value = true
  try {
    const body = { occurred_at: when, pt: n, memo: memo.value.trim() || null }
    if (editing.value != null) await api.editPtEntry(props.lid, editing.value, body)
    else await api.addPtEntry(props.lid, body)
    toast(editing.value != null ? '保存しました' : `${num(n)}pt を登録しました`)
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
          <span class="grow"><span class="title num">{{ e.pt > 0 ? '+' : '' }}{{ num(e.pt) }}pt</span><span class="sub"><span class="num">{{ timeText(e.occurred_at) }}</span><template v-if="e.memo"> · {{ e.memo }}</template></span></span>
          <button class="btn quiet" type="button" :aria-label="`${timeText(e.occurred_at)} の記録を編集`" :disabled="disabled" @click="edit(e)">編集</button>
          <button class="btn quiet danger" type="button" :aria-label="`${timeText(e.occurred_at)} の記録を削除`" :disabled="disabled" @click="remove(e)">削除</button>
        </li>
      </ul>
      <form class="row end" novalidate @submit.prevent="save">
        <label class="field at">日時<input v-model="at" type="datetime-local" required :disabled="disabled" /></label>
        <label class="field pt">pt<input v-model="pt" autocomplete="off" required :disabled="disabled" :aria-invalid="!!error" aria-describedby="pt-err" /></label>
        <label class="field memo">メモ<input v-model="memo" maxlength="200" autocomplete="off" :disabled="disabled" /></label>
        <button class="btn" type="submit" :disabled="disabled || busy || !pt.trim()">{{ editing != null ? '保存' : '登録' }}</button>
        <button v-if="editing != null" class="btn quiet" type="button" @click="reset">やめる</button>
      </form>
      <p id="pt-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
    </div>
  </details>
</template>

<style scoped>
.at { flex: none; }
.pt { width: 8em; }
.memo { flex: 1 1 10em; }
</style>
