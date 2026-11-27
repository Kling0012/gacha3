<script setup lang="ts">
import { nameKey, sameName } from '../../domain/names.ts'
import { drawLabel as labelFor } from '../../domain/runLabel.ts'
import { useReveal } from '../../composables/reveal.ts'
import { revealTier, revealVars, topSort } from '../../domain/reveal.ts'
import { afterRollError } from '../../domain/rollError.ts'
import { BUSY_TEXT, withBusyRetry } from '../../domain/rollRetry.ts'
import { ApiError } from '../../api/index.ts'
import { computed, nextTick, ref, watch } from 'vue'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import Rarity from '../../components/Rarity.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type GachaProgress, type GachaSet, type HistoryItem, type RollBody, type RollResponse, type Target, type Person } from '../../api/index.ts'
import { costForRolls } from '../../domain/pt.ts'
import { ptToRolls } from '../../domain/ptCalc.ts'
import { itemsFromDetail, resultRows, rollCount } from '../../domain/rollItems.ts'
import ListenerPicker from '../../components/ListenerPicker.vue'
import { shareText } from '../../domain/draw.ts'
import { copyText, toast } from '../../toast.ts'
import { drawCards, shareCard, xIntent } from '../../domain/card.ts'
import { cardOptions } from '../../store/cardPrefs.ts'
import { features } from '../../store/features.ts'
import { paid } from '../../api/paid.ts'
import PityChoices from '../../components/account/PityChoices.vue'
import DiscordPick from '../../components/account/DiscordPick.vue'
import WatchShare from '../../components/account/WatchShare.vue'
import ResultFix from '../../components/account/ResultFix.vue'
import type { DiscordForTarget, DiscordState, DrawDetail, PrizeTag } from '../../api/index.ts'
import { errText, nextPitiesServer, num } from '../../components/account/util.ts'
import { balanceOn, ptInput, setBalanceOn, shortText } from '../../domain/ptEntries.ts'

const props = defineProps<{ pid: number; sid: number }>()
const g = ref<GachaSet | null>(null)
const targets = ref<Target[]>([])
const recent = ref<HistoryItem[]>([])
const tagOrder = ref(new Map<number, number>())
const tagList = ref<PrizeTag[]>([])
const loadErr = ref<unknown>(null)

async function loadRecent() {
  try { recent.value = (await api.history(props.pid, { gacha_set_id: props.sid, page_size: 200 })).items } catch { /* さっき引いたが出ないだけ */ }
}

// 引き方: 連数を打つ（pt は連数から記録する、2026-11-21）・コンプ
type Mode = 'count' | 'comp'
const name = ref('')
// 選んだ人: このプロジェクトの参加なら target の id（数）、まだ参加していない人なら `l<人の id>`（D1）
const targetId = ref<number | string | null>(null)
const people = ref<Person[]>([])
const projectNames = ref(new Map<number, string>())
const mode = ref<Mode>('count')
const count = ref<number | null>(null)
const haipos = ref(false)
const trial = ref(false)
const error = ref('')
const nameError = ref('')
const busy = ref(false)
const resultEl = ref<HTMLElement>()

// 引く要求が 503（混んでいる）なら、Retry-After だけ待って 1 回だけ押し直す（#222）。
// 押し直しも 503 なら下の catch で今のエラーを出す。503 以外と 200 の後は送り直さない
const retrying = ref(false)
const sendRoll = <T,>(send: () => Promise<T>) => withBusyRetry(send, { wait: (sec) => new Promise((r) => setTimeout(r, sec * 1000)), waiting: (on) => { retrying.value = on } })

