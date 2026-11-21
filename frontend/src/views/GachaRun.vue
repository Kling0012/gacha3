<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import BackLink from '../components/BackLink.vue'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import { api, ApiError } from '../api/index.ts'
import { convertPtToRolls, PtError } from '../domain/pt.ts'
import { exhaustibleLeft, listenerState, nextPities, roll, RollError, shareText, toDraw, type RollOutcome, type RollRequest } from '../domain/draw.ts'
import { uid } from '../domain/templates.ts'
import { rank } from '../domain/tags.ts'
import type { Draw } from '../domain/types.ts'
import { addDraw, findGacha, listenerByName, ready, snapshot, ws } from '../store/workspace.ts'
import { registrationOpen, user } from '../store/session.ts'
import { copyText, toast } from '../toast.ts'
import { drawCard, shareCard } from '../domain/card.ts'

const props = defineProps<{ id: string }>()
const g = computed(() => findGacha(props.id))
const tagMap = computed(() => new Map(ws.tags.map((t) => [t.local_id, t])))

type Mode = 'pt' | 'count' | 'comp'
const name = ref('')
const mode = ref<Mode>('pt')
const pt = ref<number | null>(null)
const count = ref<number | null>(null)
const haipos = ref(false)
const trial = ref(false)
const error = ref('')
const nameError = ref('')
const resultEl = ref<HTMLElement>()
const nameEl = ref<HTMLInputElement>()

watch(g, (v) => { if (v && v.pt.pt_per_roll == null && mode.value === 'pt') mode.value = 'count' }, { immediate: true })

const listener = computed(() => ws.listeners.find((l) => l.name === name.value.trim()))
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

const ptButtons = computed(() => {
  const s = g.value?.pt
  if (!s?.pt_per_roll) return []
  const list = [{ label: '1回', pt: s.pt_per_roll }]
  for (const b of s.bundles) list.push({ label: `${b.rolls}連`, pt: b.pt })
  return list
})

const preview = computed(() => {
  const s = g.value?.pt
  if (mode.value !== 'pt' || !s?.pt_per_roll || !pt.value) return null
  try {
    return convertPtToRolls(pt.value, s.pt_per_roll, s.bundles)
  } catch (e) {
    return e instanceof PtError ? e.message : null
  }
})

const canDraw = computed(() => {
  if (!g.value || !name.value.trim() || !g.value.prizes.length) return false
  if (mode.value === 'comp') return true
  if (mode.value === 'pt') return (typeof preview.value === 'object' && preview.value !== null) || (haipos.value && !pt.value)
  return (count.value ?? 0) >= 1 || haipos.value
})

interface Shown { outcome: RollOutcome; listenerName: string; listenerId: string; trial: boolean; at: string }
const shown = ref<Shown | null>(null)
const link = ref<string | null>(null)

