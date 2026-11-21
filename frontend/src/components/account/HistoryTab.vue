<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import Rarity from '../Rarity.vue'
import { api, type GachaSet, type HistoryItem, type HistoryQuery, type PrizeTag } from '../../api/index.ts'
import { downloadText, historyCsv, summarize, toCsv, type Row } from '../../domain/summary.ts'
import { toast } from '../../toast.ts'
import { errText, num, timeText } from './util.ts'

const props = defineProps<{ pid: number; projectName: string }>()
const sets = ref<GachaSet[]>([])
const tags = ref<PrizeTag[]>([])
const setId = ref<number | ''>('')
const who = ref('')
const view = ref<'list' | 'sum'>('list')
const items = ref<HistoryItem[] | null>(null)
const total = ref(0)
const page = ref(1)
const pages = ref(0)
const busy = ref(false)
const all = ref<HistoryItem[] | null>(null)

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

const query = (): HistoryQuery => ({ gacha_set_id: setId.value || undefined, target_name: who.value.trim() || undefined })
async function load(more = false) {
  busy.value = true
  try {
    const r = await api.history(props.pid, { ...query(), page: more ? page.value + 1 : 1, page_size: 50 })
    items.value = more ? [...(items.value ?? []), ...r.items] : r.items
    total.value = r.total; page.value = r.page; pages.value = r.pages
  } catch (e) { toast(errText(e, '履歴を読めませんでした')); items.value ??= [] } finally { busy.value = false }
}
async function loadAll() {
  busy.value = true
  try {
    const out: HistoryItem[] = []
    for (let p = 1; ; p++) { const r = await api.history(props.pid, { ...query(), page: p, page_size: 200 }); out.push(...r.items); if (p >= r.pages) break }
    all.value = out
  } catch (e) { toast(errText(e, '集計できませんでした')) } finally { busy.value = false }
}
let timer: ReturnType<typeof setTimeout> | undefined
watch([setId, who], () => { clearTimeout(timer); timer = setTimeout(() => { all.value = null; void (view.value === 'sum' ? loadAll() : load()) }, 300) })
watch(view, (v) => { if (v === 'sum' && !all.value) void loadAll(); if (v === 'list' && !items.value) void load() })
onMounted(() => load())

const rows = computed<Row[]>(() => (all.value ?? []).map((h) => ({ at: timeText(h.rolled_at), listener: h.target_name ?? '', gacha: h.gacha_set_name ?? '', prize: h.prize_name ?? '', tag: tagOf(h)?.name ?? null, is_lose: h.is_lose, is_pity: h.is_pity })))
const sum = computed(() => summarize(rows.value, tagRank))
const colorOf = (name: string | null) => tags.value.find((t) => t.name === name)?.color ?? null
const csv = (kind: 'listener' | 'rows') => downloadText(`${props.projectName}-${kind === 'listener' ? 'リスナー別' : '1行ずつ'}.csv`, kind === 'listener' ? toCsv(rows.value, tagRank) : historyCsv(rows.value))
</script>

<template>
  <section class="section" aria-labelledby="hs-h">
    <h2 id="hs-h" class="sr-only">履歴</h2>
    <div class="grid2">
      <label class="field">ガチャ
        <select v-model="setId"><option value="">すべて</option><option v-for="s in sets" :key="s.id" :value="s.id">{{ s.name }}</option></select>
      </label>
      <label class="field">リスナー<input v-model="who" type="search" autocomplete="off" placeholder="名前で絞る" /></label>
    </div>
    <fieldset class="seg" aria-label="見方">
      <label><input v-model="view" type="radio" name="hs-view" value="list" />履歴</label>
      <label><input v-model="view" type="radio" name="hs-view" value="sum" />集計</label>
    </fieldset>

    <div v-if="view === 'list'" class="stack inner" :aria-busy="busy">
      <ul v-if="items == null" class="list" aria-hidden="true"><li v-for="i in 4" :key="i" class="item"><span class="sk" /></li></ul>
      <template v-else-if="items.length">
        <p class="small muted num">{{ num(total) }} 件</p>
        <ul class="list">
          <li v-for="h in items" :key="h.id" class="item">
            <span class="rar"><Rarity :name="tagOf(h)?.name" :color="tagOf(h)?.color" /></span>
            <span class="grow"><span class="title" :class="{ muted: h.is_lose }">{{ h.prize_name }}</span>
              <span class="sub num"><time :datetime="h.rolled_at">{{ timeText(h.rolled_at) }}</time> · {{ h.target_name }} · {{ h.gacha_set_name }}</span></span>
            <span v-if="h.is_lose" class="badge">ハズレ</span>
            <span v-if="h.is_pity" class="badge">天井</span>
          </li>
        </ul>
        <button v-if="page < pages" class="btn block" type="button" :disabled="busy" @click="load(true)">もっと見る</button>
      </template>
      <div v-else class="empty"><Icon name="history" /><p>履歴がありません</p></div>
    </div>

    <div v-else class="stack inner" :aria-busy="busy">
      <ul v-if="all == null" class="list" aria-hidden="true"><li v-for="i in 4" :key="i" class="item"><span class="sk" /></li></ul>
      <div v-else-if="!rows.length" class="empty"><Icon name="chart" /><p>履歴がありません</p></div>
      <template v-else>
        <p class="small muted num">{{ num(sum.rolls) }} 回 · 当たり {{ num(sum.wins) }} · ハズレ {{ num(sum.loses) }}</p>
        <div class="grid2">
          <button class="btn" type="button" @click="csv('listener')"><Icon name="download" size="sm" />CSV（リスナー別）</button>
          <button class="btn" type="button" @click="csv('rows')"><Icon name="download" size="sm" />CSV（1 行ずつ）</button>
        </div>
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
          <h3 id="sum-l" class="h3">リスナー別</h3>
          <ul class="list">
            <li v-for="l in sum.listeners" :key="l.listener" class="item lst">
              <span class="row"><span class="grow title">{{ l.listener }}</span><span class="num cnt">{{ num(l.total) }} 個</span></span>
              <span class="sub">{{ l.items.map((it) => `${it.prize}×${it.n}`).join('、') }}</span>
            </li>
          </ul>
        </section>
      </template>
    </div>
  </section>
</template>

<style scoped>
.inner { gap: var(--space-2); }
.sk { display: block; height: 16px; width: 70%; }
.rar { width: 56px; flex: none; }
.cnt { font-weight: 700; }
.h3 { margin: 0; padding: 0 var(--space-1); font-size: var(--text-sm); font-weight: 600; color: var(--color-muted-foreground); }
.lst { display: grid; gap: 2px; align-items: stretch; }
.lst .sub { overflow-wrap: anywhere; }
.grid2 .btn { white-space: normal; text-align: center; }
</style>
