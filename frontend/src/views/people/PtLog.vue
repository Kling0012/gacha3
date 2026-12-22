<script setup lang="ts">
// 参加者ごとの pt の記録（2026-11-22 利用者「日付 時間 PT 数 メモ」）。新しいデザインのモック（2026-11-28）の「pt の動き」の形:
// 合計の 3 枚・記録する欄・絞り込み（検索・種類）・1 件 1 行。「付与」でなく「記録」と呼ぶ（利用者 2026-11-28）。
// 追加と消費（A-3）: pt は正の数で打ち、消費はマイナスで入る。残高より多い消費は 0 にする所まで記録し、足りない分を 1 行で出す
import { computed, nextTick, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import { api, type PtEntry } from '../../api/index.ts'
import { errText, num, timeText } from '../../components/account/util.ts'
import { fromLocalInput, localInput, ptInput, shortText } from '../../domain/ptEntries.ts'
import { toast } from '../../toast.ts'
import { useConfirm } from '../../composables/confirm.ts'

const { confirm } = useConfirm()

const props = defineProps<{ lid: number; balance: number; disabled?: boolean }>()
const emit = defineEmits<{ changed: []; count: [n: number] }>()
const items = ref<PtEntry[] | null>(null)
const loadErr = ref('')
const editing = ref<number | null>(null)
const at = ref('')
const pt = ref('')
const memo = ref('')
const error = ref('')
const note = ref('')
const busy = ref(false)
// 編集中の行の向き（消費の行は正の数で見せてマイナスで保存）
const editUse = ref(false)
const ptEl = ref<HTMLInputElement>()
// 絞り込み: メモの検索と種類（すべて・追加だけ・消費だけ）
const q = ref('')
const kind = ref<'all' | 'add' | 'use'>('all')

async function load() {
  try { items.value = await api.listPtEntries(props.lid); loadErr.value = ''; emit('count', items.value.length) } catch (e) { items.value ??= []; loadErr.value = errText(e, 'pt の記録を読めませんでした') }
}
function reset() { editing.value = null; editUse.value = false; at.value = localInput(); pt.value = ''; memo.value = ''; error.value = '' }
watch(() => props.lid, () => { reset(); items.value = null; void load() }, { immediate: true })
// 見出しの「pt を記録」から: pt の欄へ
async function focus() { await nextTick(); ptEl.value?.focus() }
defineExpose({ focus })

function edit(e: PtEntry) { editing.value = e.id; editUse.value = e.pt < 0; at.value = localInput(e.occurred_at); pt.value = String(Math.abs(e.pt)); memo.value = e.memo ?? ''; error.value = ''; note.value = ''; void focus() }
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
    if (r.id != null) toast(editing.value != null ? '保存しました' : use ? `${num(-r.pt)}pt の消費を記録しました` : `${num(n)}pt の追加を記録しました`)
    reset(); await load(); emit('changed')
  } catch (e) { error.value = errText(e, '記録できませんでした') } finally { busy.value = false }
}
async function remove(e: PtEntry) {
  if (!await confirm({
    title: `${timeText(e.occurred_at)} の ${num(e.pt)}pt を削除しますか？`,
    message: 'このポイント履歴が削除されます。この操作は取り消せません。',
    confirmLabel: '削除する',
    tone: 'danger',
  })) return
  try { await api.removePtEntry(props.lid, e.id); if (editing.value === e.id) reset(); await load(); emit('changed'); toast('削除しました') } catch (err) { toast(errText(err, '削除できませんでした')) }
}

// 取り消した回の自動の消費は数えない（残高と同じ）
const live = computed(() => (items.value ?? []).filter((e) => !e.voided))
const added = computed(() => live.value.filter((e) => e.pt > 0).reduce((a, e) => a + e.pt, 0))
const used = computed(() => -live.value.filter((e) => e.pt < 0).reduce((a, e) => a + e.pt, 0))
const titleOf = (e: PtEntry) => e.memo || (e.draw_id != null ? 'ガチャの実行' : 'メモなし')
const filtered = computed(() => !!q.value.trim() || kind.value !== 'all')
const shown = computed(() => {
  const w = q.value.trim()
  return (items.value ?? []).filter((e) => (kind.value === 'all' || (kind.value === 'add' ? e.pt > 0 : e.pt < 0)) && (!w || titleOf(e).includes(w)))
})
function clear() { q.value = ''; kind.value = 'all' }
</script>

