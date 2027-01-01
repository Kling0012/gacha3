<script setup lang="ts">
// 抽選の記録（全部のイベントの履歴・イベントの中の履歴・参加者の詳細の「抽選の記録」で共通）。新しいデザインのモック（members.js の viewHistory・mDrawsHTML、2026-11-28）の形:
// 絞り込みのカード（検索・イベント・参加者・期間・ガチャ・等級・状態・ハズレを除く）、表示の切り替え（抽選単位・景品単位・集計）、日ごとのまとまり、行の受け取りリンク・直す・取り消し。
// event はイベントの API（終了したイベントも開ける。「取り消しだけ」の絞り込みは無い）、all と person は全部のイベントの API（終了したイベントは入らない）
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import Rarity from '../Rarity.vue'
import DrawOpen from './DrawOpen.vue'
import DrawSheet from './DrawSheet.vue'
import { api, type GachaSet, type GlobalDrawRow, type DrawSummary, type HistoryQuery, type PrizeTag } from '../../api/index.ts'
import { allPages, byDay, canSaveDraw, dayLabel, drawsToRows, loadView, rangeStart, rollsText, saveView, type HistoryView } from '../../domain/historyDraws.ts'
import { buildActiveFilterChips, personOptionLabel, type ActiveFilterChip, type FilterRange } from '../../domain/drawLogFilters.ts'
import { downloadText, historyCsv, summarize, toCsv } from '../../domain/summary.ts'
import { copyText, toast } from '../../toast.ts'
import { saveBlob } from '../../domain/receive.ts'
import { useActState } from '../../composables/actState.ts'
import { ApiError } from '../../api/types.ts'
import { byRank, errText, modeLabel, num, timeText } from './util.ts'

const props = defineProps<{ scope: 'all' | 'event' | 'person'; pid?: number; lid?: number; name?: string; events?: { id: number; name: string }[]; links?: Map<number, string | null> }>()
const emit = defineEmits<{ changed: [] }>()
const k = props.scope

// ---- 絞り込み
const q = ref('')
const ev = ref('')
const who = ref('')
const range = ref<FilterRange>('all')
const from = ref('')
const to = ref('')
const setIds = ref<number[]>([])
const tagMin = ref('') // この等級以上（名前。等級はガチャごとなので、各ガチャの同じ名前から数える）
const st = ref<'all' | 'live' | 'voided'>('all')
const noLose = ref(false)
const mode = ref('')
const view = ref<HistoryView>(loadView(localStorage))
const filtersOpen = ref(false)
const panelId = `dl-filters-${k}`
const STATES = [['all', 'すべて'], ['live', '有効だけ'], ['voided', '取り消しだけ']] as const
const states = k === 'event' ? STATES.slice(0, 2) : STATES

