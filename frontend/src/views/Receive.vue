<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import AdSlot from '../components/AdSlot.vue'
import { errorAdOff, waitAdOff } from '../domain/ads.ts'
import { themeStyle } from '../domain/theme.ts'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import { api, ApiError, type DLHistorySet, type DLPage, type DLTagColor, type DownloadInfo } from '../api/index.ts'
import { fmtSize, groupItems, isUrl, kindIcon, saveBlob, type RecvRow } from '../domain/receive.ts'
import { user } from '../store/session.ts'
import { copyText, toast } from '../toast.ts'
import { middleName } from '../domain/middle.ts'
import { histView, slotKey, type HistKind, type HistSlot } from '../domain/histPage.ts'
import { useActState } from '../composables/actState.ts'
import RingTry from '../components/RingTry.vue'
import { isRing } from '../domain/ringtry.ts'

const props = defineProps<{ token: string }>()
const info = ref<DownloadInfo | null>(null)
const page = ref<DLPage | null>(null)
const rateOf = (sid: number) => page.value?.rates?.find((r) => r.gacha_set_id === sid)
const pct = (v: number) => `${v.toLocaleString('ja-JP', { maximumFractionDigits: 3 })}%`
const colors = ref<DLTagColor>({})
const error = ref('')
const errStatus = ref<number | null>(null)
const loading = ref(true)
const added = ref(false)
const q = ref('')
const hist = ref<DLHistorySet[] | null>(null)
const histTab = ref<'all' | 'win' | 'lose' | 'pity'>('all')

watch(() => props.token, async (t) => {
  loading.value = true
  error.value = ''
  errStatus.value = null
  info.value = page.value = hist.value = null
  try {
    // info を先に反映する（プランが分かった時点で読み込み中の広告の枠を決める、#309）
    const pp = api.dlPage(t)
    pp.catch(() => {})
    info.value = await api.downloadInfo(t)
    page.value = await pp
    colors.value = api.tagColors(t)
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '読み込めませんでした'
    errStatus.value = e instanceof ApiError ? e.status : null
  } finally {
    loading.value = false
  }
}, { immediate: true })

const archived = computed(() => !!info.value?.is_archived)
const groups = computed(() => (page.value ? groupItems(page.value) : []))
const total = computed(() => groups.value.reduce((s, g) => s + g.rows.length, 0))
const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return s ? groups.value.map((g) => ({ ...g, rows: g.rows.filter((r) => r.name.toLowerCase().includes(s)) })).filter((g) => g.rows.length) : groups.value
})
const anchor = (key: string) => `grp-${key}`
const date = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString('ja-JP', { month: 'numeric', day: 'numeric' }) : '')
const time = (iso: string) => new Date(iso).toLocaleString('ja-JP', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })

async function jump(key: string) {
  await nextTick()
  const h = document.getElementById(anchor(key))
  h?.scrollIntoView({ block: 'start' })
  h?.focus({ preventScroll: true })
}

// 1 件の保存・コピーはボタン自身が状態を返す。まとめて保存は 1 つのトーストが「保存中…」→「保存しました」に変わる
const { st, act } = useActState()
async function save(key: string, fn: () => Promise<{ blob: Blob; filename: string }>) {
  try { await act(key, async () => saveBlob(await fn())) } catch (e) { toast(e instanceof ApiError ? e.message : '保存できませんでした') }
}
async function saveAll(fn: () => Promise<{ blob: Blob; filename: string }>, n: number) {
  const t = toast(`${n.toLocaleString('ja-JP')} 件を保存中…`)
  try { saveBlob(await fn()); t.update(`${n.toLocaleString('ja-JP')} 件を保存しました`) } catch (e) { t.update(e instanceof ApiError ? e.message : '保存できませんでした') }
}
async function copy(r: RecvRow) {
  await act(r.key, async () => { if (await copyText(r.text ?? '')) return; toast('コピーできませんでした'); return false })
}
async function addMine() {
  try {
    await api.addMyLink(props.token)
    added.value = true
    toast('自分の景品に追加しました')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '追加できませんでした')
  }
}

