<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import BackLink from '../components/BackLink.vue'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import { api, ApiError } from '../api/index.ts'
import { costForRolls } from '../domain/pt.ts'
import ListenerPicker from '../components/ListenerPicker.vue'
import { exhaustibleLeft, listenerState, nextPities, roll, RollError, shareText, shortLine, toDraw, type RollOutcome, type RollRequest } from '../domain/draw.ts'
import { tallyOf } from '../domain/tally.ts'
import { uid } from '../domain/templates.ts'
import { rank } from '../domain/tags.ts'
import { useReveal } from '../composables/reveal.ts'
import { revealTier, revealVars, topSort } from '../domain/reveal.ts'
import type { Draw } from '../domain/types.ts'
import { addDraw, addListener, findGacha, ready, snapshot, ws } from '../store/workspace.ts'
import { registrationOpen, user } from '../store/session.ts'
import { copyText, toast } from '../toast.ts'
import { drawCards, shareCard } from '../domain/card.ts'
import { cardOptions } from '../store/cardPrefs.ts'

const props = defineProps<{ id: string }>()
const g = computed(() => findGacha(props.id))
const tagMap = computed(() => new Map(ws.tags.map((t) => [t.local_id, t])))

// 引き方: 連数を打つ（pt は連数から記録する、2026-11-21）・コンプ
type Mode = 'count' | 'comp'
const name = ref('')
const listenerId = ref<string | null>(null)
const mode = ref<Mode>('count')
const count = ref<number | null>(null)
const haipos = ref(false)
const trial = ref(false)
const error = ref('')
const nameError = ref('')
const resultEl = ref<HTMLElement>()

// 選んだリスナー（名前ではなく ID で持つ）。作るのは「新しく作る」を押したときだけ
const listener = computed(() => ws.listeners.find((l) => l.local_id === listenerId.value))
function createListener(n: string) {
  nameError.value = ''
  const { listener: l, existed } = addListener(n)
  listenerId.value = l.local_id; name.value = l.name
  toast(existed ? `${l.name} さんを選びました` : `${l.name} さんを作りました`)
}
const pickItems = computed(() => [...ws.listeners].reverse().map((l) => ({ id: l.local_id, name: l.name })))
const state = computed(() => (g.value && listener.value ? listenerState(ws, g.value.local_id, listener.value.local_id) : null))
const left = computed(() => {
  if (!g.value) return ''
  const id = listener.value?.local_id ?? null
  const ex = exhaustibleLeft(ws, g.value, id)
  const next = id ? nextPities(ws, g.value, id)[0] : undefined
  return [ex != null ? `残り ${ex.toLocaleString('ja-JP')} 回` : '', next ? `${next.label} まであと ${next.left.toLocaleString('ja-JP')} ${next.unit}` : ''].filter(Boolean).join(' · ')
})
const haiposUsed = computed(() => state.value?.haiposUsed ?? false)
watch(haiposUsed, (u) => { if (u) haipos.value = false })

const quick = computed(() => [...new Set([1, 10, 11, ...(g.value?.pt.bundles ?? []).map((b) => b.rolls)])].sort((a, b) => a - b).slice(0, 6))
const cost = computed(() => (g.value && count.value ? costForRolls(count.value, g.value.pt.pt_per_roll, g.value.pt.bundles) : 0))
const canDraw = computed(() => {
  if (!g.value || !listener.value || !g.value.prizes.length) return false
  if (mode.value === 'comp') return true
  return (count.value ?? 0) >= 1 || haipos.value
})

interface Shown { outcome: RollOutcome; listenerName: string; listenerId: string; trial: boolean; at: string }
const shown = ref<Shown | null>(null)
const link = ref<string | null>(null)

function draw() {
  error.value = ''
  nameError.value = ''
  if (!g.value) return
  const l = listener.value
  if (!l) { nameError.value = name.value.trim() ? 'メンバーを選ぶか、新しく作ってください' : 'メンバーの名前を入れてください'; return }
  if (!canDraw.value) { error.value = '連数を入れてください'; return }
  let req: RollRequest
  if (mode.value === 'comp') req = { mode: 'comp' }
  else req = count.value ? { mode: 'count', count: count.value, haipos: haipos.value } : { mode: 'haipos' }
  try {
    const o = roll(ws, g.value, l.local_id, req)
    const at = new Date().toISOString()
    if (!trial.value) addDraw(toDraw(o, g.value.local_id, l.local_id, uid('d')))
    still.value = viaKey.value
    shown.value = { outcome: o, listenerName: l.name, listenerId: l.local_id, trial: trial.value, at }
    link.value = null
    haipos.value = false
    void nextTick(() => resultEl.value?.focus())
  } catch (e) {
    error.value = e instanceof RollError ? e.message : '引けませんでした'
  }
}

