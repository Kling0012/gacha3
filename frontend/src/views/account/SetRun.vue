<script setup lang="ts">
import { nameKey, sameName } from '../../domain/names.ts'
import { drawLabel as labelFor } from '../../domain/runLabel.ts'
import { useReveal } from '../../composables/reveal.ts'
import { revealTier, revealVars, topSort } from '../../domain/reveal.ts'
import { afterRollError } from '../../domain/rollError.ts'
import { BUSY_TEXT, withBusyRetry } from '../../domain/rollRetry.ts'
import { ApiError } from '../../api/index.ts'
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { buildSetSwitchQuery, parseListenerParam, resolveInitialListener } from '../../domain/runHandoff.ts'
import Icon from '../../components/Icon.vue'
import Rarity from '../../components/Rarity.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type DrawRow, type GachaProgress, type GachaSet, type RollBody, type RollItem, type RollResponse, type Target, type Person } from '../../api/index.ts'
import { costForRolls } from '../../domain/pt.ts'
import { ptToRolls } from '../../domain/ptCalc.ts'
import { itemsFromDetail, resultRows, rollCount } from '../../domain/rollItems.ts'
import ListenerPicker from '../../components/ListenerPicker.vue'
import { shareText } from '../../domain/draw.ts'
import { copyText, toast } from '../../toast.ts'
import { openPreview } from '../../composables/adsHint.ts'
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
const route = useRoute()
const router = useRouter()
const g = ref<GachaSet | null>(null)
const targets = ref<Target[]>([])
// 直前に抽選した（このガチャ、取り消しも印つきで）と、このイベント全体の最近の抽選（参加者の札の並び）
const recent = ref<DrawRow[]>([])
const eventDraws = ref<DrawRow[]>([])
// 右上のガチャの選択: このイベントの有効なガチャ（ProjectSection の入口と同じ条件）
const sets = ref<GachaSet[]>([])
const tagOrder = ref(new Map<number, number>())
const tagList = ref<PrizeTag[]>([])
const loadErr = ref<unknown>(null)

async function loadRecent() {
  try {
    const [here, all] = await Promise.all([api.historyDraws(props.pid, { gacha_set_id: props.sid, include_voided: true, page_size: 5 }), api.historyDraws(props.pid, { page_size: 50 })])
    recent.value = here.items; eventDraws.value = all.items
  } catch { /* 直前の一覧と札の並びが出ないだけ */ }
}

// 引き方: 連数を打つ（pt は連数から記録する、2026-11-21）・コンプ
type Mode = 'count' | 'comp'
const name = ref('')
// 選んだ人: このイベントの参加なら target の id（数）、まだ参加していない人なら `l<人の id>`（D1）
const targetId = ref<number | string | null>(null)
const people = ref<Person[]>([])
const targetsLoaded = ref(false)
const appliedQueryListener = ref<number | null>(null)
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
const pguild = ref<string | null>(null) // このイベントが結果を送るサーバー（2026-11-23 案 A）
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
  g.value = null; loadErr.value = null; shown.value = null; last.value = null; error.value = ''; targetsLoaded.value = false
  try {
    const [s, ts, tags] = await Promise.all([api.getSet(props.pid, props.sid), api.listTargets(props.pid), api.listTags(props.pid, props.sid)])
    api.listPeople().then((ps) => (people.value = ps)).catch(() => (people.value = []))
    api.myProjects().then((ps) => (projectNames.value = new Map(ps.map((p) => [p.id, p.name])))).catch(() => {})
    api.listSets(props.pid).then((ss) => (sets.value = ss.filter((x) => x.id === props.sid || (x.prizes.length && x.status !== 'distributed')))).catch(() => {})
    g.value = s; targets.value = ts; targetsLoaded.value = true; tagList.value = tags; tagOrder.value = new Map(tags.map((t) => [t.id, t.sort_order]))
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
  if (d && 'channel_id' in d && !d.channel_id) { nameError.value = '送り先のチャンネルを選択してください'; return }
  creating.value = true
  try {
    const t = await api.createTarget(props.pid, n, d)
    targets.value = [t, ...targets.value]; targetId.value = t.id; name.value = t.name; dpick.value = null
    toast(t.discord_channel_id ? `${t.name} さんを参加者に追加して、Discord の送り先を設定しました` : `${t.name} さんを参加者に追加しました`)
  } catch (e) { nameError.value = errText(e, '追加できませんでした') } finally { creating.value = false }
}