async function openHist(e: Event) {
  if (!(e.target as HTMLDetailsElement).open || hist.value) return
  try {
    hist.value = (await api.dlHistory(props.token)).sets
  } catch {
    hist.value = []
  }
}
// 続きのあるガチャ（1 ガチャ 200 行を超える人、#167）だけ、タブの行・もっと見るをサーバーから取る
const slots = ref<Record<string, HistSlot>>({})
const histBusy = ref<Record<string, boolean>>({})
const view = (s: DLHistorySet) => histView(s, histTab.value as HistKind, slots.value[slotKey(s.gacha_set_id, histTab.value as HistKind)])
const histRolls = (s: DLHistorySet) => view(s).rows
async function loadRolls(s: DLHistorySet, more: boolean) {
  const k = histTab.value as HistKind
  const key = slotKey(s.gacha_set_id, k)
  if (histBusy.value[key]) return
  const v = view(s)
  const offset = more ? v.next ?? 0 : 0
  histBusy.value = { ...histBusy.value, [key]: true }
  try {
    const r = await api.dlHistoryRolls(props.token, s.gacha_set_id, k, offset)
    const base = more ? v.rows : []
    slots.value = { ...slots.value, [key]: { rows: [...base, ...r.rolls], next: r.next_offset } }
  } catch {
    toast('記録を読み込めませんでした')
  } finally {
    histBusy.value = { ...histBusy.value, [key]: false }
  }
}
watch([hist, histTab], () => {
  if (!hist.value) { slots.value = {}; return } // 別のリンクを開き直した
  for (const s of hist.value) if (view(s).need) void loadRolls(s, false)
})
const ringTry = ref<InstanceType<typeof RingTry>>()
const tryOn = (r: RecvRow) => ringTry.value?.open(r.name, () => api.downloadFile(props.token, r.id))
const histTotal = computed(() => hist.value?.reduce((a, s) => a + s.total_rolls, 0) ?? null)
</script>

