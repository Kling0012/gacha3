<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import Rarity from '../../components/Rarity.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type GachaSet, type HistoryItem, type RollBody, type RollResponse, type Target } from '../../api/index.ts'
import { convertPtToRolls, PtError } from '../../domain/pt.ts'
import { shareText } from '../../domain/draw.ts'
import { copyText, toast } from '../../toast.ts'
import { drawCard, shareCard } from '../../domain/card.ts'
import PityChoices from '../../components/account/PityChoices.vue'
import DiscordPick from '../../components/account/DiscordPick.vue'
import type { DiscordForTarget, DiscordState } from '../../api/index.ts'
import { errText, nextPitiesServer, num } from '../../components/account/util.ts'

const props = defineProps<{ pid: number; sid: number }>()
const g = ref<GachaSet | null>(null)
const targets = ref<Target[]>([])
const recent = ref<HistoryItem[]>([])
const tagOrder = ref(new Map<number, number>())
const loadErr = ref<unknown>(null)

async function loadRecent() {
  try { recent.value = (await api.history(props.pid, { gacha_set_id: props.sid, page_size: 200 })).items } catch { /* さっき引いたが出ないだけ */ }
}

type Mode = 'pt' | 'count' | 'comp'
const name = ref('')
const mode = ref<Mode>('pt')
const pt = ref<number | null>(null)
const count = ref<number | null>(null)
const haipos = ref(false)
const trial = ref(false)
const error = ref('')
const nameError = ref('')
const busy = ref(false)
const resultEl = ref<HTMLElement>()
const nameEl = ref<HTMLInputElement>()
watch(g, (v) => { if (v && v.pt_per_roll == null && mode.value === 'pt') mode.value = 'count' })

const target = computed(() => targets.value.find((t) => t.name === name.value.trim()))
// 打った名前が既存に無ければ、回すときに新しいリスナーを作る。Bot をつないでいればその場で送り先を選ぶ（#114）
const isNew = computed(() => !!name.value.trim() && !target.value)
const dstate = ref<DiscordState | null>(null)
const dpick = ref<DiscordForTarget | null>(null)
const bot = computed(() => !!dstate.value?.enabled && !!dstate.value.guild)
// そのリスナーのこのガチャの履歴（さっき引いた ＋ NEW の判定 ＋ 天井の残り）
const mine = computed(() => (target.value ? recent.value.filter((h) => h.target_id === target.value!.id) : []))
// shortcut: 配ポスの使用済みは履歴に無いので、サーバーの 409 で知らせる（GachaRun のように前もって消さない）。
const pities = computed(() => (g.value && name.value.trim() ? nextPitiesServer(g.value, mine.value.length).slice(0, 2) : []))
const last = ref<RollResponse | null>(null)
const remaining = computed(() => {
  if (!g.value || g.value.draw_mode === 'repeatable') return null
  if (last.value && (g.value.draw_mode === 'exhaustible_set' || last.value.target_id === target.value?.id)) return last.value.remaining_rolls
  const used = new Set((g.value.draw_mode === 'exhaustible_set' ? recent.value : mine.value).map((h) => h.prize_id))
  return g.value.prizes.filter((p) => !used.has(p.id)).length
})

const ptButtons = computed(() => {
  const s = g.value
  if (!s?.pt_per_roll) return []
  return [{ label: '1回', pt: s.pt_per_roll }, ...s.bundles.map((b) => ({ label: `${b.rolls}連`, pt: b.pt }))]
})
const preview = computed(() => {
  const s = g.value
  if (mode.value !== 'pt' || !s?.pt_per_roll || !pt.value) return null
  try { return convertPtToRolls(pt.value, s.pt_per_roll, s.bundles) } catch (e) { return e instanceof PtError ? e.message : null }
})
const canDraw = computed(() => {
  if (!g.value || !name.value.trim() || !g.value.prizes.length) return false
  if (mode.value === 'comp') return true
  if (mode.value === 'pt') return (typeof preview.value === 'object' && preview.value !== null) || (haipos.value && !pt.value)
  return (count.value ?? 0) >= 1 || haipos.value
})

interface Shown { res: RollResponse; trial: boolean; owned: Set<number>; at: string; comp: boolean }
const shown = ref<Shown | null>(null)