// 選んだリスナー（名前ではなく ID で持つ）。作るのは「新しく作る」を押したときだけ
const target = computed(() => targets.value.find((t) => t.id === targetId.value))
const person = computed(() => (typeof targetId.value === 'string' ? people.value.find((p) => `l${p.id}` === targetId.value) ?? null : null))
const creating = ref(false)
const dstate = ref<DiscordState | null>(null)
const dpick = ref<DiscordForTarget | null>(null)
const dnames = ref<string[]>([])
const dnote = ref('')
const bot = computed(() => !!dstate.value?.enabled && !!dstate.value.guild)
const pguild = ref<string | null>(null) // このプロジェクトが結果を送るサーバー（2026-11-23 案 A）
// そのリスナーのこのガチャの全履歴から（サーバーが数える、#122）: 天井の累計・持っている景品・引切の残り
const prog = ref<GachaProgress | null>(null)
async function loadProgress() {
  if (!g.value) return
  const tid = typeof targetId.value === 'number' ? targetId.value : null
  if (tid == null && g.value.draw_mode !== 'exhaustible_set') { prog.value = null; return }
  try { const p = await api.progress(props.pid, props.sid, tid); if ((typeof targetId.value === 'number' ? targetId.value : null) === tid) prog.value = p } catch { prog.value = null }
}
watch([targetId, g], loadProgress)
// 配ポスの使用済みはここに無いので、サーバーの 409（#120）で知らせて配ポスを外す（GachaRun のように前もって消さない）。
const pities = computed(() => (g.value && target.value && prog.value?.target_id === target.value.id ? nextPitiesServer(g.value, prog.value.rolls, prog.value.pt_spent).slice(0, 2) : []))
const last = ref<RollResponse | null>(null)
const remaining = computed(() => (!g.value || g.value.draw_mode === 'repeatable' ? null : prog.value?.remaining ?? null))
const quick = computed(() => [...new Set([1, 10, 11, ...(g.value?.bundles ?? []).map((b) => b.rolls)])].sort((a, b) => a - b).slice(0, 6))
// 記録される pt（1 回の値段×連数、まとめ買いがあれば一番安い組み合わせ）
const cost = computed(() => (g.value && count.value ? costForRolls(count.value, g.value.pt_per_roll, g.value.bundles) : 0))
// 『pt から』: 持っている pt で引ける連数を出すだけ（記録は連数から）。配ポスの無料分は数えない
const ptIn = ref<number | null>(null)
const ptCalc = computed(() => (g.value && ptIn.value != null && ptIn.value !== ('' as unknown) ? ptToRolls(Math.floor(Number(ptIn.value)), g.value.pt_per_roll, g.value.bundles, remaining.value) : null))
const canDrawCount = computed(() => mode.value === 'comp' || (count.value ?? 0) >= 1 || haipos.value)
const canDraw = computed(() => {
  if (!g.value || !(target.value || person.value) || !g.value.prizes.length) return false
  if (mode.value === 'comp') return true
  return (count.value ?? 0) >= 1 || haipos.value
})

// pt の残高（A-3）: 選んだメンバーの残高が 1 以上のときだけ「残高から使う」を出す。既定はオン、外したらメンバーごとに覚える
const lid = computed(() => target.value?.listener_id ?? person.value?.id ?? null)
const balance = computed(() => people.value.find((p) => p.id === lid.value)?.pt_balance ?? 0)
const useBal = ref(true)
watch(lid, (v) => { useBal.value = v == null || balanceOn(v) }, { immediate: true })
function toggleBal() { if (lid.value != null) setBalanceOn(lid.value, useBal.value) }
function moveBalance(id: number, by: number) { const p = people.value.find((x) => x.id === id); if (p) p.pt_balance += by }
// その場で pt を登録（畳んだ形、日時は今）
const ptOpen = ref(false)
const ptAdd = ref('')
const ptMemo = ref('')
const ptErr = ref('')
const ptBusy = ref(false)
async function addPt() {
  const id = lid.value
  const n = ptInput(ptAdd.value)
  ptErr.value = n == null ? '1 以上の整数の pt を入力してください' : ''
  if (id == null || n == null || ptBusy.value) return
  ptBusy.value = true
  try {
    await api.addPtEntry(id, { occurred_at: new Date().toISOString(), pt: n, memo: ptMemo.value.trim() || null })
    moveBalance(id, n); ptAdd.value = ''; ptMemo.value = ''; ptOpen.value = false
    toast(`${num(n)}pt を追加しました`)
  } catch (e) { ptErr.value = errText(e, '登録できませんでした') } finally { ptBusy.value = false }
}

