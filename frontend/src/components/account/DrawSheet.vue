<script setup lang="ts">
// 履歴から直す（A-1）: 1 回の引きのシート。個数はその場で打ち直す、替える・移すは畳んだ欄、
// 取り消しは確認なしでトーストの「戻す」、Discord への送り直しだけ確認を挟む（外に出て戻せない）
import { computed, ref } from 'vue'
import Icon from '../Icon.vue'
import Rarity from '../Rarity.vue'
import { api, type DrawDetail, type Target } from '../../api/index.ts'
import { drawLogText, maxOf } from '../../domain/drawLog.ts'
import { toast } from '../../toast.ts'
import { errText, num, timeText } from './util.ts'
import { useSheet } from '../../composables/sheet.ts'
import { useConfirm } from '../../composables/confirm.ts'

const { confirm } = useConfirm()

const props = defineProps<{ pid: number }>()
const emit = defineEmits<{ changed: [] }>()
const dlg = ref<HTMLDialogElement>()
const sh = useSheet(dlg)
const d = ref<DrawDetail | null>(null)
const ref_ = ref('')
const busy = ref(false)
const err = ref('')
const targets = ref<Target[] | null>(null)
// 替える
const cFrom = ref<number | null>(null)
const cTo = ref<number | null>(null)
const cN = ref(1)
// 移す
const tTo = ref<number | null>(null)
const tPrize = ref<number | ''>('') // '' は引きごと
const tN = ref(1)

const prizeName = (id: number) => d.value?.prizes.find((p) => p.id === id)?.name ?? d.value?.items.find((i) => i.prize_id === id)?.prize_name ?? '景品'
const memberName = (id: number) => (id === d.value?.target_id ? d.value?.target_name : targets.value?.find((t) => t.id === id)?.name) ?? 'メンバー'
const others = computed(() => (targets.value ?? []).filter((t) => !t.is_archived && t.id !== d.value?.target_id))

async function open(ref: string) {
  ref_.value = ref; d.value = null; err.value = ''; sh.open()
  try { set(await api.getDraw(props.pid, ref)) } catch (e) { err.value = errText(e, '読めませんでした') }
}
defineExpose({ open })
function set(x: DrawDetail) {
  d.value = x; ref_.value = x.ref
  cFrom.value = x.items.find((i) => !i.is_lose)?.prize_id ?? x.items[0]?.prize_id ?? null
  cTo.value = x.prizes.find((p) => p.id !== cFrom.value)?.id ?? null
  cN.value = 1; tPrize.value = ''; tN.value = 1
}
async function loadTargets() { if (targets.value == null) { try { targets.value = await api.listTargets(props.pid) } catch { targets.value = [] } } }

// at: 直す回。取り消しの後の「戻す」は、押した時に開いている回ではなく取り消した回を戻す（#497）
async function run(action: 'void' | 'restore' | 'adjust' | 'transfer' | 'convert', body?: Record<string, unknown>, done?: string, at: string = ref_.value) {
  err.value = ''; busy.value = true
  try {
    const x = await api.editDraw(props.pid, at, action, body)
    if (ref_.value === at || ref_.value === x.ref) set(x)
    emit('changed')
    if (done) toast(done, action === 'void' ? { label: '戻す', run: () => void run('restore', undefined, '戻しました', at) } : undefined)
  } catch (e) { err.value = errText(e, '直せませんでした') } finally { busy.value = false }
}
function setCount(prizeId: number, v: string, was: number) {
  const n = Math.max(0, Math.floor(Number(v)))
  if (!Number.isFinite(n) || n === was) return
  void run('adjust', { prize_id: prizeId, count: n }, `${prizeName(prizeId)}を ${n} 個にしました`)
}
const convert = () => run('convert', { from_prize_id: cFrom.value, to_prize_id: cTo.value, count: cN.value }, '替えました')
const move = () => run('transfer', tPrize.value === '' ? { target_id: tTo.value } : { target_id: tTo.value, prize_id: tPrize.value, count: tN.value }, `${memberName(tTo.value ?? 0)}へ移しました`)
async function resend() {
  if (!await confirm({
    title: `${d.value?.target_name ?? ''}さんの Discord へもう一度送りますか？`,
    message: 'この回の結果が Discord チャンネルに再送信されます。',
    confirmLabel: 'もう一度送る',
    tone: 'primary',
  })) return
  busy.value = true; err.value = ''
  try { await api.resendDraw(props.pid, ref_.value); set(await api.getDraw(props.pid, ref_.value)); toast('送りました') } catch (e) { err.value = errText(e, '送れませんでした') } finally { busy.value = false }
}
</script>