// まだいない名前（D16）: 主ボタンが「「◯◯」を追加して抽選」。テストモードのときは追加せずにその名前で引く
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
  } catch (e) { error.value = errText(e, '抽選できませんでした') } finally { busy.value = false }
}

async function draw() {
  error.value = ''; nameError.value = ''
  if (!g.value || busy.value || creating.value) return
  if (newName.value) {
    if (!canDrawCount.value) { error.value = '連数を入力してください'; return }
    if (!trial.value) {
      await createListener(newName.value)
      if (!target.value) return
    }
  }
  let t = target.value
  const joining = !t ? person.value : null
  if (!t && !joining && newName.value && trial.value) return void testNew()
  if (!t && !joining) { nameError.value = name.value.trim() ? '参加者を選ぶか、追加してください' : '参加者の名前を入力してください'; return }
  if (!canDraw.value) { error.value = '連数を入力してください'; return }
  // 試しは記録しないので、まだこのイベントにいない人の参加も作らない
  if (joining && trial.value) { error.value = `${joining.name} さんはまだこのイベントにいません。テストモードでは、このイベントの参加者を選んでください`; return }
  busy.value = true
  try {
    if (joining) {
      // その人がこのイベントに初めて出る: 参加の記録だけ作る（人は作らない、D1）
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
    const r = afterRollError(e instanceof ApiError ? e.status : 0, haipos.value, errText(e, '抽選できませんでした'))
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

// 直前に抽選した 1 回を結果の欄に出す（モックの「結果」）。前の回なので NEW は付けない
function showRow(d: DrawRow) {
  const gs = g.value
  if (!gs) return
  const t = targets.value.find((x) => x.id === d.target_id)
  const lose = new Map(gs.prizes.map((p) => [p.id, p.lose_message]))
  const items: RollItem[] = d.items.map((it) => ({ prize_id: it.prize_id, prize_name: it.prize_name ?? '景品', is_lose: it.is_lose, file_id: null,
    lose_message: it.is_lose && it.prize_id != null ? lose.get(it.prize_id) ?? null : null, tag: it.tag ? { id: it.tag.id, name: it.tag.name, color: it.tag.color } : null, count: it.count, pity_count: it.pity_count }))
  const rolls = d.draw_rolls ?? d.rolls
  const res: RollResponse = { target_id: d.target_id, target_name: d.target_name ?? '', gacha_set_id: d.gacha_set_id, gacha_set_name: d.gacha_set_name ?? gs.name, draw_mode: gs.draw_mode,
    total_rolls: rolls, remaining_rolls: null, exhausted: false, items, stock_out_prize_names: [], draw_id: d.draw_ref?.startsWith('d') ? Number(d.draw_ref.slice(1)) : null,
    pt_spent: d.pt, pt_leftover: null, paid_rolls: rolls, haipos_rolls: 0, dl_url: t?.dl_url ?? null, share_url: t?.share_url ?? null, balance_used: d.balance_used }
  still.value = true
  shown.value = { res, trial: false, owned: new Set(items.flatMap((x) => (x.prize_id != null ? [x.prize_id] : []))), at: d.at, comp: false, voided: d.voided }
  void nextTick(() => { resultEl.value?.focus(); if (window.innerWidth < 1024) resultEl.value?.scrollIntoView({ block: 'start' }) })
}
async function copyTargetLink(d: DrawRow) {
  const t = targets.value.find((x) => x.id === d.target_id)
  const url = t?.share_url ?? t?.dl_url
  toast(t && url && (await copyText(url)) ? `${t.name} さんの受け取りリンクをコピーしました` : 'コピーできませんでした')
}
const time = (iso: string) => new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })
// このイベントの人を先に、まだ参加していない人（配信者の他のイベントの人）を後ろに
const pickItems = computed(() => {
  const here = new Set(targets.value.map((t) => t.listener_id).filter((x) => x != null))
  return [...targets.value.map((t) => ({ id: t.id as number | string, name: t.name })),
    ...people.value.filter((p) => !here.has(p.id)).map((p) => ({ id: `l${p.id}`, name: p.name, sub: p.project_ids.map((x) => projectNames.value.get(x)).filter(Boolean).join('・') || 'ほかのイベント' }))]
})
const lineHint = computed(() => [remaining.value != null ? `残り ${num(remaining.value)} 回` : '', pities.value.length ? `次の天井まで: ${pities.value.map((p) => `${p.label} あと ${num(p.left)} ${p.unit}`).join('、')}` : ''].filter(Boolean).join(' · '))
// 名前を打つ前の札（モックの pickerHTML）: 今日このイベントで抽選した人・その前に抽選した人・まだの人の順に 16 人まで
const pickGroups = computed(() => {
  const today = new Date().toDateString()
  const byId = new Map(targets.value.map((t) => [t.id, t]))
  const seen = new Set<number | string>()
  const td: { id: number; name: string }[] = [], rc: { id: number; name: string }[] = []
  for (const d of eventDraws.value) {
    if (td.length + rc.length >= 16) break
    const t = byId.get(d.target_id)
    if (!t || seen.has(t.id)) continue
    seen.add(t.id);
    (new Date(d.at).toDateString() === today ? td : rc).push({ id: t.id, name: t.name })
  }
  const ot = pickItems.value.filter((x) => !seen.has(x.id)).slice(0, Math.max(0, 16 - td.length - rc.length))
  return [{ label: '今日このイベントで抽選した参加者', items: td }, { label: td.length ? 'その前に抽選した参加者' : 'このイベントで最近抽選した参加者', items: rc },
    { label: td.length || rc.length ? 'まだこのイベントで抽選していない参加者' : '参加者', items: ot }]
})
const price = computed(() => (g.value ? [g.value.pt_per_roll ? `1 回 ${num(g.value.pt_per_roll)}pt` : '', ...g.value.bundles.slice(0, 2).map((b) => `${b.rolls}連 ${num(b.pt)}pt`)].filter(Boolean).join(' · ') : ''))
const chosenName = computed(() => target.value?.name ?? person.value?.name ?? '')
const REVEAL = { normal: '標準', rich: '強め', off: 'なし' } as const
function trialOff() { trial.value = false; toast('テストモードを終了しました。次の抽選から記録されます') }
watch(() => route.query.listener, (raw) => {
  const qlid = parseListenerParam(raw)
  if (qlid !== appliedQueryListener.value) appliedQueryListener.value = null
})
watch([() => route.query.listener, targetsLoaded, targets, people], () => {
  const qlid = parseListenerParam(route.query.listener)
  if (qlid == null || !targetsLoaded.value || appliedQueryListener.value === qlid) return
  if (targetId.value != null || name.value.trim() !== '') {
    appliedQueryListener.value = qlid
    return
  }
  const match = resolveInitialListener(qlid, targets.value, people.value)
  if (!match) return
  targetId.value = match.id
  name.value = match.name
  appliedQueryListener.value = qlid
}, { immediate: true })

function pickSet(e: Event) {
  const nextSid = (e.target as HTMLSelectElement).value
  const query = buildSetSwitchQuery(route.query, lid.value, appliedQueryListener.value == null && targetId.value == null && name.value.trim() === '')
  void router.push({ path: `/p/${props.pid}/g/${nextSid}/run`, query })
}
</script>

<template>
  <main id="main" class="page run has-action" tabindex="-1">
    <div v-if="trial && g" class="trial-bar" role="status">
      <strong>テストモード</strong><span class="small grow">抽選しても記録されず、受け取りリンクも作られません。</span>
      <button class="btn" type="button" @click="trialOff">テストモードを終了</button>
    </div>
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish up" :to="`/p/${pid}/g/${sid}`"><Icon name="back" size="sm" />ガチャの中身</RouterLink>
        <h1>ガチャ実行</h1>
      </div>
      <label v-if="sets.length" class="field run-gp">ガチャ
        <select :value="String(sid)" @change="pickSet"><option v-for="s in sets" :key="s.id" :value="String(s.id)">{{ s.name }}</option></select>
      </label>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!g" class="run-stack" aria-busy="true" aria-label="読み込み中"><span class="sk a" /><span class="sk b" /></div>
    <div v-else-if="!g.prizes.length" class="card empty"><Icon name="gift" /><p>景品がありません</p><RouterLink class="btn primary" :to="`/p/${pid}/g/${sid}`">景品を追加</RouterLink></div>
    <div v-else-if="g.status === 'distributed'" class="card empty"><Icon name="box" /><p>このガチャは終了しました</p><RouterLink class="btn" :to="`/p/${pid}/g/${sid}`">ガチャの中身へ</RouterLink></div>

    <div class="run-cols">
    <div class="run-in">
    <p v-if="g && g.prizes.length && g.status !== 'distributed' && pendingCount" class="small muted">
      <RouterLink :to="{ path: `/p/${pid}/g/${sid}`, query: { pending: '1' } }">ファイル未設定の景品が {{ pendingCount }} 個</RouterLink>
    </p>

    <form v-if="g && g.prizes.length && g.status !== 'distributed'" id="draw-form" class="run-stack" novalidate @keydown.capture="keyed" @pointerdown.capture="viaKey = false" @submit.prevent="draw">
      <section class="card" aria-labelledby="who-h">
        <div class="card-h"><h2 id="who-h">抽選する参加者</h2><span v-if="chosenName" class="small muted run-now">{{ chosenName }} さんを選択中</span></div>
        <div class="card-b run-b">
          <ListenerPicker v-model:query="name" v-model:selected="targetId" :items="pickItems" :groups="pickGroups" :busy="creating" :error="nameError" :hint="lineHint" :names="dnames" :names-note="dnote" @create="createListener">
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
        </div>
      </section>

      <section class="card" aria-labelledby="cnt-h">
        <div class="card-h"><h2 id="cnt-h">何連</h2><span v-if="price" class="small muted num">{{ price }}</span></div>
        <div class="card-b run-b">
          <fieldset v-if="g.comp_pt != null" class="seg" aria-label="抽選の方法">
            <label><input v-model="mode" type="radio" value="count" />連数</label>
            <label><input v-model="mode" type="radio" value="comp" />コンプ</label>
          </fieldset>
          <template v-if="mode === 'count'">
            <span class="unit run-count"><input v-model.number="count" class="pt big-in" type="number" inputmode="numeric" min="1" step="1" aria-label="連数" /><span>連</span></span>
            <div class="quick" role="group" aria-label="よく使う連数">
              <button v-for="n in quick" :key="n" class="btn" type="button" :aria-pressed="count === n" @click="count = n">{{ n }}連</button>
            </div>
            <details v-if="g.pt_per_roll" class="card fold">
              <summary>pt から計算する</summary>
              <div class="body">
                <label class="field">持っている pt<span class="unit run-ptin"><input v-model.number="ptIn" type="number" inputmode="numeric" min="0" step="1" aria-describedby="ptc-out" /><span>pt</span></span></label>
                <div id="ptc-out" class="ptc-out" aria-live="polite">
                  <template v-if="ptCalc?.kind === 'ok'">
                    <button class="btn" type="button" @click="count = ptCalc.rolls"><span class="num">{{ ptCalc.rolls }}連にする</span></button>
                    <p class="small muted num">余り {{ num(ptCalc.leftover) }}pt<template v-if="ptCalc.capped"> · 残り {{ num(remaining ?? 0) }} 回まで</template></p>
                  </template>
                  <p v-else-if="ptCalc?.kind === 'short'" class="small muted num">あと {{ num(ptCalc.need) }}pt で 1 連</p>
                  <p v-else class="small muted">pt を入力すると、抽選できる連数を出します。</p>
                </div>
              </div>
            </details>
          </template>
          <label v-if="g.haipos_free_rolls && mode !== 'comp'" class="check"><input v-model="haipos" type="checkbox" /><span class="grow">配ポス特典 +{{ g.haipos_free_rolls }}回</span></label>
          <label v-if="balance >= 1 && !trial && g.pt_per_roll" class="check"><input v-model="useBal" type="checkbox" @change="toggleBal" /><span class="grow">残高から使う</span><span class="num muted">残高 {{ num(balance) }} pt</span></label>
        </div>
      </section>

      <details class="card fold" :open="trial">
        <summary><span class="grow">配信中の設定</span><span class="val">{{ trial ? 'テストモード' : '記録する' }} · 演出 {{ REVEAL[reveal] }}</span></summary>
        <div class="body">
          <div class="run-switch"><input id="trial-sw" v-model="trial" type="checkbox" role="switch" aria-describedby="trial-h" /><label class="run-switch-t" for="trial-sw">テストモード</label><span id="trial-h" class="hint">オンの間は、抽選しても記録されません。配信前の確認に使います。</span></div>
          <label class="field">結果の演出<select v-model="reveal"><option value="normal">標準</option><option value="rich">強め</option><option value="off">なし</option></select></label>
          <WatchShare :pid="pid" />
        </div>
      </details>
    </form>
    </div>

    <div class="run-out">
    <section v-if="g && g.prizes.length && g.status !== 'distributed'" class="card run-res" :class="{ void: shown?.voided }" aria-labelledby="res-h">
      <div class="card-h">
        <h2 id="res-h" ref="resultEl" tabindex="-1">結果</h2>
        <template v-if="shown">
          <span v-if="shown.trial" class="gtag">テスト・記録なし</span>
          <span v-else-if="shown.voided" class="gtag bad">取り消し</span>
          <time v-else class="small muted num" :datetime="shown.at">{{ time(shown.at) }}</time>
        </template>
      </div>
      <div v-if="!shown" class="empty"><Icon name="gift" /><p class="small muted">参加者と連数を選んで抽選すると、ここに結果が表示されます。</p></div>
      <div v-else class="card-b run-b">
        <!-- 渡す物が無かったコンプ（結果 0 個・pt 0・記録なし、#612）は、その旨だけを出す。一覧と共有の操作は出さない（#709） -->
        <template v-if="!shown.res.items.length">
          <p class="run-who"><strong>{{ shown.res.target_name }} さん</strong></p>
          <p class="small">渡せる景品がなかったため、何も渡していません。pt は使っていません。</p>
          <p v-if="shown.res.stock_out_prize_names.length" class="small muted">在庫切れ: {{ shown.res.stock_out_prize_names.join('、') }}</p>
        </template>
        <template v-else>
        <p class="run-who"><strong>{{ shown.res.target_name }} さん</strong><span class="small muted num">{{ rollsOf(shown) }}{{ shown.comp ? '個' : '連' }}<template v-if="shown.res.pt_spent"> · {{ num(shown.res.pt_spent) }}pt</template><template v-if="shown.res.balance_used"> · 残高から {{ num(shown.res.balance_used) }}</template> · 当たり {{ winNames.length }} 件</span></p>
        <ul :key="shown.at" class="list run-list" :class="{ still: still || reveal === 'off', rich: reveal === 'rich' }">
          <li v-for="(x, i) in grouped" :key="x.key" class="item res reveal" :class="[{ lose: x.lose, shine: !x.lose && x.sort === top }, reveal === 'rich' ? `t${revealTier(i, x.sort, x.lose, winSorts)}` : '']" :style="{ ...revealVars(i), '--c': x.tag?.color ?? undefined }">
            <span class="rar-w"><Rarity :name="x.tag?.name" :color="x.tag?.color" /></span>
            <span class="grow"><span class="title" :title="x.name">{{ x.name }}</span><span v-if="x.lose && x.msg" class="sub">{{ x.msg }}</span></span>
            <span v-if="x.pity" class="gtag hot">天井</span>
            <span v-if="x.isNew && !shown.trial" class="gtag info">NEW</span>
            <span class="num cnt">×{{ x.n }}</span>
          </li>
        </ul>
        <p v-if="shown.res.stock_out_prize_names.length" class="small muted">在庫切れ: {{ shown.res.stock_out_prize_names.join('、') }}</p>
        <p v-if="shown.res.pt_leftover" class="small muted num">余り {{ num(shown.res.pt_leftover) }}pt</p>
        <p v-if="shown.res.balance_short" class="small muted num">{{ shortText(shown.res.balance_short) }}</p>
        <p v-if="shown.trial" class="small muted">テスト抽選の結果は記録されず、受け取りページにも表示されません。</p>
        <p v-else-if="shown.voided" class="small muted">この抽選は取り消しました。受け取りページには表示されません。</p>
        <template v-else>
          <div class="run-acts">
            <button class="btn primary" type="button" @click="copyLink"><Icon name="link" size="sm" />受け取りリンクをコピー</button>
            <a v-if="shareOf(shown)" class="btn" :href="shareOf(shown)!" target="_blank" rel="noopener" @click="openPreview(shown.res.dl_url)"><Icon name="eye" size="sm" />受け取りページを表示</a>
          </div>
          <div class="run-acts">
            <button class="btn quiet" type="button" @click="copyShare"><Icon name="copy" size="sm" />X 用にコピー</button>
            <button class="btn quiet" type="button" :disabled="carding" @click="saveCard"><Icon name="image" size="sm" />画像で共有</button>
            <button v-if="features.billing" class="btn quiet" type="button" :disabled="posting" @click="postX">X に投稿</button>
          </div>
        </template>
        </template>
        <ResultFix v-if="!shown.trial && shown.res.draw_id" :key="shown.at" :pid="pid" :draw-ref="`d${shown.res.draw_id}`" :prizes="g.prizes" :items="shown.res.items" :voided="!!shown.voided" :name="shown.res.target_name" @changed="onFixed" />
      </div>
    </section>

    <PityChoices v-if="g && g.pity_rules.some((r) => r.reward.kind === 'choice')" :pid="pid" :sid="sid" :prizes="g.prizes" :targets="targets" :stamp="last" @chosen="loadRecent" />

    <section v-if="g && g.prizes.length && g.status !== 'distributed'" class="card" aria-labelledby="hist-h">
      <div class="card-h"><h2 id="hist-h">直前に抽選した</h2><span class="small muted">受け取りリンクの再送</span></div>
      <ul v-if="recent.length" class="list">
        <li v-for="d in recent" :key="d.key" class="item">
          <span class="grow"><span class="title">{{ d.target_name ?? '' }} さん</span><span class="sub num">{{ d.draw_rolls ?? d.rolls }}連 · {{ time(d.at) }}</span></span>
          <span v-if="d.voided" class="gtag bad">取り消し</span>
          <button v-else class="btn icon" type="button" :aria-label="`${d.target_name ?? ''} さんの受け取りリンクをコピー`" @click="copyTargetLink(d)"><Icon name="link" /></button>
          <button class="btn" type="button" :aria-label="`${d.target_name ?? ''} さんの結果を表示`" @click="showRow(d)">結果</button>
        </li>
      </ul>
      <div v-else class="empty"><Icon name="history" /><p class="small muted">このガチャはまだ抽選されていません。</p></div>
    </section>
    </div>
    </div>

    <div v-if="g && g.prizes.length && g.status !== 'distributed'" class="actionbar" @keydown.capture="keyed" @pointerdown.capture="viaKey = false">
      <div class="inner">
        <p id="conv" class="conv num" aria-live="polite">
          <strong>{{ chosenName ? `${chosenName} さん` : newName ? `${newName} さん` : '抽選する参加者を選択' }}</strong>
          <span class="muted">
            <template v-if="mode === 'comp'">コンプ · 当たり {{ g.prizes.filter((p) => !p.is_lose && p.comp_eligible !== false).length }} 個 · {{ num(g.comp_pt ?? 0) }}pt</template>
            <template v-else-if="count">{{ num(count) }}連<template v-if="cost"> · {{ num(cost) }}pt</template></template>
            <template v-else>連数を入力する</template>
            <template v-if="haipos && mode !== 'comp'"> + 配ポス {{ g.haipos_free_rolls }}回</template>
          </span>
        </p>
        <button class="btn big" :class="trial ? 'trial' : 'primary'" type="submit" form="draw-form" :disabled="busy || creating || !(target || person || newName)" :aria-busy="busy"><span :key="retrying ? 'retry' : busy || creating ? 'busy' : drawLabel" class="morph lbl"><template v-if="retrying">{{ BUSY_TEXT }}…</template><template v-else-if="busy || creating">抽選しています…</template><template v-else-if="newName && !trial">「<span class="q">{{ newName }}</span>」を追加して抽選</template><template v-else><Icon name="play" size="sm" />{{ drawLabel }}</template></span></button>
        <p class="err run-err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
        <p class="sr-only" role="status">{{ retrying ? BUSY_TEXT : '' }}</p>
      </div>
    </div>
  </main>
</template>