const grouped = computed(() => {
  if (!shown.value || !g.value) return []
  // 記録から消えた古い分も「持っていた」に入れる（#124-4）
  const owned = new Set(Object.keys(tallyOf(ws, g.value.local_id, shown.value.listenerId).prizes))
  for (const d of ws.draws) {
    if (d.gacha_local_id !== g.value.local_id || d.listener_local_id !== shown.value.listenerId) continue
    if (!shown.value.trial && d.at >= shown.value.at) continue
    for (const r of d.results) if (r.prize_local_id) owned.add(r.prize_local_id)
  }
  const m = new Map<string, { key: string; name: string; tag?: { name: string; color: string }; n: number; pity: boolean; isNew: boolean; sort: number; lose: boolean; msg: string | null }>()
  for (const r of shown.value.outcome.results) {
    const p = g.value.prizes.find((x) => x.local_id === r.prize_local_id)
    const key = p ? p.local_id : 'choice'
    const t = p?.tag_local_id ? tagMap.value.get(p.tag_local_id) : undefined
    const cur = m.get(key) ?? { key, name: p ? p.name : '好きな物と交換', tag: t, n: 0, pity: false, isNew: !!p && !p.is_lose && !owned.has(p.local_id), sort: p ? (p.is_lose ? 99 : -rank(t)) : -99, lose: !!p?.is_lose, msg: p?.is_lose ? p.lose_message : null }
    cur.n++
    cur.pity ||= r.is_pity
    m.set(key, cur)
  }
  return [...m.values()].sort((a, b) => a.sort - b.sort)
})

// 引切などで頼んだ分を引けなかったときの 1 行（#124-3）
const shortNote = computed(() => (shown.value ? shortLine(shown.value.outcome) : ''))
const winSorts = computed(() => (g.value ? g.value.prizes.filter((p) => !p.is_lose && p.tag_local_id).map((p) => -rank(tagMap.value.get(p.tag_local_id!))) : []))
const top = computed(() => topSort(winSorts.value))
const viaKey = ref(false)
const still = ref(false)
const reveal = useReveal()
function keyed(e: KeyboardEvent) { if (e.key === 'Enter' || e.key === ' ') viaKey.value = true }
const rollsOf = (o: RollOutcome) => (o.kind === 'comp' ? o.results.length : o.paid_rolls + o.haipos_rolls)
const winNames = computed(() => grouped.value.filter((x) => !x.lose).flatMap((x) => Array(x.n).fill(x.name) as string[]))

const carding = ref(false)
async function saveCard() {
  const s = shown.value
  if (!s || !g.value || carding.value) return
  carding.value = true
  try {
    const blob = await drawCards({ gacha: g.value.name, listener: s.listenerName, rolls: rollsOf(s.outcome), pt: s.outcome.pt_spent, at: s.at,
      rows: grouped.value.map((x) => ({ name: x.name, tag: x.tag?.name, color: x.tag?.color, n: x.n, pity: x.pity, lose: x.lose })) }, await cardOptions())
    const r = await shareCard(blob, `${s.listenerName}-${g.value.name}.png`)
    if (r === 'saved') toast('画像を保存しました')
  } catch { toast('画像を作れませんでした') } finally { carding.value = false }
}
async function copyShare() {
  if (!shown.value || !g.value) return
  const t = shareText(shown.value.listenerName, g.value.name, rollsOf(shown.value.outcome), winNames.value, link.value)
  toast((await copyText(t)) ? '結果をコピーしました' : 'コピーできませんでした')
}
async function copyLink() {
  if (!shown.value || !g.value) return
  try {
    if (!link.value) { const r = await api.publishDraw(snapshot(), g.value.local_id, shown.value.listenerId); link.value = r.share_url || r.dl_url }
    toast((await copyText(link.value!)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : 'リンクを作れませんでした')
  }
}

const history = computed(() => (g.value ? ws.draws.filter((d) => d.gacha_local_id === g.value!.local_id).slice(0, 8) : []))
const listenerName = (id: string) => ws.listeners.find((l) => l.local_id === id)?.name ?? ''
// 端末のガチャには受け取りリンクが無いので「未開封」は出さない（アカウントの画面で出す）
const unopened = (_d: Draw) => false
const time = (iso: string) => new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })
</script>