<template>
  <div class="themed" :style="themeStyle(info?.theme)">
  <main id="main" class="page recv" :class="{ 'has-action': !!page?.total_files }" tabindex="-1">
    <template v-if="loading">
      <div class="head" aria-busy="true">
        <div class="sk sk-pre" />
        <h1 class="sk sk-title"><span class="sr-only">読み込み中</span></h1>
        <div class="sk sk-sub" />
      </div>
      <div class="list" aria-hidden="true"><div v-for="i in 3" :key="i" class="item"><span class="sk sk-row" /></div></div>
      <AdSlot name="wait" :off="waitAdOff(info)" />
    </template>

    <template v-else-if="error || archived">
      <div class="empty">
        <Icon name="alert" />
        <h1>{{ error || info?.message || 'このリンクは無効化されています' }}</h1>
        <p class="muted small">配信者さんに新しいリンクをもらってください</p>
      </div>
      <AdSlot name="empty" :off="errorAdOff(info, errStatus)" />
    </template>

    <template v-else-if="info && page">
      <header class="head">
        <p v-if="info.project_name" class="muted small">{{ info.project_name }}</p>
        <h1>{{ info.streamer_name ?? '配信者' }}</h1>
        <div class="row meta">
          <span class="grow muted small num">{{ info.target_name }} さん · {{ total.toLocaleString('ja-JP') }} 件<template v-if="page.total_size"> · <span class="nw">{{ fmtSize(page.total_size) }}</span></template></span>
          <button v-if="user" class="btn quiet" type="button" :disabled="added" @click="addMine">{{ added ? '追加済み' : '自分の景品に追加' }}</button>
        </div>
      </header>

      <template v-if="!total">
        <div class="empty"><Icon name="inbox" /><p class="muted">まだ景品がありません</p></div>
        <AdSlot name="empty" :off="info?.ads === false" />
      </template>

      <template v-else>
        <nav v-if="groups.length >= 2" class="toc" aria-label="ガチャ">
          <a v-for="g in groups" :key="g.key" class="toc-a" :href="`#${anchor(g.key)}`" @click.prevent="jump(g.key)">{{ g.name }}<span class="muted num aux-count">{{ g.rows.length }}</span></a>
        </nav>

        <label v-if="total > 20" class="field search">景品を探す
          <input v-model="q" type="search" autocomplete="off" enterkeyhint="search" />
        </label>
        <p v-if="!shown.length" class="muted small">見つかりません</p>

        <section v-for="g in shown" :key="g.key" class="section grp" :aria-labelledby="anchor(g.key)">
          <div class="row ghead">
            <h2 :id="anchor(g.key)" class="grow gname" tabindex="-1">{{ g.name }}<span class="muted num small"><span class="aux-count"> · {{ g.rows.length }} 件</span><template v-if="g.at"> · {{ date(g.at) }}</template></span></h2>
            <button v-if="g.set_id != null && g.rows.some((x) => x.text == null && !x.pending)" class="btn quiet gsave" type="button" :aria-label="`${g.name} を保存`" @click="save(`g${g.key}`, () => api.downloadZip(token, g.set_id!))"><span :key="st[`g${g.key}`] ?? 'idle'" class="morph"><Icon :name="st[`g${g.key}`] === 'done' ? 'check' : 'download'" size="sm" />{{ st[`g${g.key}`] === 'busy' ? '保存中…' : st[`g${g.key}`] === 'done' ? '保存済み' : '保存' }}</span></button>
          </div>
          <ul class="list">
              <li v-for="r in g.rows" :key="r.key" class="item">
                <Rarity class="rar" :name="r.tag" :color="r.tag ? colors[r.tag] : null" />
                <Icon :name="r.pending ? 'gift' : r.text == null ? kindIcon(r.mime) : isUrl(r.text) ? 'link' : 'text'" class="kind" />
                <span class="grow">
                  <span class="title" :title="r.name">{{ r.text == null ? middleName(r.name) : r.name }}</span>
                  <span v-if="r.text != null && !isUrl(r.text) && r.text !== r.name" class="sub txt">{{ r.text }}</span>
                  <span v-else-if="r.size" class="sub num">{{ fmtSize(r.size) }}</span>
                </span>
                <span v-if="r.pending" class="badge">準備中</span>
                <a v-if="r.text != null && isUrl(r.text)" class="btn quiet" :href="r.text" target="_blank" rel="noopener" :aria-label="`${r.name} を開く`"><Icon name="external" size="sm" /><span class="lbl">開く</span></a>
                <button v-else-if="r.text != null" class="btn quiet" type="button" :aria-label="`${r.name} をコピー`" @click="copy(r)"><span :key="st[r.key] ?? 'idle'" class="morph"><Icon :name="st[r.key] === 'done' ? 'check' : 'copy'" size="sm" /><span class="lbl">{{ st[r.key] === 'done' ? 'コピー済み' : 'コピー' }}</span></span></button>
                <button v-if="r.text == null && !r.pending && isRing(r)" class="btn quiet" type="button" :aria-label="`${r.name} を試着`" @click="tryOn(r)"><Icon name="user" size="sm" /><span class="lbl">試着</span></button>
                <button v-if="r.text == null && !r.pending" class="btn quiet" type="button" :aria-label="`${r.name} を保存`" :aria-busy="st[r.key] === 'busy'" @click="save(r.key, () => api.downloadFile(token, r.id))"><span :key="st[r.key] ?? 'idle'" class="morph"><Icon :name="st[r.key] === 'done' ? 'check' : 'download'" size="sm" /><span class="lbl">{{ st[r.key] === 'busy' ? '保存中' : st[r.key] === 'done' ? '保存済み' : '保存' }}</span></span></button>
              </li>
          </ul>
          <details v-if="g.set_id != null && rateOf(g.set_id)" class="folds rates">
            <summary>排出率</summary>
            <ul class="list">
              <li v-for="t in rateOf(g.set_id)!.tags" :key="'t' + t.name" class="item"><Rarity class="rar" :name="t.name" :color="t.color" /><span class="grow" /><span class="num">{{ pct(t.percent) }}</span></li>
            </ul>
            <ul class="list">
              <li v-for="p in rateOf(g.set_id)!.prizes" :key="'p' + p.name" class="item"><span class="grow"><span class="title">{{ p.name }}</span><span v-if="p.tag_name" class="sub">{{ p.tag_name }}</span></span><span class="num">{{ pct(p.percent) }}</span></li>
            </ul>
          </details>
        </section>
        <AdSlot name="end" :off="info?.ads === false" />
      </template>

      <details class="fold hist" @toggle="openHist">
        <summary>引いた記録<span class="val num aux-count">{{ histTotal != null ? `${histTotal.toLocaleString('ja-JP')} 回` : '' }}</span></summary>
        <div class="body">
          <div v-if="!hist" class="sk sk-row" aria-busy="true"><span class="sr-only">読み込み中</span></div>
          <p v-else-if="!hist.length" class="muted small">まだありません</p>
          <template v-else>
            <fieldset class="seg">
              <legend class="sr-only">表示する記録</legend>
              <label><input v-model="histTab" type="radio" name="hist-tab" value="all" />全部</label>
              <label><input v-model="histTab" type="radio" name="hist-tab" value="win" />当たり</label>
              <label><input v-model="histTab" type="radio" name="hist-tab" value="lose" />ハズレ</label>
              <label><input v-model="histTab" type="radio" name="hist-tab" value="pity" />天井</label>
            </fieldset>
            <section v-for="s in hist" :key="s.gacha_set_id" class="hset" :aria-labelledby="`hs-${s.gacha_set_id}`">
              <h3 :id="`hs-${s.gacha_set_id}`" class="hname">{{ s.gacha_set_name }}</h3>
              <p class="muted small num">{{ s.total_rolls.toLocaleString('ja-JP') }} 回 · 当たり {{ s.wins.toLocaleString('ja-JP') }} · ハズレ {{ s.loses.toLocaleString('ja-JP') }} · 天井 {{ s.pity_count.toLocaleString('ja-JP') }}</p>
              <ul v-if="histRolls(s).length" class="list">
                <li v-for="r in histRolls(s)" :key="r.roll_number + r.rolled_at" class="item roll">
                  <time class="muted small num" :datetime="r.rolled_at">{{ time(r.rolled_at) }}</time>
                  <span class="grow title" :class="{ muted: r.is_lose }">{{ r.prize_name }}</span>
                  <span v-if="r.is_lose" class="badge">ハズレ</span>
                  <span v-if="r.is_pity" class="badge accent">天井</span>
                </li>
              </ul>
              <div v-else-if="view(s).need || histBusy[slotKey(s.gacha_set_id, histTab as HistKind)] && !histRolls(s).length" class="sk sk-row" aria-busy="true"><span class="sr-only">読み込み中</span></div>
              <p v-else class="muted small">ありません</p>
              <button v-if="view(s).next != null" class="btn quiet more" type="button" :disabled="histBusy[slotKey(s.gacha_set_id, histTab as HistKind)]" @click="loadRolls(s, true)">もっと見る</button>
            </section>
          </template>
        </div>
      </details>

      <div v-if="page.total_files" class="actionbar">
        <div class="inner">
          <button class="btn primary big" type="button" @click="saveAll(() => api.downloadZip(token), page.total_files)"><Icon name="download" />まとめて保存<span class="num">{{ page.total_files.toLocaleString('ja-JP') }}</span></button>
        </div>
      </div>
    </template>

    <RingTry ref="ringTry" />
    <footer class="foot small"><RouterLink to="/">ガチャボックスで作られています</RouterLink></footer>
  </main>
  </div>