watch(() => props.sid, async () => {
  g.value = null; loadErr.value = null; shown.value = null; last.value = null; error.value = ''
  try {
    const [s, ts, tags] = await Promise.all([api.getSet(props.pid, props.sid), api.listTargets(props.pid), api.listTags(props.pid)])
    g.value = s; targets.value = ts; tagOrder.value = new Map(tags.map((t) => [t.id, t.sort_order]))
    api.discordState(props.pid).then((d) => (dstate.value = d)).catch(() => (dstate.value = null))
    await loadRecent()
  } catch (e) { loadErr.value = e }
}, { immediate: true })

async function draw() {
  error.value = ''; nameError.value = ''
  if (!g.value || busy.value) return
  if (!name.value.trim()) { nameError.value = 'リスナーの名前を入れてください'; nameEl.value?.focus(); return }
  if (!canDraw.value) { error.value = mode.value === 'pt' ? 'pt を入れてください' : '連数を入れてください'; return }
  busy.value = true
  try {
    let t = target.value
    if (!t) {
      const d = bot.value ? dpick.value : null
      if (d && 'channel_id' in d && !d.channel_id) { error.value = '送り先のチャンネルを選んでください'; return }
      t = await api.createTarget(props.pid, name.value, d); targets.value = [t, ...targets.value]; dpick.value = null
      if (t.discord_channel_id) toast(`${t.name} さんに Discord の送り先を付けました`)
    }
    let body: RollBody
    if (mode.value === 'comp') body = { target_id: t.id, comp: true }
    else if (mode.value === 'pt') body = pt.value ? { target_id: t.id, pt: pt.value, haipos: haipos.value } : { target_id: t.id, haipos: true }
    else body = count.value ? { target_id: t.id, count: count.value, haipos: haipos.value } : { target_id: t.id, haipos: true }
    const owned = new Set(recent.value.filter((h) => h.target_id === t!.id && !h.is_lose && h.prize_id).map((h) => h.prize_id!))
    const res = await (trial.value ? api.testRoll(props.pid, props.sid, body) : api.roll(props.pid, props.sid, body))
    shown.value = { res, trial: trial.value, owned, at: new Date().toISOString(), comp: mode.value === 'comp' }
    last.value = res
    haipos.value = false
    if (!trial.value) void loadRecent()
    void nextTick(() => resultEl.value?.focus())
  } catch (e) {
    error.value = errText(e, '引けませんでした')
  } finally { busy.value = false }
}

const grouped = computed(() => {
  if (!shown.value) return []
  const m = new Map<string, { key: string; name: string; tag: { name: string; color: string | null } | null; n: number; pity: boolean; isNew: boolean; sort: number; lose: boolean; msg: string | null }>()
  for (const r of shown.value.res.results) {
    const key = r.prize_id != null ? String(r.prize_id) : 'choice'
    const cur = m.get(key) ?? { key, name: r.prize_name, tag: r.tag, n: 0, pity: false, isNew: r.prize_id != null && !r.is_lose && !shown.value.owned.has(r.prize_id), sort: r.is_lose ? 999 : r.prize_id == null ? -999 : -(r.tag ? tagOrder.value.get(r.tag.id) ?? 0 : -1), lose: r.is_lose, msg: r.lose_message }
    cur.n++
    cur.pity ||= r.is_pity
    m.set(key, cur)
  }
  return [...m.values()].sort((a, b) => a.sort - b.sort)
})
const rollsOf = (s: Shown) => (s.comp ? s.res.results.length : s.res.paid_rolls + s.res.haipos_rolls)
const winNames = computed(() => grouped.value.filter((x) => !x.lose).flatMap((x) => Array(x.n).fill(x.name) as string[]))

async function copyLink() {
  const url = shown.value?.res.dl_url
  toast(url && (await copyText(url)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした')
}
const carding = ref(false)
async function saveCard() {
  const s = shown.value
  if (!s || carding.value) return
  carding.value = true
  try {
    const blob = await drawCard({ gacha: s.res.gacha_set_name, listener: s.res.target_name, rolls: rollsOf(s), pt: s.res.pt_spent, at: s.at,
      rows: grouped.value.map((x) => ({ name: x.name, tag: x.tag?.name, color: x.tag?.color, n: x.n, pity: x.pity, lose: x.lose })) })
    const r = await shareCard(blob, `${s.res.target_name}-${s.res.gacha_set_name}.png`)
    if (r === 'saved') toast('画像を保存しました')
  } catch (e) { toast(errText(e, '画像を作れませんでした')) } finally { carding.value = false }
}
async function copyShare() {
  if (!shown.value) return
  const t = shareText(shown.value.res.target_name, shown.value.res.gacha_set_name, rollsOf(shown.value), winNames.value, shown.value.res.dl_url)
  toast((await copyText(t)) ? '結果をコピーしました' : 'コピーできませんでした')
}

// さっき引いた（同じ時刻の行を 1 回の「引く」にまとめる）
const draws = computed(() => {
  const m = new Map<string, { key: string; name: string; at: string; n: number }>()
  for (const h of recent.value) {
    const key = `${h.rolled_at}:${h.target_id}`
    const cur = m.get(key) ?? { key, name: h.target_name ?? '', at: h.rolled_at, n: 0 }
    cur.n++
    m.set(key, cur)
  }
  return [...m.values()].slice(0, 8)
})
const time = (iso: string) => new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })
const names = computed(() => targets.value.slice(0, 50))
</script>

