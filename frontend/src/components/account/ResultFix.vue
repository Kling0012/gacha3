<script setup lang="ts">
// 回した直後の結果から直す（#273）: おまけ・変換・取り消し。中身は履歴の直し（A-1、/draws/{ref}/…）と同じ API。
// 戻しにくい取り消しだけ確認を出す。取り消した後はトーストと結果の「戻す」で戻せる
import { computed, ref } from 'vue'
import Icon from '../Icon.vue'
import { api, type DrawDetail, type GachaPrize, type RollItem } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { useConfirm } from '../../composables/confirm.ts'
import { errText } from './util.ts'

const { confirm } = useConfirm()

const props = defineProps<{ pid: number; drawRef: string; prizes: GachaPrize[]; items: RollItem[]; voided: boolean; name: string }>()
const emit = defineEmits<{ changed: [d: DrawDetail] }>()
const open = ref<'' | 'add' | 'conv'>('')
const busy = ref(false)
const err = ref('')

const wins = computed(() => props.prizes.filter((p) => !p.is_lose))
const have = computed(() => props.items.filter((x) => x.prize_id != null && x.count > 0))
const addId = ref<number | null>(null)
const addN = ref(1)
const fromId = ref<number | null>(null)
const toId = ref<number | null>(null)
const convN = ref(1)
const maxFrom = computed(() => have.value.find((x) => x.prize_id === fromId.value)?.count ?? 1)

function toggle(k: 'add' | 'conv') {
  err.value = ''
  open.value = open.value === k ? '' : k
  if (k === 'add' && addId.value == null) addId.value = wins.value[0]?.id ?? null
  if (k === 'conv') {
    if (!have.value.some((x) => x.prize_id === fromId.value)) fromId.value = have.value[0]?.prize_id ?? null
    if (toId.value == null || toId.value === fromId.value) toId.value = props.prizes.find((p) => p.id !== fromId.value)?.id ?? null
    convN.value = 1
  }
}

async function run(send: () => Promise<DrawDetail>, done: string, undo?: () => void) {
  err.value = ''; busy.value = true
  try {
    emit('changed', await send())
    open.value = ''
    toast(done, undo ? { label: '戻す', run: undo } : undefined)
  } catch (e) { err.value = errText(e, '直せませんでした') } finally { busy.value = false }
}
const nameOf = (id: number | null) => props.prizes.find((p) => p.id === id)?.name ?? '景品'

async function add() {
  const id = addId.value
  const n = Math.floor(Number(addN.value))
  if (id == null || !(n >= 1)) { err.value = '景品と 1 以上の個数を選んでください'; return }
  // 個数は「今の個数＋おまけ」に設定する（履歴の個数の修正と同じ操作）
  await run(async () => {
    const d = await api.getDraw(props.pid, props.drawRef)
    const now = d.items.find((x) => x.prize_id === id)?.count ?? 0
    return api.editDraw(props.pid, props.drawRef, 'adjust', { prize_id: id, count: now + n })
  }, `${nameOf(id)}を ${n} 個追加しました`)
}
async function convert() {
  if (fromId.value == null || toId.value == null || fromId.value === toId.value) { err.value = '変換する景品と変換後の景品を選んでください'; return }
  const n = Math.floor(Number(convN.value))
  if (!(n >= 1 && n <= maxFrom.value)) { err.value = `個数は 1〜${maxFrom.value} の間で入力してください`; return }
  await run(() => api.editDraw(props.pid, props.drawRef, 'convert', { from_prize_id: fromId.value, to_prize_id: toId.value, count: n }),
    `${nameOf(fromId.value)}を${nameOf(toId.value)}に変換しました`)
}
const restore = () => run(() => api.editDraw(props.pid, props.drawRef, 'restore'), '取り消しを戻しました')
async function cancelDraw() {
  if (!await confirm({
    title: `${props.name} さんのこの回を取り消しますか？`,
    message: '受け取りページと履歴の集計からも外れます。',
    confirmLabel: '取り消す',
    tone: 'danger',
  })) return
  await run(() => api.editDraw(props.pid, props.drawRef, 'void'), '取り消しました', () => void restore())
}
</script>

<template>
  <div class="rfix">
    <div v-if="voided" class="row rfix-acts">
      <span class="badge">取り消し</span>
      <button class="btn" type="button" :disabled="busy" @click="restore">戻す</button>
    </div>
    <div v-else class="rfix-acts" role="group" aria-label="この回を直す">
      <button class="btn" type="button" :aria-expanded="open === 'add'" aria-controls="rf-add" :disabled="busy || !wins.length" @click="toggle('add')"><Icon name="plus" size="sm" />おまけ</button>
      <button class="btn" type="button" :aria-expanded="open === 'conv'" aria-controls="rf-conv" :disabled="busy || !have.length" @click="toggle('conv')"><Icon name="refresh" size="sm" />変換</button>
      <button class="btn danger quiet" type="button" :disabled="busy" @click="cancelDraw"><Icon name="trash" size="sm" />取り消し</button>
    </div>
    <form v-if="!voided && open === 'add'" id="rf-add" class="rfix-form" novalidate @submit.prevent="add">
      <label class="field grow">景品<select v-model="addId"><option v-for="p in wins" :key="p.id" :value="p.id">{{ p.name }}</option></select></label>
      <label class="field n">個数<input v-model.number="addN" class="num" type="number" min="1" step="1" inputmode="numeric" /></label>
      <button class="btn primary" type="submit" :disabled="busy">追加</button>
    </form>
    <form v-if="!voided && open === 'conv'" id="rf-conv" class="rfix-form" novalidate @submit.prevent="convert">
      <label class="field grow">変換する景品<select v-model="fromId"><option v-for="x in have" :key="x.prize_id!" :value="x.prize_id">{{ x.prize_name }}</option></select></label>
      <label class="field grow">変換後の景品<select v-model="toId"><option v-for="p in prizes" :key="p.id" :value="p.id" :disabled="p.id === fromId">{{ p.name }}</option></select></label>
      <label class="field n">個数<input v-model.number="convN" class="num" type="number" min="1" :max="maxFrom" step="1" inputmode="numeric" /></label>
      <button class="btn primary" type="submit" :disabled="busy">変換</button>
    </form>
    <p class="err" role="alert"><template v-if="err"><Icon name="alert" size="sm" />{{ err }}</template></p>
  </div>
</template>

<style scoped>
.rfix { display: grid; gap: var(--space-2); }
.rfix-acts { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
.rfix-acts .btn { flex: 1 1 0; min-width: 96px; }
.rfix-acts .badge { flex: none; }
.rfix-form { display: flex; flex-wrap: wrap; align-items: flex-end; gap: var(--space-2); padding: var(--space-3); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.rfix-form .field.grow { flex: 1 1 160px; min-width: 0; }
.rfix-form .field.n { flex: 0 1 96px; }
.rfix-form .field.n input { text-align: right; }
.rfix-form > .btn { flex: none; }
</style>