<template>
  <div class="pe-stack-md">
    <section class="pe-stats three" aria-label="pt の合計">
      <div class="card pe-stat"><span class="pe-stat-l">追加した pt</span><span class="pe-stat-n">{{ num(added) }}<small>pt</small></span></div>
      <div class="card pe-stat"><span class="pe-stat-l">使った pt</span><span class="pe-stat-n">{{ num(used) }}<small>pt</small></span></div>
      <div class="card pe-stat"><span class="pe-stat-l">残り</span><span class="pe-stat-n">{{ num(balance) }}<small>pt</small></span></div>
    </section>

    <section class="card" aria-labelledby="pt-add-h">
      <div class="card-h"><h2 id="pt-add-h">{{ editing != null ? 'pt の記録を編集' : 'pt を記録' }}</h2></div>
      <form class="card-b ptform" novalidate @submit.prevent="save(editing != null ? editUse : false)">
        <label class="field at">日時<input v-model="at" type="datetime-local" required :disabled="disabled" /></label>
        <label class="field pt">{{ editing != null && editUse ? '消費 pt' : 'pt' }}<input ref="ptEl" v-model="pt" inputmode="numeric" autocomplete="off" required :disabled="disabled" :aria-invalid="!!error" aria-describedby="pt-err" /></label>
        <label class="field memo">メモ<input v-model="memo" maxlength="200" autocomplete="off" :disabled="disabled" placeholder="例: スパチャ、メンバーシップ特典" /></label>
        <div class="btns">
          <template v-if="editing != null">
            <button class="btn primary" type="submit" :disabled="disabled || busy || !pt.trim()">保存</button>
            <button class="btn quiet" type="button" @click="reset">キャンセル</button>
          </template>
          <template v-else>
            <button class="btn primary" type="submit" :disabled="disabled || busy || !pt.trim()"><Icon name="plus" size="sm" />追加</button>
            <button class="btn" type="button" :disabled="disabled || busy || !pt.trim()" @click="save(true)">消費</button>
          </template>
        </div>
      </form>
      <p id="pt-err" class="err pad" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
      <p v-if="note" class="small muted num pad" role="status">{{ note }}</p>
    </section>

    <section class="card" aria-label="pt の記録">
      <div class="pe-filter" role="search" aria-label="pt の記録を絞り込む">
        <label class="field pe-q">検索<input v-model="q" type="search" autocomplete="off" placeholder="メモ" /></label>
        <fieldset class="pe-fit"><legend>種類</legend>
          <div class="pe-tabs">
            <button v-for="[v, l] in ([['all', 'すべて'], ['add', '追加だけ'], ['use', '消費だけ']] as const)" :key="v" class="fchip" type="button" :aria-pressed="kind === v" @click="kind = v">{{ l }}</button>
          </div>
        </fieldset>
      </div>
      <div v-if="filtered" class="card-h pe-act"><span class="pe-on grow">絞り込み中 · {{ num(shown.length) }} 件の記録</span><button class="btn quiet" type="button" @click="clear"><Icon name="x" size="sm" />絞り込みを外す</button></div>
      <ul v-if="items == null" class="pe-rows" aria-busy="true" aria-label="読み込み中"><li v-for="i in 3" :key="i"><span class="pe-sk w60" /></li></ul>
      <p v-else-if="loadErr" class="card-b err" role="alert"><Icon name="alert" size="sm" />{{ loadErr }}</p>
      <ul v-else-if="shown.length" class="pe-rows">
        <li v-for="e in shown" :key="e.id" :class="{ 'pe-void': e.voided }">
          <span class="pe-tag" :class="{ ok: e.pt > 0 }">{{ e.pt > 0 ? '追加' : '消費' }}</span>
          <span class="pe-main"><span class="pe-title">{{ titleOf(e) }}</span><span class="pe-sub num">{{ timeText(e.occurred_at) }}</span></span>
          <span v-if="e.voided" class="pe-tag">取り消し</span>
          <span class="pe-amt" :class="{ plus: e.pt > 0 }">{{ e.pt > 0 ? '+' : '−' }}{{ num(Math.abs(e.pt)) }}pt</span>
          <span class="ops">
            <button class="btn icon quiet" type="button" :aria-label="`${timeText(e.occurred_at)} の記録を編集`" :disabled="disabled" @click="edit(e)"><Icon name="edit" size="sm" /></button>
            <button class="btn icon quiet danger" type="button" :aria-label="`${timeText(e.occurred_at)} の記録を削除`" :disabled="disabled" @click="remove(e)"><Icon name="trash" size="sm" /></button>
          </span>
        </li>
      </ul>
      <div v-else class="pe-empty"><Icon name="list" /><p class="small muted">{{ filtered ? 'この絞り込みに当てはまる pt の記録はありません。' : 'まだ pt の記録はありません。上の欄から記録できます。' }}</p>
        <button v-if="filtered" class="btn" type="button" @click="clear">絞り込みを外す</button></div>
    </section>
    <p class="hint">pt は参加者ごとに数えます。すべてのイベントで同じ残りを使います。取り消した抽選の消費は数えません。</p>
  </div>
</template>

<style scoped>
.ptform { display: flex; flex-wrap: wrap; align-items: flex-end; gap: var(--space-3); }
.ptform .at { flex: 0 1 220px; min-width: 0; }
.ptform .pt { flex: 0 1 120px; min-width: 0; }
.ptform .memo { flex: 1 1 200px; min-width: 0; }
.btns { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.pad { padding: 0 var(--space-4) var(--space-3); }
.ops { display: flex; flex: none; }
.w60 { width: 60%; }
.pe-rows > li { flex-wrap: wrap; }
@media (max-width: 479px) { .ops { margin-left: auto; } }
</style>
