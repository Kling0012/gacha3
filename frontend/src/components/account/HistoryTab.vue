<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useWide } from '../../composables/wide.ts'
import Icon from '../Icon.vue'
import Rarity from '../Rarity.vue'
import DrawSheet from './DrawSheet.vue'
import DrawOpen from './DrawOpen.vue'
import { loadView, rollsText, saveView, type HistoryView } from '../../domain/historyDraws.ts'
import { api, type DrawRow, type GachaSet, type HistoryItem, type HistoryQuery, type PrizeTag } from '../../api/index.ts'
import { downloadText, historyCsv, summarize, toCsv, type Row } from '../../domain/summary.ts'
import { toast } from '../../toast.ts'
import { byRank, errText, num, timeText } from './util.ts'
import { drawHeads } from '../../domain/ptEntries.ts'

const props = defineProps<{ pid: number; projectName: string }>()
const sets = ref<GachaSet[]>([])
const tags = ref<PrizeTag[]>([])
// 絞り込み（今の本番と同じ項目、畳まずに上に並べる。設計案 見本 2d・P5、D13）
const wide = useWide()
const setIds = ref<number[]>([])
const tagMin = ref('') // このレアリティ以上（名前。レアリティはガチャごとなので、各ガチャの同じ名前から数える）
const word = ref('')
const mode = ref('')
const from = ref('')
const to = ref('')
const noLose = ref(false)
const who = ref('')
// 見せ方（#274）: 既定は 1 回の引き 1 行。選んだ物は覚える
const view = ref<HistoryView>(loadView(localStorage))
const drawRows = ref<DrawRow[] | null>(null)
const dTotal = ref(0)
const dPage = ref(1)
const dPages = ref(0)
const opened = ref(new Set<string>())
const items = ref<HistoryItem[] | null>(null)
const total = ref(0)
const page = ref(1)
const pages = ref(0)
const busy = ref(false)
const all = ref<HistoryItem[] | null>(null)
const sheet = ref<InstanceType<typeof DrawSheet>>()

onMounted(async () => {
  try { [sets.value, tags.value] = await Promise.all([api.listSets(props.pid), api.listTags(props.pid)]) } catch { /* 名前とレアリティが出ないだけ */ }
})
const tagOfPrize = computed(() => {
  const byId = new Map(tags.value.map((t) => [t.id, t]))
  const m = new Map<number, PrizeTag>()
  for (const s of sets.value) for (const p of s.prizes) { const t = p.tag_id ? byId.get(p.tag_id) : undefined; if (t) m.set(p.id, t) }
  return m
})
const tagRank = (name: string | null) => tags.value.find((t) => t.name === name)?.sort_order ?? -1
const tagOf = (h: HistoryItem) => (h.prize_id && !h.is_lose ? tagOfPrize.value.get(h.prize_id) : undefined)