interface Shown { res: RollResponse; trial: boolean; owned: Set<number>; at: string; comp: boolean; voided?: boolean }
const shown = ref<Shown | null>(null)

watch(() => props.sid, async () => {
  localStorage.setItem(`gacha3-last-run-${props.pid}`, String(props.sid))
  g.value = null; loadErr.value = null; shown.value = null; last.value = null; error.value = ''
  try {
    const [s, ts, tags] = await Promise.all([api.getSet(props.pid, props.sid), api.listTargets(props.pid), api.listTags(props.pid, props.sid)])
    api.listPeople().then((ps) => (people.value = ps)).catch(() => (people.value = []))
    api.myProjects().then((ps) => (projectNames.value = new Map(ps.map((p) => [p.id, p.name])))).catch(() => {})
    g.value = s; targets.value = ts; tagList.value = tags; tagOrder.value = new Map(tags.map((t) => [t.id, t.sort_order]))
    api.discordState().then((d) => {
      dstate.value = d
      // 名前の候補に Discord のメンバー（A-2）。Bot をつないだ人だけ。一覧はサーバーが 10 秒覚える
      if (d.enabled && d.guild) api.discordGuildMembers().then((m) => { dnames.value = m.names; dnote.value = m.error ?? '' }).catch(() => {})
      if (d.enabled && d.guild) api.projectDiscordGuild(props.pid).then((x) => (pguild.value = x)).catch(() => {})
    }).catch(() => (dstate.value = null))
    await loadRecent()
  } catch (e) { loadErr.value = e }
}, { immediate: true })

async function createListener(n: string) {
  error.value = ''; nameError.value = ''
  const d = bot.value ? dpick.value : null
  if (d && 'channel_id' in d && !d.channel_id) { nameError.value = '送り先のチャンネルを選んでください'; return }
  creating.value = true
  try {
    const t = await api.createTarget(props.pid, n, d)
    targets.value = [t, ...targets.value]; targetId.value = t.id; name.value = t.name; dpick.value = null
    toast(t.discord_channel_id ? `${t.name} さんを作って、Discord の送り先を設定しました` : `${t.name} さんを作りました`)
  } catch (e) { nameError.value = errText(e, '作れませんでした') } finally { creating.value = false }
}

// まだいない名前（D16）: 主ボタンが「「◯◯」を作って引く」。試しのときは作らずにその名前で引く
const newName = computed(() => (!target.value && !person.value && nameKey(name.value) && !sameName(pickItems.value, name.value) ? name.value.trim() : ''))
const drawLabel = computed(() => labelFor(newName.value, trial.value))

// 試しでまだいない人（作らない、何も書かない）
async function testNew() {
  if (!g.value) return
  busy.value = true
  try {
    const body: RollBody = mode.value === 'comp' ? { target_id: null, name: newName.value, comp: true } : count.value ? { target_id: null, name: newName.value, count: count.value, haipos: haipos.value } : { target_id: null, name: newName.value, haipos: true }
    const res = await sendRoll(() => api.testRoll(props.pid, props.sid, body))
    still.value = viaKey.value
    shown.value = { res, trial: true, owned: new Set(), at: new Date().toISOString(), comp: mode.value === 'comp' }
    void nextTick(() => resultEl.value?.focus())
  } catch (e) { error.value = errText(e, '引けませんでした') } finally { busy.value = false }
}