<template>
  <main id="main" class="page has-action" tabindex="-1">
    <header class="bar">
      <BackLink :to="`/p/${pid}/g/${sid}`" label="ガチャの中身へ" />
      <h1>{{ g?.name ?? '回す' }}</h1>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!g" class="stack" aria-busy="true" aria-label="読み込み中"><span class="sk a" /><span class="sk b" /></div>
    <div v-else-if="!g.prizes.length" class="empty"><Icon name="gift" /><p>景品がありません</p><RouterLink class="btn primary" :to="`/p/${pid}/g/${sid}`">景品を足す</RouterLink></div>

    <form v-if="g && g.prizes.length" id="draw-form" class="stack" novalidate @submit.prevent="draw">
      <label class="field">リスナー
        <input ref="nameEl" v-model="name" name="listener" list="listeners" autocomplete="off" maxlength="40" enterkeyhint="next" required
          :aria-invalid="!!nameError" aria-describedby="name-err pity-line" @input="nameError = ''" />
        <datalist id="listeners"><option v-for="t in names" :key="t.id" :value="t.name" /></datalist>
        <span id="name-err" class="err" role="alert"><template v-if="nameError"><Icon name="alert" size="sm" />{{ nameError }}</template></span>
        <span v-if="isNew" class="badge newl">新しいリスナー</span>
      </label>
      <DiscordPick v-if="isNew && bot" v-model="dpick" :pid="pid" :can-create="!!dstate?.can_create" :name="name" />
      <p id="pity-line" class="small muted num line">
        <template v-if="remaining != null">残り {{ num(remaining) }} 回<template v-if="pities.length"> · </template></template>
        <template v-if="pities.length">次の天井まで: {{ pities.map((p) => `${p.label} あと ${num(p.left)} 連`).join('、') }}</template>
      </p>

      <fieldset class="seg" aria-label="引き方">
        <label v-if="g.pt_per_roll != null"><input v-model="mode" type="radio" value="pt" />pt</label>
        <label><input v-model="mode" type="radio" value="count" />連数</label>
        <label v-if="g.comp_pt != null"><input v-model="mode" type="radio" value="comp" />コンプ</label>
      </fieldset>

      <div v-if="mode === 'pt'" class="amount">
        <span class="unit"><input v-model.number="pt" class="pt big-in" type="number" inputmode="numeric" min="0" step="1" aria-label="pt" aria-describedby="conv" /><span>pt</span></span>
        <div class="quick" role="group" aria-label="pt を足す">
          <button v-for="b in ptButtons" :key="b.label" class="btn" type="button" @click="pt = (pt ?? 0) + b.pt">
            <span>+{{ b.label }}</span><span class="muted num small">{{ num(b.pt) }}</span>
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
        <label v-if="g.haipos_free_rolls && mode !== 'comp'" class="check">
          <input v-model="haipos" type="checkbox" /><span class="grow">配ポス特典 +{{ g.haipos_free_rolls }}回</span>
        </label>
        <label class="check"><input v-model="trial" type="checkbox" /><span class="grow">試し（記録しない）</span></label>
      </div>
    </form>

    <section v-if="shown" class="result section" aria-labelledby="res-h">
      <div class="res-head">
        <h2 id="res-h" ref="resultEl" class="res-title" tabindex="-1">{{ shown.res.target_name }}<span class="muted num"> · {{ rollsOf(shown) }}{{ shown.comp ? '個' : '連' }}<template v-if="shown.res.pt_spent"> · {{ num(shown.res.pt_spent) }}pt</template></span></h2>
        <span v-if="shown.trial" class="badge">試し</span>
      </div>
      <ul :key="shown.at" class="list">
        <li v-for="(x, i) in grouped" :key="x.key" class="item res reveal" :class="{ lose: x.lose }" :style="{ '--i': Math.min(i, 10) }">
          <span class="rar"><Rarity :name="x.tag?.name" :color="x.tag?.color" /></span>
          <span class="grow"><span class="title">{{ x.name }}</span><span v-if="x.lose && x.msg" class="sub">{{ x.msg }}</span></span>
          <span v-if="x.pity" class="badge">天井</span>
          <span v-if="x.isNew" class="badge accent">NEW</span>
          <span v-if="x.n > 1" class="num cnt">×{{ x.n }}</span>
        </li>
      </ul>
      <p v-if="shown.res.stock_out_prize_names.length" class="small muted">在庫切れ: {{ shown.res.stock_out_prize_names.join('、') }}</p>
      <p v-if="shown.res.pt_leftover" class="small muted num">余り {{ num(shown.res.pt_leftover) }}pt</p>
      <div v-if="!shown.trial" class="grid2 share">
        <button class="btn primary span2" type="button" @click="copyLink"><Icon name="link" size="sm" />受け取りリンクをコピー</button>
        <button class="btn" type="button" @click="copyShare"><Icon name="copy" size="sm" />X 用にコピー</button>
        <button class="btn" type="button" :disabled="carding" @click="saveCard"><Icon name="image" size="sm" />画像で共有</button>
      </div>
      <p v-if="!shown.trial && shown.res.dl_url" class="small muted link"><a :href="shown.res.dl_url" target="_blank" rel="noopener">{{ shown.res.dl_url }}</a></p>
    </section>

    <PityChoices v-if="g && g.pity_rules.some((r) => r.reward.kind === 'choice')" :pid="pid" :sid="sid" :prizes="g.prizes" :targets="targets" :stamp="last" @chosen="loadRecent" />

    <section v-if="draws.length" class="section" aria-labelledby="hist-h">
      <h2 id="hist-h">さっき引いた</h2>
      <ul class="list">
        <li v-for="d in draws" :key="d.key" class="item">
          <span class="grow"><span class="title">{{ d.name }}</span><span class="sub num">{{ d.n }}個</span></span>
          <time class="sub num" :datetime="d.at">{{ time(d.at) }}</time>
        </li>
      </ul>
    </section>

    <div v-if="g && g.prizes.length" class="actionbar">
      <div class="inner">
        <p id="conv" class="conv num" aria-live="polite">
          <template v-if="mode === 'comp'"><strong>当たり {{ g.prizes.filter((p) => !p.is_lose).length }} 個</strong><span class="muted"> · {{ num(g.comp_pt ?? 0) }}pt</span></template>
          <template v-else-if="mode === 'pt' && preview && typeof preview === 'object'"><strong>{{ preview.rolls }}連</strong><span class="muted"> · {{ num(preview.spent) }}pt<template v-if="preview.leftover"> · 余り {{ num(preview.leftover) }}pt</template></span></template>
          <span v-else-if="mode === 'pt' && typeof preview === 'string'" class="err">{{ preview }}</span>
          <template v-else-if="mode === 'count' && count"><strong>{{ count }}連</strong></template>
          <span v-else class="muted">{{ mode === 'pt' ? 'pt を入れる' : '連数を入れる' }}</span>
          <template v-if="haipos && mode !== 'comp'"><span class="muted"> + 配ポス {{ g.haipos_free_rolls }}回</span></template>
        </p>
        <p class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
        <button class="btn primary big" type="submit" form="draw-form" :disabled="busy" :aria-busy="busy">{{ busy ? '引いています…' : '引く' }}</button>
      </div>
    </div>
  </main>
</template>

<style scoped>
.sk.a { display: block; height: 72px; }
.sk.b { display: block; height: 200px; }
.line { min-height: 22px; margin-top: calc(-1 * var(--space-2)); }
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
.res-head { display: flex; align-items: center; justify-content: space-between; padding: 0 var(--space-1); }
.res-title { font-size: var(--text-lg); color: var(--color-foreground); scroll-margin-top: 72px; scroll-margin-bottom: 160px; }
.res .rar { width: 64px; flex: none; }
.cnt { font-weight: 700; }
.lose { color: var(--color-muted-foreground); }
.share { margin-top: var(--space-1); }
.share .btn { white-space: normal; text-align: center; }
.link { overflow-wrap: anywhere; }
.span2 { grid-column: 1 / -1; }
.newl { align-self: flex-start; justify-self: start; width: fit-content; margin-top: var(--space-1); }
</style>