</template>

<style scoped>
.recv { display: grid; gap: var(--space-4); align-content: start; }
.head { display: grid; gap: 2px; padding: max(var(--space-6), env(safe-area-inset-top)) 0 0; }
.meta { min-height: var(--tap); flex-wrap: wrap; }
.nw { white-space: nowrap; }
.gsave { flex: none; }
.sk-pre { width: 30%; height: 16px; }
.sk-title { width: 45%; height: 32px; margin: 4px 0; }
.sk-sub { width: 65%; height: 16px; }
.sk-row { display: block; width: 100%; height: 20px; }
.toc { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.toc-a { display: inline-flex; align-items: center; gap: var(--space-2); font-size: var(--text-sm); font-weight: 600; min-height: 44px; padding: 0 var(--space-3); border: 1px solid var(--color-input); border-radius: var(--radius-md); background: var(--color-card); color: var(--color-foreground); text-decoration: none; }
@media (hover: hover) and (pointer: fine) { .toc-a:hover { background: var(--color-muted); } }
.search { font-weight: 600; }
.grp { padding-top: var(--space-2); }
.ghead { min-height: var(--tap); }
.gname { font-size: var(--text-md); color: var(--color-foreground); scroll-margin-top: var(--space-4); }
.gname:focus { outline: none; }
.rar { width: 52px; flex: none; }
.kind { color: var(--color-muted-foreground); }
.txt { overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.hist { border-radius: var(--radius-lg); }
.hset .more { width: 100%; margin-top: var(--space-2); }
.hset { display: grid; gap: var(--space-2); }
.hname { font-size: var(--text-md); }
.roll { min-height: 48px; }
.roll time { flex: none; width: 88px; }
.foot { text-align: center; padding: var(--space-6) 0; }
.foot a { color: var(--color-muted-foreground); display: inline-flex; align-items: center; min-height: 44px; }
.rates { margin-top: var(--space-2); }
.rates .list + .list { margin-top: var(--space-2); }
@media (max-width: 767px) {
  .actionbar .btn.primary.big { width: 100%; min-height: 64px; }
  .list .btn.quiet { min-width: 64px; min-height: 48px; }
  .aux-count { display: none; }
}
/* 縦のスマホ: 行の操作はアイコンだけにして、名前と本文の列を広く取る（#285） */
@media (max-width: 767px) and (orientation: portrait) {
  .list .item { gap: var(--space-2); }
  .list .btn.quiet { min-width: 48px; width: 48px; padding: 0; }
  .list .btn.quiet .lbl { display: none; }
  .rar { width: auto; min-width: 3em; }
}
@media (max-width: 379px) and (orientation: portrait) {
  .list .item .kind { display: none; }
}
/* 高さの低い横向き: 見出しを 1 行にまとめ、帯を低くして、最初の画面に景品の行を出す（#284） */
@media (orientation: landscape) and (max-height: 500px) {
  .recv { max-width: none; gap: var(--space-2); }
  .head { display: flex; flex-wrap: wrap; align-items: baseline; column-gap: var(--space-3); padding-top: max(var(--space-3), env(safe-area-inset-top)); }
  .head h1 { font-size: var(--text-lg); }
  .meta { flex: 1 1 auto; min-height: 0; }
  .toc { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; }
  .toc-a { flex: none; }
  .grp { padding-top: 0; }
  .aux-count { display: none; }
  .actionbar { padding: var(--space-2) var(--space-4) calc(var(--space-2) + env(safe-area-inset-bottom)); }
  .actionbar .btn.primary.big { min-height: 48px; }
}
</style>