// ガチャと等級の選択肢: 絞り込んだイベント（無ければ範囲の全部のイベント）のガチャ
const meta = ref(new Map<number, { sets: GachaSet[]; tags: PrizeTag[] }>())
const scopeIds = computed(() => (k === 'event' ? [props.pid!] : ev.value ? [Number(ev.value)] : (props.events ?? []).map((e) => e.id)))
watch(scopeIds, async (ids) => {
  for (const id of ids.filter((x) => !meta.value.has(x))) {
    // 名前と等級が出ないだけなので、読めなくても一覧は出す
    try { const [sets, tags] = await Promise.all([api.listSets(id), api.listTags(id)]); meta.value = new Map(meta.value).set(id, { sets, tags }) } catch { /* 選択肢が出ないだけ */ }
  }
}, { immediate: true })
const evName = (id: number | null) => (id == null ? '' : props.events?.find((e) => e.id === id)?.name ?? '')
const gachas = computed(() => scopeIds.value.flatMap((id) => (meta.value.get(id)?.sets ?? []).map((s) => ({ id: s.id, name: s.name, event: scopeIds.value.length > 1 ? evName(id) : '' }))))
const sel = computed(() => gachas.value.filter((g) => setIds.value.includes(g.id)))
const gq = ref('')
const gHits = computed(() => { const w = gq.value.trim(); return w ? gachas.value.filter((g) => g.name.includes(w) || g.event.includes(w)) : gachas.value })
const toggleSet = (id: number) => { setIds.value = setIds.value.includes(id) ? setIds.value.filter((x) => x !== id) : [...setIds.value, id] }
const scopeTags = computed(() => scopeIds.value.flatMap((id) => (meta.value.get(id)?.tags ?? []).map((t) => ({ ...t, pid: id }))))
const tagNames = computed(() => [...new Set(byRank(scopeTags.value).map((t) => t.name))])
const tagIds = computed(() => {
  if (tagMin.value === '') return undefined
  const by = new Map<string, PrizeTag[]>()
  for (const t of scopeTags.value) { const key = `${t.pid}:${t.gacha_set_id ?? ''}`; by.set(key, [...(by.get(key) ?? []), t]) }
  const ids: number[] = []
  for (const ts of by.values()) { const min = ts.find((t) => t.name === tagMin.value); if (min) ids.push(...ts.filter((t) => t.sort_order >= min.sort_order).map((t) => t.id)) }
  return ids.length ? ids.join(',') : '0'
})

// 参加者の選択肢: 全部のイベントはアーカイブを含めた名簿の人、イベントの中はそのイベントの参加者
const people = ref<{ id: number; name: string; is_archived?: boolean }[]>([])
onMounted(() => {
  if (k === 'all') api.listPeople(true).then((ps) => (people.value = ps)).catch(() => {})
  else if (k === 'event') api.listTargets(props.pid!, true).then((ts) => (people.value = ts.map((t) => ({ id: t.id, name: t.is_archived ? t.archived_name ?? t.name : t.name, is_archived: t.is_archived })))).catch(() => {})
})

const dayIso = (d: string, plus = 0) => { const x = new Date(`${d}T00:00:00`); x.setDate(x.getDate() + plus); return x.toISOString() }
function query(): HistoryQuery {
  const ids = sel.value.map((g) => g.id)
  return {
    q: q.value.trim() || undefined, gacha_set_ids: ids.length ? ids.join(',') : undefined, tag_ids: tagIds.value, exclude_lose: noLose.value || undefined, draw_mode: mode.value || undefined,
    date_from: range.value === 'custom' ? (from.value ? dayIso(from.value) : undefined) : range.value === 'all' ? undefined : rangeStart(range.value),
    date_to: range.value === 'custom' && to.value ? dayIso(to.value, 1) : undefined,
  }
}
const whoLabel = computed(() => { const p = people.value.find((x) => String(x.id) === who.value); return p ? personOptionLabel(p) : '' })
const activeChips = computed(() => buildActiveFilterChips({
  scope: k,
  view: view.value,
  q: q.value,
  ev: ev.value,
  evLabel: ev.value ? evName(Number(ev.value)) : '',
  who: who.value,
  whoLabel: whoLabel.value,
  mode: mode.value,
  modeLabel: mode.value ? modeLabel(mode.value as GachaSet['draw_mode']) : '',
  range: range.value,
  from: from.value,
  to: to.value,
  selectedSets: sel.value,
  tagMin: tagMin.value,
  st: st.value,
  noLose: noLose.value,
}))
const nOn = computed(() => activeChips.value.length)
function removeChip(c: ActiveFilterChip) {
  switch (c.kind) {
    case 'q': q.value = ''; break
    case 'ev': ev.value = ''; break
    case 'who': who.value = ''; break
    case 'mode': mode.value = ''; break
    case 'range': range.value = 'all'; from.value = ''; to.value = ''; break
    case 'set': if (c.setId != null) toggleSet(c.setId); break
    case 'tagMin': tagMin.value = ''; break
    case 'st': st.value = 'all'; break
    case 'noLose': noLose.value = false; break
  }
}
function clear() { q.value = ''; ev.value = ''; who.value = ''; range.value = 'all'; from.value = ''; to.value = ''; setIds.value = []; tagMin.value = ''; st.value = 'all'; noLose.value = false; mode.value = '' }
function pickRange(v: FilterRange) { range.value = v; from.value = ''; to.value = '' }
function pickDate() { range.value = from.value || to.value ? 'custom' : 'all' }