const sortedTags = computed(() => byRank(tags.value))
const tagNames = computed(() => [...new Set(sortedTags.value.map((t) => t.name))])
const tagIds = computed(() => {
  if (tagMin.value === '') return undefined
  const bySet = new Map<number | null, PrizeTag[]>()
  for (const t of tags.value) bySet.set(t.gacha_set_id ?? null, [...(bySet.get(t.gacha_set_id ?? null) ?? []), t])
  const ids: number[] = []
  for (const ts of bySet.values()) {
    const min = ts.find((t) => t.name === tagMin.value)
    if (min) ids.push(...ts.filter((t) => t.sort_order >= min.sort_order).map((t) => t.id))
  }
  return ids.length ? ids.join(',') : '0'
})
const day = (d: string, plus = 0) => { const x = new Date(`${d}T00:00:00`); x.setDate(x.getDate() + plus); return x.toISOString() }
const query = (): HistoryQuery => ({
  gacha_set_ids: setIds.value.length ? setIds.value.join(',') : undefined, tag_ids: tagIds.value, q: word.value.trim() || undefined,
  draw_mode: mode.value || undefined, date_from: from.value ? day(from.value) : undefined, date_to: to.value ? day(to.value, 1) : undefined,
  exclude_lose: noLose.value || undefined, target_name: who.value.trim() || undefined,
})
const filtered = computed(() => !!(setIds.value.length || tagMin.value !== '' || word.value.trim() || mode.value || from.value || to.value || noLose.value || who.value.trim()))
function clearAll() { setIds.value = []; tagMin.value = ''; word.value = ''; mode.value = ''; from.value = ''; to.value = ''; noLose.value = false; who.value = '' }
function toggleSet(id: number) { setIds.value = setIds.value.includes(id) ? setIds.value.filter((x) => x !== id) : [...setIds.value, id] }
async function load(more = false) {
  busy.value = true
  try {
    // 一覧は取り消した回も印つきで出す（直す・戻すため）。集計と CSV は出さない側
    const r = await api.history(props.pid, { ...query(), include_voided: true, page: more ? page.value + 1 : 1, page_size: 50 })
    items.value = more ? [...(items.value ?? []), ...r.items] : r.items
    total.value = r.total; page.value = r.page; pages.value = r.pages
  } catch (e) { toast(errText(e, '履歴を読めませんでした')); items.value ??= [] } finally { busy.value = false }
}
async function loadDraws(more = false) {
  busy.value = true
  try {
    const r = await api.historyDraws(props.pid, { ...query(), include_voided: true, page: more ? dPage.value + 1 : 1, page_size: 50 })
    drawRows.value = more ? [...(drawRows.value ?? []), ...r.items] : r.items
    if (!more) opened.value = new Set()
    dTotal.value = r.total; dPage.value = r.page; dPages.value = r.pages
  } catch (e) { toast(errText(e, '履歴を読めませんでした')); drawRows.value ??= [] } finally { busy.value = false }
}
function toggleOpen(k: string) { const s = new Set(opened.value); if (s.has(k)) s.delete(k); else s.add(k); opened.value = s }
const reload = () => (view.value === 'sum' ? loadAll() : view.value === 'list' ? load() : loadDraws())
async function loadAll() {
  busy.value = true
  try {
    const out: HistoryItem[] = []
    for (let p = 1; ; p++) { const r = await api.history(props.pid, { ...query(), page: p, page_size: 200 }); out.push(...r.items); if (p >= r.pages) break }
    all.value = out
  } catch (e) { toast(errText(e, '集計できませんでした')) } finally { busy.value = false }
}
let timer: ReturnType<typeof setTimeout> | undefined
watch([setIds, tagMin, word, mode, from, to, noLose, who], () => { clearTimeout(timer); timer = setTimeout(() => { all.value = null; items.value = null; drawRows.value = null; void reload() }, 300) })
watch(view, (v) => { saveView(localStorage, v); if (v === 'sum' && !all.value) void loadAll(); if (v === 'list' && !items.value) void load(); if (v === 'draws' && !drawRows.value) void loadDraws() })
onMounted(() => reload())
function edited() { all.value = null; items.value = null; drawRows.value = null; void reload() }

// 値段のある回の頭に 1 行の見出し（メンバー・ガチャ・何連・pt・残高から消費した分、A-3）
const heads = computed(() => drawHeads(items.value ?? []))
const rows = computed<Row[]>(() => (all.value ?? []).map((h) => ({ at: timeText(h.rolled_at), listener: h.target_name ?? '', gacha: h.gacha_set_name ?? '', prize: h.prize_name ?? '', tag: tagOf(h)?.name ?? null, is_lose: h.is_lose, is_pity: h.is_pity })))
const sum = computed(() => summarize(rows.value, tagRank))
const colorOf = (name: string | null) => tags.value.find((t) => t.name === name)?.color ?? null
const csv = (kind: 'listener' | 'rows') => downloadText(`${props.projectName}-${kind === 'listener' ? '参加者別' : '明細'}.csv`, kind === 'listener' ? toCsv(rows.value, tagRank) : historyCsv(rows.value))
</script>

<template>
  <section class="section" aria-labelledby="hs-h">
    <h2 id="hs-h" class="sr-only">履歴</h2>
    <div class="tools stacked" role="search" aria-label="履歴の絞り込み">
      <label class="field q">検索<input v-model="word" type="search" placeholder="景品・参加者・ガチャの名前" autocomplete="off" enterkeyhint="search" /></label>
      <fieldset v-if="sets.length > 1" class="chips"><legend class="small muted">ガチャ</legend>
        <label v-for="s in sets" :key="s.id" class="fchip"><input type="checkbox" :checked="setIds.includes(s.id)" @change="toggleSet(s.id)" />{{ s.name }}</label>
      </fieldset>
      <div class="row sorts">
        <fieldset class="field period"><legend>期間</legend>
          <span class="dates"><input v-model="from" type="date" aria-label="開始日" /><span aria-hidden="true">〜</span><input v-model="to" type="date" aria-label="終了日" /></span>
        </fieldset>