async function draw() {
  error.value = ''; nameError.value = ''
  if (!g.value || busy.value || creating.value) return
  if (newName.value) {
    if (!canDrawCount.value) { error.value = '連数を入れてください'; return }
    if (!trial.value) {
      await createListener(newName.value)
      if (!target.value) return
    }
  }
  let t = target.value
  const joining = !t ? person.value : null
  if (!t && !joining && newName.value && trial.value) return void testNew()
  if (!t && !joining) { nameError.value = name.value.trim() ? 'メンバーを選ぶか、新しく作ってください' : 'メンバーの名前を入れてください'; return }
  if (!canDraw.value) { error.value = '連数を入れてください'; return }
  // 試しは記録しないので、まだこのプロジェクトにいない人の参加も作らない
  if (joining && trial.value) { error.value = `${joining.name} さんはまだこのプロジェクトにいません。試しで引くときは、このプロジェクトの人を選んでください`; return }
  busy.value = true
  try {
    if (joining) {
      // その人がこのプロジェクトに初めて出る: 参加の記録だけ作る（人は作らない、D1）
      t = await api.createTarget(props.pid, joining.name, null, joining.id)
      targets.value = [t, ...targets.value]; targetId.value = t.id
    }
    if (!t) return
    let body: RollBody
    if (mode.value === 'comp') body = { target_id: t.id, comp: true }
    else body = count.value ? { target_id: t.id, count: count.value, haipos: haipos.value } : { target_id: t.id, haipos: true }
    if (!trial.value && useBal.value && balance.value >= 1 && g.value?.pt_per_roll) body.use_balance = true
    const owned = new Set(prog.value?.target_id === t.id ? prog.value.owned_prize_ids : [])
    const res = await sendRoll(() => (trial.value ? api.testRoll(props.pid, props.sid, body) : api.roll(props.pid, props.sid, body)))
    still.value = viaKey.value
    shown.value = { res, trial: trial.value, owned, at: new Date().toISOString(), comp: mode.value === 'comp' }
    last.value = res
    if (res.balance_used && t.listener_id) moveBalance(t.listener_id, -res.balance_used)
    haipos.value = false
    if (!trial.value) { void loadRecent(); void loadProgress() }
    void nextTick(() => resultEl.value?.focus())
  } catch (e) {
    const r = afterRollError(e instanceof ApiError ? e.status : 0, haipos.value, errText(e, '引けませんでした'))
    if (r.dropHaipos) haipos.value = false
    error.value = r.text
  } finally { busy.value = false }
}

// 結果から直した後（#273）: 表示をその場で直した中身にする。取り消しは中身を残して印だけ
function onFixed(d: DrawDetail) {
  const s = shown.value
  if (!s || !g.value) return
  shown.value = d.voided ? { ...s, voided: true } : { ...s, voided: false, res: { ...s.res, items: itemsFromDetail(d, s.res.items, g.value.prizes, tagList.value) } }
  void loadRecent(); void loadProgress()
}

const grouped = computed(() => (shown.value ? resultRows(shown.value.res.items, shown.value.owned, tagOrder.value) : []))
// 一番上のレアリティ（光らせる行）。キーボードで回したときは結果を動かさない（still）
// 仮置き（ファイル未設定）の景品。止めずに 1 行で知らせる
const pendingCount = computed(() => g.value?.prizes.filter((p) => p.is_pending).length ?? 0)
const winSorts = computed(() => (g.value ? g.value.prizes.filter((p) => !p.is_lose && p.tag_id != null).map((p) => -(tagOrder.value.get(p.tag_id!) ?? 0)) : []))
const top = computed(() => topSort(winSorts.value))
const viaKey = ref(false)
const still = ref(false)
const reveal = useReveal()
function keyed(e: KeyboardEvent) { if (e.key === 'Enter' || e.key === ' ') viaKey.value = true }
const shareOf = (s: Shown) => s.res.share_url ?? s.res.dl_url
const rollsOf = (s: Shown) => (s.comp ? rollCount(s.res.items) : s.res.paid_rolls + s.res.haipos_rolls)
const winNames = computed(() => grouped.value.filter((x) => !x.lose).flatMap((x) => Array(x.n).fill(x.name) as string[]))