<template>
  <main id="main" class="page run has-action" tabindex="-1">
    <header class="bar">
      <BackLink :to="`/local/g/${id}`" label="ガチャの中身へ" />
      <h1>{{ g?.name ?? '回す' }}</h1>
    </header>

    <div v-if="ready && !g" class="empty"><Icon name="box" /><p>このガチャはありません</p><RouterLink class="btn" to="/local">一覧へ</RouterLink></div>
    <div v-else-if="g && !g.prizes.length" class="empty"><Icon name="gift" /><p>景品がありません</p><RouterLink class="btn primary" :to="`/local/g/${id}`">景品を追加</RouterLink></div>

    <div class="run-cols">
    <div class="run-in">
    <form v-if="g && g.prizes.length" id="draw-form" class="stack" novalidate @keydown.capture="keyed" @pointerdown.capture="viaKey = false" @submit.prevent="draw">
      <ListenerPicker v-model:query="name" v-model:selected="listenerId" :items="pickItems" :error="nameError" :hint="left" @create="createListener" />

      <fieldset v-if="g.pt.comp_pt != null" class="seg" aria-label="引き方">
        <label><input v-model="mode" type="radio" value="count" />連数</label>
        <label><input v-model="mode" type="radio" value="comp" />コンプ</label>
      </fieldset>

      <div v-if="mode === 'count'" class="amount">
        <span class="unit"><input v-model.number="count" class="pt big-in" type="number" inputmode="numeric" min="1" step="1" aria-label="連数" /><span>連</span></span>
        <div class="quick" role="group" aria-label="連数">
          <button v-for="n in quick" :key="n" class="btn" type="button" :aria-pressed="count === n" @click="count = n">{{ n }}連</button>
        </div>
      </div>

      <div class="opts">
        <label v-if="g.pt.haipos_free_rolls && mode !== 'comp'" class="check" :class="{ off: haiposUsed }">
          <input v-model="haipos" type="checkbox" :disabled="haiposUsed" />
          <span class="grow">配ポス特典 +{{ g.pt.haipos_free_rolls }}回</span><span v-if="haiposUsed" class="badge">使用済み</span>
        </label>
        <label class="check"><input v-model="trial" type="checkbox" /><span class="grow">記録しないで試す</span></label>
        <label class="check"><span class="grow">結果の演出</span><select v-model="reveal" class="rv"><option value="normal">標準</option><option value="rich">強め</option><option value="off">なし</option></select></label>
      </div>
    </form>

    </div>
    <div class="run-out">
    <section v-if="shown && g" class="result section" aria-labelledby="res-h">
      <div class="res-head">
        <h2 id="res-h" ref="resultEl" class="res-title" tabindex="-1">{{ shown.listenerName }}<span class="muted num"> · {{ rollsOf(shown.outcome) }}{{ shown.outcome.kind === 'comp' ? '個' : '連' }}<template v-if="shown.outcome.pt_spent"> · {{ shown.outcome.pt_spent.toLocaleString('ja-JP') }}pt</template></span></h2>
        <span v-if="shown.trial" class="badge">試し</span>
      </div>
      <ul :key="shown.at" class="list" :class="{ still: still || reveal === 'off', rich: reveal === 'rich' }">
        <li v-for="(x, i) in grouped" :key="x.key" class="item res reveal" :class="[{ lose: x.lose, shine: !x.lose && x.sort === top }, reveal === 'rich' ? `t${revealTier(i, x.sort, x.lose, winSorts)}` : '']" :style="{ ...revealVars(i), '--c': x.tag?.color ?? undefined }">
          <Rarity class="rar" :name="x.tag?.name" :color="x.tag?.color" />
          <span class="grow"><span class="title" :title="x.name">{{ x.name }}</span><span v-if="x.msg" class="sub">{{ x.msg }}</span></span>
          <span v-if="x.pity" class="badge">天井</span>
          <span v-if="x.isNew" class="badge accent">NEW</span>
          <span v-if="x.n > 1" class="num cnt">×{{ x.n }}</span>
        </li>
      </ul>
      <p v-if="shortNote" class="small muted">{{ shortNote }}</p>
      <p v-if="shown.outcome.stock_out_prize_names.length" class="small muted">在庫切れ: {{ shown.outcome.stock_out_prize_names.join('、') }}</p>

      <div v-if="!shown.trial" class="share grid2">
        <button v-if="user" class="btn primary span2" type="button" @click="copyLink"><Icon name="link" size="sm" />受け取りリンクをコピー</button>
        <button class="btn" type="button" @click="copyShare"><Icon name="copy" size="sm" />X 用にコピー</button>
        <button class="btn" type="button" :disabled="carding" @click="saveCard"><Icon name="image" size="sm" />画像で共有</button>
      </div>
      <p v-if="!shown.trial && !user && registrationOpen" class="small muted">受け取りリンクは<RouterLink to="/signup">アカウント作成</RouterLink>の後に出せます。このガチャはそのまま引き継げます</p>
      <p v-if="link" class="small muted link"><a :href="link" target="_blank" rel="noopener">{{ link }}</a></p>
    </section>

    <section v-if="history.length" class="section" aria-labelledby="hist-h">
      <h2 id="hist-h">さっき引いた</h2>
      <ul class="list">
        <li v-for="d in history" :key="d.local_id" class="item">
          <span class="grow"><span class="title">{{ listenerName(d.listener_local_id) }}</span>
            <span class="sub num">{{ d.kind === 'comp' ? 'コンプ' : `${d.paid_rolls + d.haipos_rolls}連` }}<template v-if="d.pt_spent"> · {{ d.pt_spent.toLocaleString('ja-JP') }}pt</template></span></span>
          <span v-if="unopened(d)" class="badge">未開封</span>
          <time class="sub num" :datetime="d.at">{{ time(d.at) }}</time>
        </li>
      </ul>
    </section>

    </div>
    </div>

    <div v-if="g && g.prizes.length" class="actionbar" @keydown.capture="keyed" @pointerdown.capture="viaKey = false">
      <div class="inner">
        <p id="conv" class="conv num" aria-live="polite">
          <template v-if="mode === 'comp'"><strong>当たり {{ g.prizes.filter((p) => !p.is_lose).length }} 個</strong><span class="muted"> · {{ g.pt.comp_pt?.toLocaleString('ja-JP') }}pt</span></template>
          <template v-else-if="count"><strong>{{ count }}連</strong><span v-if="cost" class="muted"> · {{ cost.toLocaleString('ja-JP') }}pt</span></template>
          <span v-else class="muted">{{ listener ? '連数を入れる' : 'メンバーを選ぶ' }}</span>
          <template v-if="haipos && mode !== 'comp'"><span class="muted"> + 配ポス {{ g.pt.haipos_free_rolls }}回</span></template>
        </p>
        <p v-if="error" class="err" role="alert"><Icon name="alert" size="sm" />{{ error }}</p>
        <button class="btn primary big" type="submit" form="draw-form" :disabled="!listener">引く</button>
      </div>
    </div>
  </main>