<<<<<<< HEAD
        <label v-if="tags.length" class="field">レアリティ<select v-model="tagMin"><option value="">全部</option><option v-for="n in tagNames" :key="n" :value="n">{{ n }} 以上</option></select></label>
        <label class="field">引き方<select v-model="mode"><option value="">全部</option><option value="repeatable">重複あり</option><option value="exhaustible_target">1 人ごとに引切</option><option value="exhaustible_set">全体で引切</option></select></label>
        <label class="field">メンバー<input v-model="who" type="search" autocomplete="off" /></label>
=======
        <label v-if="tags.length" class="field">レアリティ<select v-model="tagMin"><option value="">すべて</option><option v-for="t in sortedTags" :key="t.id" :value="t.id">{{ t.name }} 以上</option></select></label>
        <label class="field">引き方<select v-model="mode"><option value="">すべて</option><option value="repeatable">重複あり</option><option value="exhaustible_target">1 人ごとに引切</option><option value="exhaustible_set">全体で引切</option></select></label>
        <label class="field">参加者<input v-model="who" type="search" autocomplete="off" /></label>
>>>>>>> d9e0f1a (画面の文と見せ方をそろえる: 見出しの帯の形・主な操作の位置・PC の左端と幅・節の見出しを統一し、ダッシュボードに「対応が必要」を出す。文は短く改まった語に)
      </div>
      <div class="row">
        <label class="check"><input v-model="noLose" type="checkbox" />ハズレを除く</label>
        <button v-if="filtered" class="btn quiet" type="button" @click="clearAll">絞り込みを解除</button>
      </div>
    </div>
    <fieldset class="seg" aria-label="見方">
      <label><input v-model="view" type="radio" name="hs-view" value="draws" />引いた回</label>
      <label><input v-model="view" type="radio" name="hs-view" value="list" />1 連ずつ</label>
      <label><input v-model="view" type="radio" name="hs-view" value="sum" />集計</label>
    </fieldset>

    <div v-if="view === 'draws'" class="stack inner" :aria-busy="busy">
      <ul v-if="drawRows == null" class="list" aria-hidden="true"><li v-for="i in 4" :key="i" class="item"><span class="sk" /></li></ul>
      <template v-else-if="drawRows.length">
        <p class="small muted num">{{ num(dTotal) }} 回</p>
        <div v-if="wide" class="tablewrap">
          <table class="tbl dtbl">
            <caption class="sr-only">引いた回</caption>
            <thead><tr><th scope="col">日時</th><th scope="col">参加者</th><th scope="col">ガチャ</th><th scope="col" class="r">連数</th><th scope="col" class="r">pt</th><th scope="col"><span class="sr-only">印</span></th></tr></thead>
            <tbody>
              <template v-for="d in drawRows" :key="d.key">
              <tr :class="{ void: d.voided, on: opened.has(d.key) }">
                <td class="num"><button class="dtog" type="button" :aria-expanded="opened.has(d.key)" :aria-controls="`dr-${d.key}`" @click="toggleOpen(d.key)"><Icon name="chevron" size="sm" class="chev" /><time :datetime="d.at">{{ timeText(d.at) }}</time></button></td>
                <td class="cut" :title="d.target_name ?? undefined">{{ d.target_name }}<span v-if="d.target_archived" class="badge arc">アーカイブ</span></td>
                <td class="cut" :title="d.gacha_set_name ?? undefined">{{ d.gacha_set_name }}</td>
                <td class="r num">{{ rollsText(d) }}</td>
                <td class="r num">{{ d.pt ? num(d.pt) : '' }}<span v-if="d.balance_used" class="muted"> · 残高から {{ num(d.balance_used) }}</span></td>
                <td class="marks"><span v-if="d.voided" class="badge">取り消し</span></td>
              </tr>
              <tr v-if="opened.has(d.key)" :id="`dr-${d.key}`" class="dopen-row"><td colspan="6"><DrawOpen :pid="pid" :row="d" :query="query()" @edit="sheet?.open($event)" /></td></tr>
              </template>
            </tbody>
          </table>
        </div>
        <ul v-else class="list">
          <li v-for="d in drawRows" :key="d.key" class="dli" :class="{ void: d.voided }">
            <button class="item dbtn" type="button" :aria-expanded="opened.has(d.key)" :aria-controls="`dr-${d.key}`" @click="toggleOpen(d.key)">
              <span class="grow"><span class="title">{{ d.target_name }}<span v-if="d.target_archived" class="badge arc">アーカイブ</span></span>
                <span class="sub num"><time :datetime="d.at">{{ timeText(d.at) }}</time> · {{ d.gacha_set_name }} · {{ rollsText(d) }}<template v-if="d.pt"> · {{ num(d.pt) }} pt</template></span></span>
              <span v-if="d.voided" class="badge">取り消し</span>
              <Icon name="chevron" size="sm" class="chev" />
            </button>
            <div v-if="opened.has(d.key)" :id="`dr-${d.key}`" class="dli-in"><DrawOpen :pid="pid" :row="d" :query="query()" @edit="sheet?.open($event)" /></div>
          </li>
        </ul>
        <button v-if="dPage < dPages" class="btn block" type="button" :disabled="busy" @click="loadDraws(true)">もっと見る</button>
      </template>
      <div v-else class="empty"><Icon name="history" /><p>履歴なし</p></div>
    </div>

    <div v-else-if="view === 'list'" class="stack inner" :aria-busy="busy">
      <ul v-if="items == null" class="list" aria-hidden="true"><li v-for="i in 4" :key="i" class="item"><span class="sk" /></li></ul>
      <template v-else-if="items.length">
        <p class="small muted num">{{ num(total) }} 件</p>
        <div v-if="wide" class="tablewrap">
          <table class="tbl">
            <caption class="sr-only">履歴</caption>
            <thead><tr><th scope="col">日時</th><th scope="col">参加者</th><th scope="col">ガチャ</th><th scope="col">レアリティ</th><th scope="col">景品</th><th scope="col"><span class="sr-only">印</span></th></tr></thead>
            <tbody>
              <template v-for="h in items" :key="h.id">
              <tr v-if="heads.has(h.id)" class="dhead" :class="{ void: h.voided }"><th colspan="6" scope="colgroup" class="num">{{ heads.get(h.id) }}</th></tr>
              <tr :class="{ void: h.voided }">
                <td class="num"><time :datetime="h.rolled_at">{{ timeText(h.rolled_at) }}</time></td>
                <td class="cut" :title="h.target_name ?? undefined">{{ h.target_name }}<span v-if="h.target_archived" class="badge arc">アーカイブ</span></td>
                <td class="cut" :title="h.gacha_set_name ?? undefined">{{ h.gacha_set_name }}</td>
                <td><Rarity :name="tagOf(h)?.name" :color="tagOf(h)?.color" /></td>
                <td class="nm" :class="{ muted: h.is_lose }" :title="h.prize_name ?? undefined">{{ h.prize_name }}</td>
                <td class="marks"><span v-if="h.voided" class="badge">取り消し</span><span v-if="h.is_lose" class="badge">ハズレ</span><span v-if="h.is_pity" class="badge">天井</span>
                  <button v-if="h.draw_ref" class="btn icon quiet fix" type="button" :aria-label="`${h.target_name ?? ''}の${h.prize_name ?? ''}の回を編集`" @click="sheet?.open(h.draw_ref)"><Icon name="edit" size="sm" /></button></td>
              </tr>
              </template>
            </tbody>
          </table>
        </div>
        <ul v-else class="list">
          <template v-for="h in items" :key="h.id">
          <li v-if="heads.has(h.id)" class="dhead small num" :class="{ void: h.voided }">{{ heads.get(h.id) }}</li>
          <li class="item" :class="{ void: h.voided }">
            <span class="rar"><Rarity :name="tagOf(h)?.name" :color="tagOf(h)?.color" /></span>
            <span class="grow"><span class="title" :class="{ muted: h.is_lose }">{{ h.prize_name }}</span>
              <span class="sub num"><time :datetime="h.rolled_at">{{ timeText(h.rolled_at) }}</time> · {{ h.target_name }}<span v-if="h.target_archived" class="badge arc">アーカイブ</span> · {{ h.gacha_set_name }}</span></span>
            <span v-if="h.voided" class="badge">取り消し</span>
            <span v-if="h.is_lose" class="badge">ハズレ</span>
            <span v-if="h.is_pity" class="badge">天井</span>
            <button v-if="h.draw_ref" class="btn icon quiet fix" type="button" :aria-label="`${h.target_name ?? ''}の${h.prize_name ?? ''}の回を編集`" @click="sheet?.open(h.draw_ref)"><Icon name="edit" size="sm" /></button>
          </li>
          </template>
        </ul>
        <button v-if="page < pages" class="btn block" type="button" :disabled="busy" @click="load(true)">もっと見る</button>
      </template>
      <div v-else class="empty"><Icon name="history" /><p>履歴なし</p></div>
    </div>

    <div v-else class="stack inner" :aria-busy="busy">
      <ul v-if="all == null" class="list" aria-hidden="true"><li v-for="i in 4" :key="i" class="item"><span class="sk" /></li></ul>
      <div v-else-if="!rows.length" class="empty"><Icon name="chart" /><p>履歴なし</p></div>
      <template v-else>
        <p class="small muted num">{{ num(sum.rolls) }} 回 · 当たり {{ num(sum.wins) }} · ハズレ {{ num(sum.loses) }}</p>
        <div class="grid2">
          <button class="btn" type="button" @click="csv('listener')"><Icon name="download" size="sm" />参加者別 CSV</button>
          <button class="btn" type="button" @click="csv('rows')"><Icon name="download" size="sm" />明細 CSV</button>
        </div>
        <div class="sumgrid" :class="{ wide }">
        <section class="section" aria-labelledby="sum-p">
          <h3 id="sum-p" class="h3">景品別</h3>
          <ul class="list">
            <li v-for="p in sum.prizes" :key="`${p.tag}:${p.prize}`" class="item">
              <span class="rar"><Rarity :name="p.tag" :color="colorOf(p.tag)" /></span>
              <span class="grow title">{{ p.prize }}</span>
              <span class="num small muted">{{ num(p.winners) }} 人</span>
              <span class="num cnt">×{{ num(p.total) }}</span>
            </li>
          </ul>
        </section>
        <section class="section" aria-labelledby="sum-l">
          <h3 id="sum-l" class="h3">参加者別</h3>
          <ul class="list">
            <li v-for="l in sum.listeners" :key="l.listener" class="item lst">
              <span class="row"><span class="grow title">{{ l.listener }}</span><span class="num cnt">{{ num(l.total) }} 個</span></span>
              <span class="sub">{{ l.items.map((it) => `${it.prize}×${it.n}`).join('、') }}</span>
            </li>
          </ul>
        </section>
        </div>
      </template>
    </div>
    <DrawSheet ref="sheet" :pid="pid" @changed="edited" />
    <footer v-if="wide && view === 'list' && items?.length" class="statusbar num" aria-label="履歴の状態"><span>{{ num(total) }} 件</span><span v-if="filtered">絞り込み中</span></footer>
    <footer v-else-if="wide && view === 'draws' && drawRows?.length" class="statusbar num" aria-label="履歴の状態"><span>{{ num(dTotal) }} 回</span><span v-if="filtered">絞り込み中</span></footer>
  </section>