async function copyLink() {
  const url = shown.value && shareOf(shown.value)
  toast(url && (await copyText(url)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした')
}
const carding = ref(false)
async function saveCard() {
  const s = shown.value
  if (!s || carding.value) return
  carding.value = true
  try {
    const blob = await drawCards(cardInput(s), await cardOptions())
    const r = await shareCard(blob, `${s.res.target_name}-${s.res.gacha_set_name}.png`)
    if (r === 'saved') toast('画像を保存しました')
  } catch (e) { toast(errText(e, '画像を作れませんでした')) } finally { carding.value = false }
}
function cardInput(s: NonNullable<typeof shown.value>) {
  return { gacha: s.res.gacha_set_name, listener: s.res.target_name, rolls: rollsOf(s), pt: s.res.pt_spent, at: s.at,
    rows: grouped.value.map((x) => ({ name: x.name, tag: x.tag?.name, color: x.tag?.color, n: x.n, pity: x.pity, lose: x.lose })) }
}
// X に投稿（有料化の設置、2026-11-24 段 8）: カードの共有ページを作り、投稿画面に URL とタグを渡す
const posting = ref(false)
async function postX() {
  const s = shown.value
  if (!s || posting.value) return
  posting.value = true
  const w = window.open('', '_blank')
  try {
    const o = await cardOptions()
    const [png] = await drawCards(cardInput(s), o)
    const title = `${s.res.gacha_set_name} の結果`
    const page = await paid.shareCardPage(png, title)
    const to = xIntent(title, page.url, o.tags)
    if (w) w.location.href = to; else location.href = to
  } catch (e) { w?.close(); toast(errText(e, '投稿の準備ができませんでした')) } finally { posting.value = false }
}
async function copyShare() {
  if (!shown.value) return
  const t = shareText(shown.value.res.target_name, shown.value.res.gacha_set_name, rollsOf(shown.value), winNames.value, shareOf(shown.value))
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
// このプロジェクトの人を先に、まだ参加していない人（配信者の他のプロジェクトの人）を後ろに
const pickItems = computed(() => {
  const here = new Set(targets.value.map((t) => t.listener_id).filter((x) => x != null))
  return [...targets.value.map((t) => ({ id: t.id as number | string, name: t.name })),
    ...people.value.filter((p) => !here.has(p.id)).map((p) => ({ id: `l${p.id}`, name: p.name, sub: p.project_ids.map((x) => projectNames.value.get(x)).filter(Boolean).join('・') || 'ほかのプロジェクト' }))]
})
const lineHint = computed(() => [remaining.value != null ? `残り ${num(remaining.value)} 回` : '', pities.value.length ? `次の天井まで: ${pities.value.map((p) => `${p.label} あと ${num(p.left)} ${p.unit}`).join('、')}` : ''].filter(Boolean).join(' · '))
</script>

<template>
  <main id="main" class="page run has-action" tabindex="-1">
    <header class="bar">
      <BackLink :to="`/p/${pid}/g/${sid}`" label="ガチャの中身へ" />
      <h1>{{ g?.name ?? '回す' }}</h1>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!g" class="stack" aria-busy="true" aria-label="読み込み中"><span class="sk a" /><span class="sk b" /></div>
    <div v-else-if="!g.prizes.length" class="empty"><Icon name="gift" /><p>景品がありません</p><RouterLink class="btn primary" :to="`/p/${pid}/g/${sid}`">景品を追加</RouterLink></div>

    <div v-else-if="g.status === 'distributed'" class="empty"><Icon name="box" /><p>このガチャは終えました</p><RouterLink class="btn" :to="`/p/${pid}/g/${sid}`">ガチャの中身へ</RouterLink></div>

    <div class="run-cols">
    <div class="run-in">
    <p v-if="g && g.prizes.length && g.status !== 'distributed' && pendingCount" class="small muted pending-note">
      <RouterLink :to="{ path: `/p/${pid}/g/${sid}`, query: { pending: '1' } }">ファイル未設定の景品が {{ pendingCount }} 個</RouterLink>
    </p>

    <form v-if="g && g.prizes.length && g.status !== 'distributed'" id="draw-form" class="stack" novalidate @keydown.capture="keyed" @pointerdown.capture="viaKey = false" @submit.prevent="draw">
      <ListenerPicker v-model:query="name" v-model:selected="targetId" :items="pickItems" :busy="creating" :error="nameError" :hint="lineHint" :names="dnames" :names-note="dnote" inline @create="createListener">
        <template #create><DiscordPick v-if="bot && !trial" v-model="dpick" :can-create="!!dstate?.can_create" :name="name" :current-guild="pguild" compact /></template>
      </ListenerPicker>
      <div v-if="lid != null" class="ptq">
        <button class="btn quiet ptq-open" type="button" :aria-expanded="ptOpen" aria-controls="ptq-in" @click="ptOpen = !ptOpen"><Icon name="plus" size="sm" />pt を登録</button>
        <div v-if="ptOpen" id="ptq-in" class="row ptq-in">
          <label class="field ptq-pt">pt<input v-model="ptAdd" inputmode="numeric" autocomplete="off" :aria-invalid="!!ptErr" aria-describedby="ptq-err" @keydown.enter.prevent="addPt" /></label>
          <label class="field grow">メモ<input v-model="ptMemo" maxlength="200" autocomplete="off" @keydown.enter.prevent="addPt" /></label>
          <button class="btn" type="button" :disabled="ptBusy || !ptAdd.trim()" @click="addPt">登録</button>
        </div>
        <p v-if="ptOpen" id="ptq-err" class="err" role="alert"><template v-if="ptErr"><Icon name="alert" size="sm" />{{ ptErr }}</template></p>
      </div>

      <fieldset v-if="g.comp_pt != null" class="seg" aria-label="引き方">
        <label><input v-model="mode" type="radio" value="count" />連数</label>
        <label><input v-model="mode" type="radio" value="comp" />コンプ</label>
      </fieldset>

      <div v-if="mode === 'count'" class="amount">
        <span class="unit"><input v-model.number="count" class="pt big-in" type="number" inputmode="numeric" min="1" step="1" aria-label="連数" /><span>連</span></span>
        <div class="quick" role="group" aria-label="連数">
          <button v-for="n in quick" :key="n" class="btn" type="button" :aria-pressed="count === n" @click="count = n">{{ n }}連</button>
        </div>
        <details v-if="g.pt_per_roll" class="fold ptc">
          <summary>pt から</summary>
          <div class="ptc-in">
            <span class="unit"><input v-model.number="ptIn" type="number" inputmode="numeric" min="0" step="1" aria-label="持っている pt" aria-describedby="ptc-out" /><span>pt</span></span>
            <p id="ptc-out" class="ptc-out" aria-live="polite">
              <template v-if="ptCalc?.kind === 'ok'">
                <button class="btn" type="button" @click="count = ptCalc.rolls"><strong>{{ ptCalc.rolls }}連</strong><span class="muted num"> · 余り {{ num(ptCalc.leftover) }}pt</span></button>
                <span v-if="ptCalc.capped" class="small muted">残り {{ num(remaining ?? 0) }} 回まで</span>
              </template>
              <span v-else-if="ptCalc?.kind === 'short'" class="muted">あと {{ num(ptCalc.need) }}pt で 1 連</span>
            </p>
          </div>
        </details>
      </div>

      <div class="opts">
        <label v-if="g.haipos_free_rolls && mode !== 'comp'" class="check">
          <input v-model="haipos" type="checkbox" /><span class="grow">配ポス特典 +{{ g.haipos_free_rolls }}回</span>
        </label>
        <label v-if="balance >= 1 && !trial && g.pt_per_roll" class="check"><input v-model="useBal" type="checkbox" @change="toggleBal" /><span class="grow">残高から使う</span><span class="num muted bal">残高 {{ num(balance) }} pt</span></label>
        <label class="check"><input v-model="trial" type="checkbox" /><span class="grow">記録しないで試す</span></label>
        <label class="check"><span class="grow">結果の演出</span><select v-model="reveal" class="rv"><option value="normal">標準</option><option value="rich">強め</option><option value="off">なし</option></select></label>
      </div>
    </form>

    </div>
    <div class="run-out">
    <section v-if="shown" class="result section" aria-labelledby="res-h">
      <div class="res-head">
        <h2 id="res-h" ref="resultEl" class="res-title" tabindex="-1">{{ shown.res.target_name }}<span class="muted num"> · {{ rollsOf(shown) }}{{ shown.comp ? '個' : '連' }}<template v-if="shown.res.pt_spent"> · {{ num(shown.res.pt_spent) }}pt</template><template v-if="shown.res.balance_used"> · 残高から {{ num(shown.res.balance_used) }}</template></span></h2>
        <span v-if="shown.trial" class="badge">試し</span>
        <span v-else-if="shown.voided" class="badge">取り消し</span>
      </div>
      <ul :key="shown.at" class="list" :class="{ still: still || reveal === 'off', rich: reveal === 'rich', void: shown.voided }">
        <li v-for="(x, i) in grouped" :key="x.key" class="item res reveal" :class="[{ lose: x.lose, shine: !x.lose && x.sort === top }, reveal === 'rich' ? `t${revealTier(i, x.sort, x.lose, winSorts)}` : '']" :style="{ ...revealVars(i), '--c': x.tag?.color ?? undefined }">
          <span class="rar"><Rarity :name="x.tag?.name" :color="x.tag?.color" /></span>
          <span class="grow"><span class="title" :title="x.name">{{ x.name }}</span><span v-if="x.lose && x.msg" class="sub">{{ x.msg }}</span></span>
          <span v-if="x.pity" class="badge">天井</span>
          <span v-if="x.isNew" class="badge accent">NEW</span>
          <span v-if="x.n > 1" class="num cnt">×{{ x.n }}</span>
        </li>
      </ul>
      <p v-if="shown.res.stock_out_prize_names.length" class="small muted">在庫切れ: {{ shown.res.stock_out_prize_names.join('、') }}</p>
      <p v-if="shown.res.pt_leftover" class="small muted num">余り {{ num(shown.res.pt_leftover) }}pt</p>
      <p v-if="shown.res.balance_short" class="small muted num">{{ shortText(shown.res.balance_short) }}</p>
      <div v-if="!shown.trial && !shown.voided" class="grid2 share">
        <button class="btn primary span2" type="button" @click="copyLink"><Icon name="link" size="sm" />受け取りリンクをコピー</button>
        <button class="btn" type="button" @click="copyShare"><Icon name="copy" size="sm" />X 用にコピー</button>
        <button class="btn" type="button" :disabled="carding" @click="saveCard"><Icon name="image" size="sm" />画像で共有</button>
        <button v-if="features.billing" class="btn" type="button" :disabled="posting" @click="postX">X に投稿</button>
      </div>
      <p v-if="!shown.trial && !shown.voided && shareOf(shown)" class="small muted link"><a :href="shareOf(shown)!" target="_blank" rel="noopener">{{ shareOf(shown) }}</a></p>
      <ResultFix v-if="g && !shown.trial && shown.res.draw_id" :key="shown.at" class="fixes" :pid="pid" :draw-ref="`d${shown.res.draw_id}`" :prizes="g.prizes" :items="shown.res.items" :voided="!!shown.voided" :name="shown.res.target_name" @changed="onFixed" />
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

    <WatchShare v-if="g && g.prizes.length && g.status !== 'distributed'" :pid="pid" />
    </div>
    </div>

    <div v-if="g && g.prizes.length && g.status !== 'distributed'" class="actionbar" @keydown.capture="keyed" @pointerdown.capture="viaKey = false">
      <div class="inner">
        <p id="conv" class="conv num" aria-live="polite">
          <template v-if="mode === 'comp'"><strong>当たり {{ g.prizes.filter((p) => !p.is_lose).length }} 個</strong><span class="muted"> · {{ num(g.comp_pt ?? 0) }}pt</span></template>
          <template v-else-if="count"><strong>{{ count }}連</strong><span v-if="cost" class="muted"> · {{ num(cost) }}pt</span></template>
          <span v-else class="muted">{{ target || newName ? '連数を入れる' : 'メンバーを選ぶ' }}</span>
          <template v-if="haipos && mode !== 'comp'"><span class="muted"> + 配ポス {{ g.haipos_free_rolls }}回</span></template>
        </p>
        <p class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
        <p class="sr-only" role="status">{{ retrying ? BUSY_TEXT : '' }}</p>
        <button class="btn primary big" type="submit" form="draw-form" :disabled="busy || creating || !(target || person || newName)" :aria-busy="busy"><span :key="retrying ? 'retry' : busy || creating ? 'busy' : drawLabel" class="morph lbl"><template v-if="retrying">{{ BUSY_TEXT }}…</template><template v-else-if="busy || creating">引いています…</template><template v-else-if="newName && !trial">「<span class="q">{{ newName }}</span>」を作って引く</template><template v-else>{{ drawLabel }}</template></span></button>
      </div>
    </div>
  </main>
</template>

<style scoped>
.pending-note { margin: 0 0 var(--space-3); }
.lbl { display: inline-flex; min-width: 0; white-space: nowrap; }
.lbl .q { display: inline-block; max-width: 9.5em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; vertical-align: bottom; }
.sk.a { display: block; height: 72px; }
.sk.b { display: block; height: 200px; }
.line { min-height: 22px; margin-top: calc(-1 * var(--space-2)); }
.amount { display: grid; gap: var(--space-2); }
.big-in { min-height: 64px; font-size: var(--text-2xl); font-weight: 700; padding-right: 56px; }
.quick { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.quick .btn { flex: 1 1 0; min-width: 76px; flex-direction: column; gap: 0; min-height: 56px; }
.quick .btn[aria-pressed="true"] { border-color: var(--color-foreground); box-shadow: inset 0 0 0 1px var(--color-foreground); }
.quick .btn.quiet { flex: 0 0 auto; }
.ptc { border-radius: var(--radius-lg); }
.ptc-in { display: grid; gap: var(--space-2); padding: 0 var(--space-4) var(--space-3); }
.ptc-out { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); min-height: 44px; margin: 0; }
.conv { min-height: 26px; font-size: var(--text-md); }
.conv strong { font-size: var(--text-lg); }
.opts { display: grid; background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.opts > * + * { border-top: 1px solid var(--color-border); }
.check { display: flex; align-items: center; gap: var(--space-3); min-height: 52px; padding: 0 var(--space-4); font-weight: 600; }
.check input { width: 22px; height: 22px; min-height: 0; accent-color: var(--color-foreground); flex: none; }
.check .grow { flex: 1; }
.check .rv { width: auto; flex: none; }
.check .bal { flex: none; font-weight: 400; }
.ptq { display: grid; gap: var(--space-1); margin-top: calc(-1 * var(--space-2)); }
.ptq-open { justify-self: start; padding: 0 var(--space-2); font-size: var(--text-sm); color: var(--color-muted-foreground); }
.ptq-in { flex-wrap: wrap; align-items: flex-end; }
.ptq-pt { width: 8em; flex: none; }
.res-head { display: flex; align-items: center; justify-content: space-between; padding: 0 var(--space-1); }
.res-title { font-size: var(--text-lg); color: var(--color-foreground); scroll-margin-top: 72px; scroll-margin-bottom: 160px; }
.res .rar { width: 64px; flex: none; }
.cnt { font-weight: 700; }
.lose { color: var(--color-muted-foreground); }
.share { margin-top: var(--space-1); }
.share .btn { white-space: normal; text-align: center; }
.link { overflow-wrap: anywhere; }
.span2 { grid-column: 1 / -1; }
.void .title { text-decoration: line-through; color: var(--color-muted-foreground); }
</style>