</template>

<style scoped>
.amount { display: grid; gap: var(--space-2); }
.big-in { min-height: 64px; font-size: var(--text-2xl); font-weight: 700; padding-right: 56px; }
.quick { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.quick .btn { flex: 1 1 0; min-width: 76px; flex-direction: column; gap: 0; min-height: 56px; }
.quick .btn[aria-pressed="true"] { border-color: var(--color-foreground); box-shadow: inset 0 0 0 1px var(--color-foreground); }
.quick .btn.quiet { flex: 0 0 auto; }
.conv { min-height: 26px; font-size: var(--text-md); }
.conv strong { font-size: var(--text-lg); }
.opts { display: grid; background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.opts > * + * { border-top: 1px solid var(--color-border); }
.check { display: flex; align-items: center; gap: var(--space-3); min-height: 52px; padding: 0 var(--space-4); font-weight: 600; }
.check input { width: 22px; height: 22px; min-height: 0; accent-color: var(--color-foreground); flex: none; }
.check .grow { flex: 1; }
.check .rv { width: auto; flex: none; }
.check.off { color: var(--color-muted-foreground); }
.res-head { display: flex; align-items: center; justify-content: space-between; padding: 0 var(--space-1); }
.res-title { font-size: var(--text-lg); color: var(--color-foreground); scroll-margin-top: 72px; scroll-margin-bottom: 160px; }
.res .rar { width: 64px; flex: none; }
.cnt { font-weight: 700; }
.lose { color: var(--color-muted-foreground); }
.share { display: grid; margin-top: var(--space-1); gap: var(--space-2); }
.link { overflow-wrap: anywhere; }
.span2 { grid-column: 1 / -1; }
</style>