</template>

<style scoped>
.period { border: 0; margin: 0; padding: 0; min-width: 0; }
.period legend { padding: 0; margin-bottom: var(--space-1); }
/* 320px 幅でも 2 つの日付の欄が縮んで収まるように（#319） */
.dates { display: flex; align-items: center; gap: var(--space-1); min-width: 0; }
.dates input { flex: 1 1 0; min-width: 0; }
.arc { margin-left: var(--space-1); }
.void td, .void .title { color: var(--color-muted-foreground); }
.void .nm, .void .title { text-decoration: line-through; }
.marks { white-space: nowrap; text-align: right; }
.dhead th { text-align: left; font-weight: 600; background: var(--color-muted); }
li.dhead { padding: var(--space-2) var(--space-4); font-weight: 600; background: var(--color-muted); overflow-wrap: anywhere; }
.dhead.void { color: var(--color-muted-foreground); }
.fix { margin-left: var(--space-1); }
.inner { gap: var(--space-2); }
.sk { display: block; height: 16px; width: 70%; }
.rar { width: 56px; flex: none; }
.cnt { font-weight: 700; }
.h3 { margin: 0; padding: 0 var(--space-1); font-size: var(--text-sm); font-weight: 600; color: var(--color-muted-foreground); }
.lst { display: grid; gap: 2px; align-items: stretch; }
.lst .sub { overflow-wrap: anywhere; }
.grid2 .btn { white-space: normal; text-align: center; }
.check { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; }
.sumgrid.wide { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-4); align-items: start; }
.sumgrid.wide > .section { padding-top: 0; }
.dtog { display: inline-flex; align-items: center; gap: var(--space-2); min-height: 32px; padding: 0 var(--space-1); background: none; border: 0; border-radius: var(--radius-sm); font: inherit; color: inherit; cursor: pointer; }
.chev { transition: transform var(--dur-press) ease; }
[aria-expanded="true"] > .chev { transform: rotate(90deg); }
.dopen-row > td { white-space: normal; height: auto; background: var(--color-background); padding: 0 var(--space-3); }
.dli { display: grid; }
.dbtn { width: 100%; background: none; border: 0; font: inherit; text-align: left; cursor: pointer; }
.dli-in { padding: 0 var(--space-3); border-top: 1px solid var(--color-border); background: var(--color-background); }
.void .dbtn .title { text-decoration: line-through; color: var(--color-muted-foreground); }
</style>