<template>
  <dialog ref="dlg" class="sheet dsheet" aria-labelledby="ds-h" @cancel="sh.onCancel">
    <div class="sheet-grab" v-on="sh.grab"><span class="sheet-grip" aria-hidden="true" /><div class="sheet-head"><h2 id="ds-h">この回</h2><button class="btn icon quiet" type="button" aria-label="閉じる" @click="sh.close()"><Icon name="x" /></button></div></div>
    <p v-if="!d && !err" class="small muted" aria-live="polite">読み込み中…</p>
    <template v-if="d">
      <p class="meta small"><span class="title">{{ d.target_name }}</span> · {{ d.gacha_set_name }} · <time v-if="d.at" :datetime="d.at" class="num">{{ timeText(d.at) }}</time> · <span class="num">{{ num(d.rolls) }} 連<template v-if="d.pt_spent"> · {{ num(d.pt_spent) }} pt</template></span></p>
      <p v-if="d.voided" class="voided"><span class="badge">取り消し</span><button class="btn" type="button" :disabled="busy" @click="run('restore', undefined, '戻しました')">戻す</button></p>
      <ul class="list" :aria-busy="busy">
        <li v-for="it in d.items" :key="it.prize_id" class="item">
          <span class="rar"><Rarity :name="it.tag?.name" :color="it.tag?.color" /></span>
          <span class="grow title" :class="{ muted: it.is_lose }">{{ it.prize_name }}<span v-if="it.pity_count" class="badge pity">天井</span></span>
          <label class="cnt"><span class="sr-only">{{ it.prize_name }}の個数</span>
            <input class="num" type="number" min="0" inputmode="numeric" :value="it.count" :disabled="busy || d.voided" @change="setCount(it.prize_id, ($event.target as HTMLInputElement).value, it.count)" />
          </label>
        </li>
        <li v-if="!d.items.length" class="item muted small">中身がありません</li>
      </ul>
      <details v-if="!d.voided && d.items.length" class="fold" @toggle="loadTargets">
        <summary>替える・移す</summary>
        <form class="stack" novalidate @submit.prevent="convert">
          <div class="row wrap">
            <label class="field">替える景品<select v-model="cFrom"><option v-for="it in d.items" :key="it.prize_id" :value="it.prize_id">{{ it.prize_name }}</option></select></label>
            <label class="field">替えた後<select v-model="cTo"><option v-for="p in d.prizes" :key="p.id" :value="p.id" :disabled="p.id === cFrom">{{ p.name }}</option></select></label>
            <label class="field n">個数<input v-model.number="cN" class="num" type="number" min="1" :max="maxOf(d.items, cFrom)" inputmode="numeric" /></label>
          </div>
          <button class="btn" type="submit" :disabled="busy || !cFrom || !cTo || cFrom === cTo">替える</button>
        </form>
        <form class="stack" novalidate @submit.prevent="move">
          <div class="row wrap">
            <label class="field">移す先<select v-model="tTo"><option :value="null" disabled>選ぶ</option><option v-for="t in others" :key="t.id" :value="t.id">{{ t.name }}</option></select></label>
            <label class="field">移す物<select v-model="tPrize"><option value="">この回の全部</option><option v-for="it in d.items" :key="it.prize_id" :value="it.prize_id">{{ it.prize_name }}</option></select></label>
            <label v-if="tPrize !== ''" class="field n">個数<input v-model.number="tN" class="num" type="number" min="1" :max="maxOf(d.items, Number(tPrize))" inputmode="numeric" /></label>
          </div>
          <button class="btn" type="submit" :disabled="busy || !tTo">移す</button>
        </form>
      </details>
      <div v-if="!d.voided" class="row acts">
        <button class="btn danger quiet" type="button" :disabled="busy" @click="run('void', undefined, '取り消しました')"><Icon name="trash" size="sm" />取り消す</button>
        <button v-if="d.can_resend" class="btn quiet" type="button" :disabled="busy" @click="resend"><Icon name="refresh" size="sm" />Discord に送り直す</button>
      </div>
      <p class="err" role="alert"><template v-if="err"><Icon name="alert" size="sm" />{{ err }}</template></p>
      <details v-if="d.logs.length" class="fold">
        <summary>直した記録 <span class="num">{{ d.logs.length }}</span></summary>
        <ul class="list logs">
          <li v-for="(g, i) in d.logs" :key="i" class="item small"><span class="grow">{{ drawLogText(g, prizeName, memberName) }}</span><span class="muted num"><template v-if="g.at">{{ timeText(g.at) }}</template> {{ g.by }}</span></li>
        </ul>
      </details>
    </template>
    <p v-else-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
  </dialog>
</template>

<style scoped>
.dsheet { width: min(100vw, 520px); }
.meta { margin: 0; overflow-wrap: anywhere; }
.meta .title { font-weight: 600; }
.voided { display: flex; gap: var(--space-2); align-items: center; margin: 0; }
.rar { width: 56px; flex: none; }
.pity { margin-left: var(--space-1); }
.cnt input { width: 5.5em; text-align: right; }
.row.wrap { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.row.wrap .field { flex: 1 1 140px; min-width: 0; }
.row.wrap .field.n { flex: 0 1 96px; }
.acts { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.logs .item { min-height: 36px; }
</style>