function draw() {
  error.value = ''
  nameError.value = ''
  if (!g.value) return
  if (!name.value.trim()) { nameError.value = 'リスナーの名前を入れてください'; nameEl.value?.focus(); return }
  if (!canDraw.value) { error.value = mode.value === 'pt' ? 'pt を入れてください' : '連数を入れてください'; return }
  let req: RollRequest
  if (mode.value === 'comp') req = { mode: 'comp' }
  else if (mode.value === 'pt') req = pt.value ? { mode: 'pt', pt: pt.value, haipos: haipos.value } : { mode: 'haipos' }
  else req = count.value ? { mode: 'count', count: count.value, haipos: haipos.value } : { mode: 'haipos' }
  const l = listenerByName(name.value)
  try {
    const o = roll(ws, g.value, l.local_id, req)
    const at = new Date().toISOString()
    if (!trial.value) addDraw(toDraw(o, g.value.local_id, l.local_id, uid('d')))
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
  const owned = new Set<string>()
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

const rollsOf = (o: RollOutcome) => (o.kind === 'comp' ? o.results.length : o.paid_rolls + o.haipos_rolls)
const winNames = computed(() => grouped.value.filter((x) => !x.lose).flatMap((x) => Array(x.n).fill(x.name) as string[]))

const carding = ref(false)
async function saveCard() {
  const s = shown.value
  if (!s || !g.value || carding.value) return
  carding.value = true
  try {
    const blob = await drawCard({ gacha: g.value.name, listener: s.listenerName, rolls: rollsOf(s.outcome), pt: s.outcome.pt_spent, at: s.at,
      rows: grouped.value.map((x) => ({ name: x.name, tag: x.tag?.name, color: x.tag?.color, n: x.n, pity: x.pity, lose: x.lose })) })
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
    if (!link.value) link.value = (await api.publishDraw(snapshot(), g.value.local_id, shown.value.listenerId)).dl_url
    toast((await copyText(link.value)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : 'リンクを作れませんでした')
  }
}

const history = computed(() => (g.value ? ws.draws.filter((d) => d.gacha_local_id === g.value!.local_id).slice(0, 8) : []))
const listenerName = (id: string) => ws.listeners.find((l) => l.local_id === id)?.name ?? ''
// 端末のガチャには受け取りリンクが無いので「未開封」は出さない（アカウントの画面で出す）
const unopened = (_d: Draw) => false
const time = (iso: string) => new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })
const names = computed(() => [...ws.listeners].reverse().slice(0, 50))
</script>

<template>
  <main id="main" class="page has-action" tabindex="-1">
    <header class="bar">
      <BackLink :to="`/local/g/${id}`" label="ガチャの中身へ" />
      <h1>{{ g?.name ?? '回す' }}</h1>
    </header>

    <div v-if="ready && !g" class="empty"><Icon name="box" /><p>このガチャはありません</p><RouterLink class="btn" to="/local">一覧へ</RouterLink></div>
    <div v-else-if="g && !g.prizes.length" class="empty"><Icon name="gift" /><p>景品がありません</p><RouterLink class="btn primary" :to="`/local/g/${id}`">景品を足す</RouterLink></div>

    <form v-if="g && g.prizes.length" id="draw-form" class="stack" novalidate @submit.prevent="draw">
      <label class="field">リスナー
        <input ref="nameEl" v-model="name" name="listener" list="listeners" autocomplete="off" maxlength="40" enterkeyhint="next" required
          :aria-invalid="!!nameError" aria-describedby="name-err" @input="nameError = ''" />
        <datalist id="listeners"><option v-for="l in names" :key="l.local_id" :value="l.name" /></datalist>
        <span v-if="left" class="hint num">{{ left }}</span>
        <span id="name-err" class="err" role="alert"><template v-if="nameError"><Icon name="alert" size="sm" />{{ nameError }}</template></span>
      </label>

      <fieldset class="seg" aria-label="引き方">
        <label v-if="g.pt.pt_per_roll != null"><input v-model="mode" type="radio" value="pt" />pt</label>
        <label><input v-model="mode" type="radio" value="count" />連数</label>
        <label v-if="g.pt.comp_pt != null"><input v-model="mode" type="radio" value="comp" />コンプ</label>
      </fieldset>

      <div v-if="mode === 'pt'" class="amount">
        <span class="unit"><input v-model.number="pt" class="pt big-in" type="number" inputmode="numeric" min="0" step="1" aria-label="pt" aria-describedby="conv" /><span>pt</span></span>
        <div class="quick" role="group" aria-label="pt を足す">
          <button v-for="b in ptButtons" :key="b.label" class="btn" type="button" @click="pt = (pt ?? 0) + b.pt">
            <span>+{{ b.label }}</span><span class="muted num small">{{ b.pt.toLocaleString('ja-JP') }}</span>
          </button>
          <button class="btn quiet" type="button" :disabled="!pt" @click="pt = null">クリア</button>
        </div>
      </div>

      <div v-else-if="mode === 'count'" class="amount">
        <span class="unit"><input v-model.number="count" class="pt big-in" type="number" inputmode="numeric" min="1" max="1000" step="1" aria-label="連数" /><span>連</span></span>
        <div class="quick" role="group" aria-label="連数">
          <button v-for="n in [1, 10, 11]" :key="n" class="btn" type="button" :aria-pressed="count === n" @click="count = n">{{ n }}連</button>
        </div>
      </div>

      <div class="opts">
        <label v-if="g.pt.haipos_free_rolls && mode !== 'comp'" class="check" :class="{ off: haiposUsed }">
          <input v-model="haipos" type="checkbox" :disabled="haiposUsed" />
          <span class="grow">配ポス特典 +{{ g.pt.haipos_free_rolls }}回</span><span v-if="haiposUsed" class="badge">使用済み</span>
        </label>
        <label class="check"><input v-model="trial" type="checkbox" /><span class="grow">試し（記録しない）</span></label>
      </div>
    </form>

    <section v-if="shown && g" class="result section" aria-labelledby="res-h">
      <div class="res-head">
        <h2 id="res-h" ref="resultEl" class="res-title" tabindex="-1">{{ shown.listenerName }}<span class="muted num"> · {{ rollsOf(shown.outcome) }}{{ shown.outcome.kind === 'comp' ? '個' : '連' }}<template v-if="shown.outcome.pt_spent"> · {{ shown.outcome.pt_spent.toLocaleString('ja-JP') }}pt</template></span></h2>
        <span v-if="shown.trial" class="badge">試し</span>
      </div>
      <ul :key="shown.at" class="list">
        <li v-for="(x, i) in grouped" :key="x.key" class="item res reveal" :class="{ lose: x.lose }" :style="{ '--i': Math.min(i, 10) }">
          <Rarity class="rar" :name="x.tag?.name" :color="x.tag?.color" />
          <span class="grow"><span class="title">{{ x.name }}</span><span v-if="x.msg" class="sub">{{ x.msg }}</span></span>
          <span v-if="x.pity" class="badge">天井</span>
          <span v-if="x.isNew" class="badge accent">NEW</span>
          <span v-if="x.n > 1" class="num cnt">×{{ x.n }}</span>
        </li>
      </ul>
      <p v-if="shown.outcome.stock_out_prize_names.length" class="small muted">在庫切れ: {{ shown.outcome.stock_out_prize_names.join('、') }}</p>

      <div v-if="!shown.trial" class="share grid2">
        <button v-if="user" class="btn primary span2" type="button" @click="copyLink"><Icon name="link" size="sm" />受け取りリンクをコピー</button>
        <button class="btn" type="button" @click="copyShare"><Icon name="copy" size="sm" />X 用にコピー</button>
        <button class="btn" type="button" :disabled="carding" @click="saveCard"><Icon name="image" size="sm" />画像で共有</button>
      </div>
      <p v-if="!shown.trial && !user && registrationOpen" class="small muted">受け取りリンクは<RouterLink to="/signup">アカウントを作る</RouterLink>と出せます（このガチャはそのまま引き継げます）</p>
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

    <div v-if="g && g.prizes.length" class="actionbar">
      <div class="inner">
        <p id="conv" class="conv num" aria-live="polite">
          <template v-if="mode === 'comp'"><strong>当たり {{ g.prizes.filter((p) => !p.is_lose).length }} 個</strong><span class="muted"> · {{ g.pt.comp_pt?.toLocaleString('ja-JP') }}pt</span></template>
          <template v-else-if="mode === 'pt' && preview && typeof preview === 'object'"><strong>{{ preview.rolls }}連</strong><span class="muted"> · {{ preview.spent.toLocaleString('ja-JP') }}pt<template v-if="preview.leftover"> · 余り {{ preview.leftover.toLocaleString('ja-JP') }}pt</template></span></template>
          <span v-else-if="mode === 'pt' && typeof preview === 'string'" class="err">{{ preview }}</span>
          <template v-else-if="mode === 'count' && count"><strong>{{ count }}連</strong></template>
          <span v-else class="muted">{{ mode === 'pt' ? 'pt を入れる' : '連数を入れる' }}</span>
          <template v-if="haipos && mode !== 'comp'"><span class="muted"> + 配ポス {{ g.pt.haipos_free_rolls }}回</span></template>
        </p>
        <p v-if="error" class="err" role="alert"><Icon name="alert" size="sm" />{{ error }}</p>
        <button class="btn primary big" type="submit" form="draw-form">引く</button>
      </div>
    </div>
  </main>
</template>

<style scoped>
.amount { display: grid; gap: var(--space-2); }
.big-in { min-height: 64px; font-size: var(--text-2xl); font-weight: 700; padding-right: 56px; }
.quick { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.quick .btn { flex: 1 1 0; min-width: 76px; flex-direction: column; gap: 0; min-height: 56px; }
.quick .btn[aria-pressed="true"] { border-color: var(--color-primary); box-shadow: inset 0 0 0 1px var(--color-primary); }
.quick .btn.quiet { flex: 0 0 auto; }
.conv { min-height: 26px; font-size: var(--text-md); }
.conv strong { font-size: var(--text-lg); }
.opts { display: grid; background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.opts > * + * { border-top: 1px solid var(--color-border); }
.check { display: flex; align-items: center; gap: var(--space-3); min-height: 52px; padding: 0 var(--space-4); font-weight: 600; }
.check input { width: 22px; height: 22px; min-height: 0; accent-color: var(--color-primary); flex: none; }
.check .grow { flex: 1; }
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