// ---- 読む
async function fetchPage(page: number, size: number, state = st.value): Promise<{ items: GlobalDrawRow[]; total: number; page: number; pages: number; summary?: DrawSummary }> {
  if (k === 'event') {
    const r = await api.historyDraws(props.pid!, { ...query(), target_id: who.value ? Number(who.value) : undefined, include_voided: state !== 'live', page, page_size: size })
    return { ...r, items: r.items.map((x) => ({ ...x, project_id: props.pid!, project_name: props.name ?? null })) }
  }
  return api.allHistoryDraws({ ...query(), project_id: ev.value ? Number(ev.value) : undefined, listener_id: k === 'person' ? props.lid : who.value ? Number(who.value) : undefined, state, page, page_size: size })
}
const rows = ref<GlobalDrawRow[] | null>(null)
const summary = ref<DrawSummary | null>(null)
const total = ref(0)
const page = ref(1)
const pages = ref(0)
const busy = ref(false)
const err = ref('')
const all = ref<GlobalDrawRow[] | null>(null)
let seq = 0
async function load(more = false) {
  const my = ++seq
  busy.value = true
  try {
    const r = await fetchPage(more ? page.value + 1 : 1, 50)
    if (my !== seq) return
    rows.value = more ? [...(rows.value ?? []), ...r.items] : r.items
    if (!more) opened.value = new Set()
    summary.value = r.summary ?? null; total.value = r.total; page.value = r.page; pages.value = r.pages; err.value = ''
  } catch (e) { if (my === seq) { rows.value ??= []; err.value = errText(e, '抽選の記録を読めませんでした') } } finally { if (my === seq) busy.value = false }
}
async function loadAll() {
  const my = ++seq
  busy.value = true
  try { const r = await allPages((p) => fetchPage(p, 100, 'live')); if (my === seq) { all.value = r; err.value = '' } } catch (e) { if (my === seq) { all.value = []; err.value = errText(e, '集計できませんでした') } } finally { if (my === seq) busy.value = false }
}
const reload = () => (view.value === 'sum' ? loadAll() : load())
let timer: ReturnType<typeof setTimeout> | undefined
watch([q, ev, who, range, from, to, setIds, tagMin, st, noLose, mode], () => { clearTimeout(timer); timer = setTimeout(() => { rows.value = null; all.value = null; void reload() }, 250) })
watch(view, (v) => { saveView(localStorage, v); if (v === 'sum' ? !all.value : !rows.value) void reload() })
watch(() => [props.lid, props.pid], () => { rows.value = null; all.value = null; void reload() }, { immediate: true })

// ---- 一覧
const days = computed(() => byDay(rows.value ?? [], (d) => d.at))
const wins = (d: GlobalDrawRow) => d.items.filter((x) => !x.is_lose).reduce((a, x) => a + x.count, 0)
const daySum = (ds: GlobalDrawRow[]) => { const ok = ds.filter((d) => !d.voided); return `${num(ok.length)} 回 · ${num(ok.reduce((a, d) => a + d.rolls, 0))} 連 · ${num(ok.reduce((a, d) => a + d.pt, 0))}pt` }
const itemSum = (ds: GlobalDrawRow[]) => { const ok = ds.filter((d) => !d.voided).flatMap((d) => d.items); const n = ok.reduce((a, x) => a + x.count, 0); const w = ok.filter((x) => !x.is_lose).reduce((a, x) => a + x.count, 0); return `${num(n)} 個 · 当たり ${num(w)} · ハズレ ${num(n - w)}` }
const showEv = computed(() => k !== 'event' && !ev.value)
const head = computed(() => {
  const pre = k === 'event' ? '' : ev.value ? `${evName(Number(ev.value))} · ` : ''
  if (!summary.value) return `${pre}${num(total.value)} 回の抽選`
  return `${pre}${st.value === 'all' ? '取り消しを含めて ' : ''}${num(summary.value.draw_count)} 回の抽選 · ${num(summary.value.roll_count)} 連 · ${num(summary.value.pt_total)}pt`
})
const opened = ref(new Set<string>())
function toggleOpen(key: string) { const s = new Set(opened.value); if (s.has(key)) s.delete(key); else s.add(key); opened.value = s }
const rkey = (d: GlobalDrawRow) => `${d.project_id}-${d.key}`

// 受け取りリンク: 参加者の詳細は親から、ほかはそのイベントの参加者を 1 回だけ読む
const linkCache = new Map<number, Promise<Map<number, string | null>>>()
async function linkOf(d: GlobalDrawRow) {
  if (props.links?.has(d.target_id)) return props.links.get(d.target_id) ?? null
  if (d.project_id == null) return null
  let p = linkCache.get(d.project_id)
  if (!p) { p = api.listTargets(d.project_id, true).then((ts) => new Map(ts.map((t) => [t.id, t.share_url ?? t.dl_url]))); linkCache.set(d.project_id, p); p.catch(() => linkCache.delete(d.project_id!)) }
  return (await p).get(d.target_id) ?? null
}
async function copyLink(d: GlobalDrawRow) {
  try { const u = await linkOf(d); toast(u && (await copyText(u)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした') } catch (e) { toast(errText(e, 'コピーできませんでした')) }
}

// 直す（DrawSheet）と取り消し。取り消しは「戻す」つきのお知らせで元に戻せる
const sheet = ref<InstanceType<typeof DrawSheet>>()
const sheetPid = ref(props.pid ?? 0)
async function openSheet(pid: number, ref_: string) { sheetPid.value = pid; await nextTick(); void sheet.value?.open(ref_) }
const listEl = ref<HTMLElement>()
function changed() { void reload(); emit('changed') }
async function voidDraw(d: GlobalDrawRow) {
  const pid = d.project_id, r = d.draw_ref
  if (pid == null || !r) return
  try {
    await api.editDraw(pid, r, 'void'); listEl.value?.focus(); changed()
    toast('取り消しました', { label: '戻す', run: () => void api.editDraw(pid, r, 'restore').then(() => { changed(); toast('戻しました') }).catch((e) => toast(errText(e, '戻せませんでした'))) })
  } catch (e) { toast(errText(e, '取り消せませんでした')) }
}

// まとめて保存（#387）: この行の 1 回の引きでこの人が受け取る景品を ZIP で出す。取り消した回・ハズレだけの回には出さない
const { st: zipState, act: zipAct } = useActState()
const canZip = (d: GlobalDrawRow) => canSaveDraw(d) && (d.project_id ?? props.pid) != null
async function saveZip(d: GlobalDrawRow) {
  const note = toast('保存中…')
  try { await zipAct(`zip-${rkey(d)}`, async () => saveBlob(await api.memberZip(d.project_id ?? props.pid!, d.target_id, { draw: d.key }))); note.update('保存しました') }
  catch (e) { note.update(e instanceof ApiError && e.status === 404 ? '保存する景品がありません' : errText(e, '保存できませんでした')) }
}

// ---- 集計（取り消した抽選は数えない）
const sumRows = computed(() => drawsToRows(all.value ?? [], timeText))
const rank = computed(() => { const m = new Map<string, { o: number; c: string | null }>(); for (const d of all.value ?? []) for (const it of d.items) if (it.tag) m.set(it.tag.name, { o: Math.max(it.tag.sort_order, m.get(it.tag.name)?.o ?? -1), c: it.tag.color }); return m })
const sum = computed(() => summarize(sumRows.value, (t) => (t ? rank.value.get(t)?.o ?? -1 : -1)))
const nDraws = computed(() => (all.value ?? []).length)
const csvName = computed(() => props.name ?? (k === 'all' ? '履歴' : '抽選の記録'))
const csv = (kind: 'listener' | 'rows') => downloadText(`${csvName.value}-${kind === 'listener' ? '参加者別' : '明細'}.csv`, kind === 'listener' ? toCsv(sumRows.value, (t) => (t ? rank.value.get(t)?.o ?? -1 : -1)) : historyCsv(sumRows.value))
</script>

<template>
  <div class="pe-stack-md">
    <section class="card pe-filter pe-filter-compact" role="search" :aria-label="k === 'person' ? '抽選の記録を絞り込む' : k === 'event' ? 'このイベントの中で絞り込む' : 'すべてのイベントで絞り込む'">
      <div class="pe-q-row pe-ftop">
        <label class="field pe-q"><span class="sr-only">検索</span><input v-model="q" type="search" autocomplete="off" enterkeyhint="search" :placeholder="k === 'person' ? '景品・ガチャの名前' : '景品・参加者・ガチャの名前'" /></label>
        <button class="btn pe-ftoggle" type="button" :aria-expanded="filtersOpen" :aria-controls="panelId" @click="filtersOpen = !filtersOpen">
          <Icon name="sliders" size="sm" />
          <span>絞り込み<template v-if="nOn"> (<span class="num">{{ num(nOn) }}</span>)</template></span>
          <Icon name="chevron" size="sm" class="pe-chev" />
        </button>
        <button v-if="nOn" class="btn quiet pe-fclear" type="button" @click="clear">すべて外す</button>
      </div>
      <div v-if="activeChips.length" class="pe-achips" role="group" aria-label="適用中の絞り込み">
        <button v-for="c in activeChips" :key="c.key" class="pe-achip" type="button" :aria-label="`${c.label} を外す`" @click="removeChip(c)">
          <span class="pe-cut">{{ c.label }}</span>
          <Icon name="x" size="sm" />
        </button>
      </div>
      <div v-show="filtersOpen" :id="panelId" class="pe-fpanel">
        <div v-if="k !== 'event'" class="pe-event-row">
          <label class="field">イベント<select v-model="ev"><option value="">すべてのイベント</option><option v-for="e in events ?? []" :key="e.id" :value="String(e.id)">{{ e.name }}</option></select></label>
        </div>
        <label v-if="k !== 'person'" class="field">参加者<select v-model="who"><option value="">{{ k === 'event' ? 'このイベントの全員' : 'すべての参加者' }}</option><option v-for="p in people" :key="p.id" :value="String(p.id)">{{ personOptionLabel(p) }}</option></select></label>
        <label v-if="k === 'event'" class="field">引き方<select v-model="mode"><option value="">すべて</option><option v-for="m in (['repeatable', 'exhaustible_target', 'exhaustible_set'] as const)" :key="m" :value="m">{{ modeLabel(m) }}</option></select></label>
        <span class="pe-brk" aria-hidden="true" />
        <fieldset class="pe-fit"><legend>期間</legend>
          <div class="pe-tabs"><button v-for="[v, l] in ([['all', 'すべて'], ['today', '今日'], ['7', '7 日'], ['30', '30 日']] as const)" :key="v" class="fchip" type="button" :aria-pressed="range === v" @click="pickRange(v)">{{ l }}</button></div>
        </fieldset>
        <div class="pe-dates">
          <label class="field">いつから<input v-model="from" type="date" @change="pickDate" /></label>
          <label class="field">いつまで<input v-model="to" type="date" @change="pickDate" /></label>
        </div>
        <div v-if="gachas.length" class="pe-wide">
          <p class="pe-lbl">ガチャ<span v-if="sel.length" class="num"> · {{ num(sel.length) }} 個を選択中</span></p>
          <div class="pe-chips">
            <button v-for="g in sel.slice(0, 5)" :key="g.id" class="fchip" type="button" aria-pressed="true" :aria-label="`${g.name} を外す`" @click="toggleSet(g.id)"><span class="pe-cut">{{ g.name }}</span><Icon name="x" size="sm" /></button>
            <span v-if="sel.length > 5" class="small muted num">ほか {{ num(sel.length - 5) }} 個</span>
            <details class="pe-pick">
              <summary class="btn">{{ sel.length ? 'ガチャを選び直す' : 'ガチャを選ぶ' }}<Icon name="chevron" size="sm" class="pe-chev" /></summary>
              <div class="pe-menu">
                <input v-if="gachas.length > 8" v-model="gq" type="search" autocomplete="off" aria-label="ガチャを検索" :placeholder="scopeIds.length > 1 ? 'ガチャ名・イベント名で検索' : 'ガチャ名で検索'" />
                <div class="pe-opts">
                  <label v-for="g in gHits" :key="g.id" class="pe-opt"><input type="checkbox" :checked="setIds.includes(g.id)" @change="toggleSet(g.id)" /><span class="pe-main"><span class="pe-title">{{ g.name }}</span><span v-if="g.event" class="pe-sub">{{ g.event }}</span></span></label>
                  <p v-if="!gHits.length" class="small muted">「{{ gq.trim() }}」に合うガチャはありません</p>
                </div>
                <button class="btn quiet" type="button" :disabled="!sel.length" @click="setIds = []"><Icon name="x" size="sm" />選択をすべて外す</button>
              </div>
            </details>
          </div>
        </div>
        <label v-if="tagNames.length" class="field">等級<select v-model="tagMin"><option value="">すべての等級</option><option v-for="n in tagNames" :key="n" :value="n">{{ n }} 以上</option></select></label>
        <fieldset class="pe-fit"><legend>状態<span v-if="view === 'sum'" class="small muted"> · 集計は有効のみ</span></legend>
          <div class="pe-tabs"><button v-for="[v, l] in states" :key="v" class="fchip" type="button" :disabled="view === 'sum'" :aria-pressed="view === 'sum' ? v === 'live' : st === v" @click="st = v">{{ l }}</button></div>
          <p v-if="view === 'sum'" class="pe-state-note">集計では取り消した抽選は数えません。</p>
        </fieldset>
        <label class="pe-check"><input v-model="noLose" type="checkbox" />ハズレを除く</label>
      </div>
    </section>

    <section ref="listEl" class="card" aria-label="抽選の一覧" tabindex="-1" :aria-busy="busy">
      <div class="card-h pe-bar" :class="{ 'pe-bar-sub': view !== 'sum' && rows && rows.length }">
        <div class="pe-tabs" role="group" aria-label="まとめ方">
          <button v-for="[v, l, ic] in ([['draws', '抽選単位', 'history'], ['list', '景品単位', 'gift'], ['sum', '集計', 'chart']] as const)" :key="v" class="fchip" type="button" :aria-pressed="view === v" @click="view = v"><Icon :name="ic" size="sm" />{{ l }}</button>
        </div>
      </div>
      <p v-if="err" class="card-b err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>

      <template v-else-if="view !== 'sum'">
        <ul v-if="rows == null" class="pe-rows" aria-hidden="true"><li v-for="i in 3" :key="i"><span class="pe-sk pe-w60" /></li></ul>
        <div v-else-if="!rows.length" class="pe-empty"><Icon name="history" /><p class="small muted">{{ nOn ? 'この絞り込みに当てはまる抽選はありません。' : k === 'event' ? 'このイベントではまだ抽選していません。' : 'まだ抽選していません。' }}</p>
          <button v-if="nOn" class="btn" type="button" @click="clear">絞り込みを外す</button></div>
        <template v-else>
          <p class="pe-subhead num">{{ head }}</p>
          <ul class="pe-rows">
            <template v-for="g in days" :key="g.key">
              <li class="pe-grp"><span class="grow">{{ dayLabel(g.at) }}</span><span class="small muted num">{{ view === 'list' ? itemSum(g.rows) : daySum(g.rows) }}</span></li>
              <template v-if="view === 'draws'">
                <li v-for="d in g.rows" :key="rkey(d)" class="pe-rowbtn pe-wrap pe-dlrow" :class="{ 'pe-void': d.voided }">
                  <button class="pe-link" type="button" :aria-expanded="opened.has(rkey(d))" :aria-controls="`dl-${rkey(d)}`" @click="toggleOpen(rkey(d))">
                    <span class="pe-main"><span class="pe-title">{{ k === 'person' ? d.gacha_set_name : `${d.target_name ?? '—'} さん` }}</span>
                      <span class="pe-sub num"><template v-if="showEv">{{ d.project_name }} · </template><template v-if="k !== 'person'">{{ d.gacha_set_name }} · </template>{{ rollsText(d) }} · 当たり {{ num(wins(d)) }} · <time :datetime="d.at">{{ timeText(d.at) }}</time></span></span>
                    <span v-if="d.voided" class="pe-tag bad">取り消し</span>
                    <span v-else-if="d.pt" class="pe-end small num">{{ num(d.pt) }}pt</span>
                    <span v-if="d.target_archived" class="pe-tag">アーカイブ</span>
                    <Icon name="chevron" size="sm" class="pe-chev" />
                  </button>
                  <span class="pe-ops">
                    <button v-if="!d.voided" class="btn icon quiet" type="button" :aria-label="`${d.target_name ?? ''} さんの受け取りリンクをコピー`" @click="copyLink(d)"><Icon name="link" /></button>
                    <button v-if="d.draw_ref && d.project_id != null" class="btn icon quiet" type="button" :aria-label="`${timeText(d.at)} の抽選を直す`" @click="openSheet(d.project_id, d.draw_ref)"><Icon name="edit" size="sm" /></button>
                    <button v-if="canZip(d)" class="btn icon quiet" type="button" :disabled="zipState[`zip-${rkey(d)}`] === 'busy'" :aria-label="`${d.target_name ?? ''} さんの景品をまとめて保存`" title="まとめて保存" @click="saveZip(d)"><Icon name="download" /></button>
                    <button v-if="!d.voided && d.draw_ref" class="btn icon quiet" type="button" :aria-label="`${timeText(d.at)} の抽選を取り消す`" @click="voidDraw(d)"><Icon name="x" /></button>
                  </span>
                  <div v-if="opened.has(rkey(d)) && d.project_id != null" :id="`dl-${rkey(d)}`" class="pe-open"><DrawOpen :pid="d.project_id" :row="d" :query="query()" @edit="openSheet(d.project_id, $event)" /></div>
                </li>
              </template>
              <template v-else>
                <template v-for="d in g.rows" :key="rkey(d)">
                  <li v-for="it in d.items" :key="`${rkey(d)}-${it.prize_id ?? it.prize_name}`" :class="{ 'pe-void': d.voided }">
                    <Rarity box :name="it.tag?.name" :color="it.tag?.color" :lose="it.is_lose" />
                    <span class="pe-main"><span class="pe-title">{{ it.prize_name }}</span>
                      <span class="pe-sub num"><template v-if="showEv">{{ d.project_name }} · </template>{{ d.gacha_set_name }}<template v-if="k !== 'person'"> · {{ d.target_name }} さん</template> · {{ rollsText(d) }} · <time :datetime="d.at">{{ timeText(d.at) }}</time></span></span>
                    <span v-if="it.pity_count" class="pe-tag hot">天井</span>
                    <span v-if="d.voided" class="pe-tag bad">取り消し</span>
                    <span class="pe-cnt num">×{{ num(it.count) }}</span>
                  </li>
                </template>
              </template>
            </template>
          </ul>
          <div v-if="page < pages" class="pe-more"><span class="small muted num" role="status">{{ num(rows.length) }} / {{ num(total) }} 回</span><button class="btn" type="button" :disabled="busy" @click="load(true)">さらに表示</button></div>
        </template>
      </template>

      <template v-else>
        <div v-if="st === 'voided'" class="pe-sum-notice" role="status">
          <Icon name="alert" size="sm" />
          <span class="grow">集計と CSV は有効な抽選のみを対象にします。状態「取り消しだけ」は反映されません。</span>
          <button class="linkish" type="button" @click="view = 'draws'">抽選単位に戻る</button>
        </div>
        <ul v-if="all == null" class="pe-rows" aria-hidden="true"><li v-for="i in 3" :key="i"><span class="pe-sk pe-w60" /></li></ul>
        <div v-else-if="!sumRows.length" class="pe-empty"><Icon name="chart" /><p class="small muted">数えられる景品がありません。取り消した抽選は数えません。</p>
          <button v-if="nOn" class="btn" type="button" @click="clear">絞り込みを外す</button></div>
        <div v-else class="card-b pe-stack-md">
          <div class="pe-stats three">
            <div class="card pe-stat"><span class="pe-stat-l">抽選</span><span class="pe-stat-n">{{ num(nDraws) }}<small>回</small></span><span class="pe-stat-sub num">{{ num(sum.rolls) }} 連</span></div>
            <div class="card pe-stat"><span class="pe-stat-l">当たり</span><span class="pe-stat-n">{{ num(sum.wins) }}</span></div>
            <div class="card pe-stat"><span class="pe-stat-l">ハズレ</span><span class="pe-stat-n">{{ num(sum.loses) }}</span></div>
          </div>
          <div class="pe-act">
            <button v-if="k !== 'person'" class="btn" type="button" @click="csv('listener')"><Icon name="download" size="sm" />参加者別 CSV</button>
            <button class="btn" type="button" @click="csv('rows')"><Icon name="download" size="sm" />明細 CSV</button>
          </div>
          <section :aria-labelledby="`sz-${k}`">
            <h2 :id="`sz-${k}`" class="pe-h3">景品別 <span class="small muted num">{{ num(sum.prizes.length) }} 種類</span></h2>
            <ul class="pe-rows pe-box">
              <li v-for="p in sum.prizes" :key="`${p.tag}:${p.prize}`">
                <Rarity box :name="p.tag" :color="p.tag ? rank.get(p.tag)?.c : null" />
                <span class="pe-main"><span class="pe-title">{{ p.prize }}</span><span v-if="k !== 'person'" class="pe-sub num">{{ num(p.winners) }} 人</span></span>
                <span class="pe-cnt num">×{{ num(p.total) }}</span>
              </li>
            </ul>
          </section>
          <section v-if="k !== 'person'" :aria-labelledby="`sp-${k}`">
            <h2 :id="`sp-${k}`" class="pe-h3">参加者別 <span class="small muted num">{{ num(sum.listeners.length) }} 人</span></h2>
            <ul class="pe-rows pe-box">
              <li v-for="l in sum.listeners" :key="l.listener">
                <span class="pe-main"><span class="pe-title">{{ l.listener }} さん</span><span class="pe-sub">{{ l.items.map((it) => `${it.prize}×${it.n}`).join('、') }}</span></span>
                <span class="pe-end small num">{{ num(l.total) }} 個</span>
              </li>
            </ul>
          </section>
          <p class="hint">集計と CSV には、今の絞り込みに当てはまる有効な抽選だけが入ります。取り消した抽選は数えません。</p>
        </div>
      </template>
    </section>
    <DrawSheet :key="sheetPid" ref="sheet" :pid="sheetPid" @changed="changed" />
  </div>
</template>

<style scoped>
/* 320px 幅でも 2 つの日付の欄が縮んで収まるように（#319） */
.pe-dates { display: flex; flex: 1 1 280px; max-width: 420px; gap: var(--space-2); min-width: 0; }
.pe-dates .field { flex: 1 1 0; min-width: 0; }
.pe-dates input { flex: 1 1 0; min-width: 0; }
</style>
