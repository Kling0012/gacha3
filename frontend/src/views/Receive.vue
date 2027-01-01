<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import RcvTop from '../components/RcvTop.vue'
import AdSlot from '../components/AdSlot.vue'
import PlanHint from '../components/PlanHint.vue'
import { useAdsHint } from '../composables/adsHint.ts'
import { errorAdOff, waitAdOff } from '../domain/ads.ts'
import { themeStyle } from '../domain/theme.ts'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import { api, ApiError, type DLHistorySet, type DLPage, type DLTagColor, type DownloadInfo } from '../api/index.ts'
import { fmtSize, groupItems, isPermanentLinkError, isUrl, kindIcon, mediaOf, saveBlob, type RecvGroup, type RecvRow } from '../domain/receive.ts'
import MediaPlayer from '../components/MediaPlayer.vue'
import { deviceRecord, listDeviceLinks, markDeviceLinkInvalid, rememberDeviceLink } from '../domain/deviceLinks.ts'
import RcvBox from '../components/RcvBox.vue'
import { copyText, toast, toastLoading } from '../toast.ts'
import { middleName } from '../domain/middle.ts'
import { histView, slotKey, type HistKind, type HistSlot } from '../domain/histPage.ts'
import { useActState, useBusyGuard } from '../composables/actState.ts'
import RingTry from '../components/RingTry.vue'
import StreamerHead from '../components/StreamerHead.vue'
import { isRing } from '../domain/ringtry.ts'
import { untilLine } from '../domain/guestLinks.ts'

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
const histErr = ref('') // 記録を読み込めなかった時の文。記録は null のままにして、開き直すか「もう一度読み込む」で読み直す（#545）
const histTab = ref<'all' | 'win' | 'lose' | 'pity'>('all')
// 再生の部品は押した行にだけ出す（#386）。別の行を押すと前の部品は閉じる
const playing = ref<string | null>(null)
const media = (r: RecvRow) => (r.text == null && !r.pending ? mediaOf(r.kind, r.mime) : null)

// この端末の所持一覧（#388）。記録に失敗しても受け取りは止めない
const deviceCount = ref(0)
async function keep(work: Promise<void>) {
  try {
    await work
    deviceCount.value = (await listDeviceLinks()).length
  } catch (e) {
    console.warn('端末の所持一覧を更新できませんでした', e)
  }
}

let loadSeq = 0
async function load(t = props.token) {
  const my = ++loadSeq
  loading.value = true
  error.value = ''
  errStatus.value = null
  info.value = page.value = hist.value = null
  histErr.value = ''
  playing.value = null
  try {
    // info を先に反映する（プランが分かった時点で読み込み中の広告の枠を決める、#309）
    const pp = api.dlPage(t)
    pp.catch(() => {})
    const nextInfo = await api.downloadInfo(t)
    if (my !== loadSeq) return
    info.value = nextInfo
    const nextPage = await pp
    if (my !== loadSeq) return
    page.value = nextPage
    colors.value = api.tagColors(t)
    const i = info.value, d = page.value!
    void keep(i.is_archived || d.is_archived ? markDeviceLinkInvalid(t, true) : rememberDeviceLink(deviceRecord(t, i, d, new Date().toISOString())))
  } catch (e) {
    if (my !== loadSeq) return
    error.value = e instanceof ApiError ? e.message : '読み込めませんでした'
    errStatus.value = e instanceof ApiError ? e.status : null
    if (errStatus.value === 404 || errStatus.value === 410) void keep(markDeviceLinkInvalid(t, true))
  } finally {
    if (my === loadSeq) loading.value = false
  }
}
watch(() => props.token, (t) => { void load(t) }, { immediate: true })

const archived = computed(() => !!info.value?.is_archived)
const permanentError = computed(() => isPermanentLinkError(errStatus.value, archived.value))
const groups = computed(() => (page.value ? groupItems(page.value) : []))
const total = computed(() => groups.value.reduce((s, g) => s + g.rows.length, 0))
const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return s ? groups.value.map((g) => ({ ...g, rows: g.rows.filter((r) => r.name.toLowerCase().includes(s)) })).filter((g) => g.rows.length) : groups.value
})
// 景品は等級ごとにまとめる（mock の rcv-grp。最初はすべて開く。並びは出てきた順）
const tagRows = (g: RecvGroup) => {
  const out: { name: string | null; rows: RecvRow[] }[] = []
  for (const r of g.rows) {
    const x = out.find((y) => y.name === r.tag)
    if (x) x.rows.push(r)
    else out.push({ name: r.tag, rows: [r] })
  }
  return out
}
const anchor = (key: string) => `grp-${key}`
const date = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString('ja-JP', { month: 'numeric', day: 'numeric' }) : '')
const time = (iso: string) => new Date(iso).toLocaleString('ja-JP', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })

async function jump(key: string) {
  await nextTick()
  const h = document.getElementById(anchor(key))
  h?.scrollIntoView({ block: 'start' })
  h?.focus({ preventScroll: true })
}

// 1 件の保存・コピーはボタン自身が状態を返す。一括保存は 1 つのトーストが「保存中…」→「保存しました」に変わる
const { st, act } = useActState()
const { isBusy, guard } = useBusyGuard()
async function save(key: string, fn: () => Promise<{ blob: Blob; filename: string }>) {
  try { await act(key, async () => saveBlob(await fn())) } catch (e) { toast(e instanceof ApiError ? e.message : '保存できませんでした') }
}
async function saveAll(fn: () => Promise<{ blob: Blob; filename: string }>, n: number) {
  await guard('saveAll', async () => {
    const t = toastLoading(`${n.toLocaleString('ja-JP')} 件を保存中…`)
    try { saveBlob(await fn()); t.update(`${n.toLocaleString('ja-JP')} 件を保存しました`) } catch (e) { t.update(e instanceof ApiError ? e.message : '保存できませんでした') }
  })
}
async function copy(r: RecvRow) {
  await act(r.key, async () => { if (await copyText(r.text ?? '')) return; toast('コピーできませんでした'); return false })
}
async function addMine() {
  await guard('addMine', async () => {
    try {
      await api.addMyLink(props.token)
      added.value = true
      toast('自分の景品に追加しました')
    } catch (e) {
      toast(e instanceof ApiError ? e.message : '追加できませんでした')
    }
  })
}

async function loadHist() {
  histErr.value = ''
  try {
    hist.value = (await api.dlHistory(props.token)).sets
  } catch (e) { histErr.value = e instanceof ApiError ? e.message : '記録を読み込めませんでした' }
}
function openHist(e: Event) {
  if (!(e.target as HTMLDetailsElement).open || hist.value) return
  void loadHist()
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
const adsOff = computed(() => info.value?.ads === false)
const hint = useAdsHint(() => `/dl/${props.token}`, () => !!info.value && !archived.value && !adsOff.value)
</script>

<template>
  <div class="pub rcv themed" :style="themeStyle(info?.theme)">
  <RcvTop />
  <main id="main" class="rcv-main" :class="{ 'rcv-2': !loading && !error && !archived }" tabindex="-1">
    <template v-if="loading">
      <div class="rcv-side">
        <header class="card rcv-head" aria-busy="true">
          <span class="sk sk-pre" />
          <h1 class="sk sk-title"><span class="sr-only">読み込み中</span></h1>
          <span class="sk sk-sub" />
        </header>
        <AdSlot name="wait" variant="banner" :off="waitAdOff(info)" />
      </div>
      <div class="rcv-content" aria-hidden="true">
        <div class="card"><ul class="rows"><li v-for="i in 3" :key="i"><span class="sk sk-row" /></li></ul></div>
      </div>
    </template>

    <template v-else-if="error || archived">
      <div class="card empty" role="alert">
        <Icon name="alert" />
        <h1>{{ errStatus === 410 ? '受け取りの期限が切れました' : error || info?.message || 'このリンクは無効化されています' }}</h1>
        <p class="muted small">{{ permanentError ? '配信者に新しいリンクの発行を依頼してください。' : '通信状況を確認して、もう一度お試しください。' }}</p>
        <button v-if="!permanentError" class="btn primary" type="button" @click="load()"><Icon name="refresh" size="sm" />もう一度読み込む</button>
      </div>
      <AdSlot name="empty" variant="banner" :off="errorAdOff(info, errStatus)" />
    </template>

    <template v-else-if="info && page">
      <div class="rcv-side" :class="{ 'has-ad': !adsOff, 'has-prof': !!info.profile }">
        <PlanHint kind="ads" :text="hint" />
        <header class="card rcv-head">
          <p v-if="info.project_name" class="small muted od-truncate">{{ info.project_name }}</p>
          <StreamerHead :name="info.streamer_name ?? '配信者'" :profile="info.profile" />
          <div class="rcv-sum">
            <div class="od-stat"><span class="small muted">受け取る人</span><strong class="od-truncate">{{ info.target_name }} さん</strong></div>
            <div class="od-stat"><span class="small muted">景品</span><strong class="num od-nowrap">{{ total.toLocaleString('ja-JP') }} 件</strong></div>
          </div>
          <p class="hint">{{ info.expires_at ? untilLine(info.expires_at) : 'このリンクに期限はありません。いつでも再度開けます。' }}</p>
        </header>
        <div class="rcv-act show-lg">
          <div v-if="page.total_files" class="card card-b rcv-save">
            <button class="btn primary big block" type="button" :disabled="isBusy('saveAll')" :aria-busy="isBusy('saveAll')" @click="saveAll(() => api.downloadZip(token), page.total_files)"><Icon name="download" size="sm" />{{ isBusy('saveAll') ? '保存中…' : '一括保存' }}</button>
            <span class="xs muted num">ファイル {{ page.total_files.toLocaleString('ja-JP') }} 件<template v-if="page.total_size"> · {{ fmtSize(page.total_size) }}</template></span>
          </div>
          <RcvBox sfx="-s" :added="added" :device="deviceCount" :busy="isBusy('addMine')" @add="addMine" />
        </div>
        <AdSlot name="rect" variant="rect" :off="adsOff" />
      </div>

      <div class="rcv-content">

        <template v-if="!total">
          <div class="card empty"><Icon name="inbox" /><p class="row-title">まだ景品がありません</p><p class="muted small">配信で当たると、ここに表示されます。</p></div>
          <AdSlot name="empty" variant="banner" :off="adsOff" />
        </template>

        <template v-else>
          <nav v-if="groups.length >= 2" class="toc" aria-label="ガチャ">
            <a v-for="g in groups" :key="g.key" class="toc-a" :href="`#${anchor(g.key)}`" @click.prevent="jump(g.key)">{{ g.name }}<span class="muted num aux-count">{{ g.rows.length }}</span></a>
          </nav>

          <label v-if="total > 20" class="field pub-q">景品を検索
            <input v-model="q" type="search" autocomplete="off" enterkeyhint="search" />
          </label>
          <p v-if="!shown.length" class="small muted">該当する景品はありません。</p>

          <section v-for="g in shown" :key="g.key" class="card grp" :aria-labelledby="anchor(g.key)">
            <div class="card-h">
              <h2 :id="anchor(g.key)" class="od-truncate" tabindex="-1">{{ g.name }}</h2>
              <span class="small muted num od-nowrap aux-count"><template v-if="g.at">{{ date(g.at) }} · </template>{{ g.rows.length.toLocaleString('ja-JP') }} 件</span>
              <button v-if="g.set_id != null && g.rows.some((x) => x.text == null && !x.pending)" class="btn quiet gsave" type="button" :aria-label="`${g.name} を保存`" @click="save(`g${g.key}`, () => api.downloadZip(token, g.set_id!))"><span :key="st[`g${g.key}`] ?? 'idle'" class="morph"><Icon :name="st[`g${g.key}`] === 'done' ? 'check' : 'download'" size="sm" />{{ st[`g${g.key}`] === 'busy' ? '保存中…' : st[`g${g.key}`] === 'done' ? '保存済み' : '保存' }}</span></button>
            </div>
            <details v-for="t in tagRows(g)" :key="t.name ?? '_none'" class="rcv-grp" open>
              <summary><Icon name="chevron" class="chev" /><Rarity v-if="t.name" box :name="t.name" :color="colors[t.name] ?? null" /><span v-else class="rar rar-none">等級なし</span><span class="od-fill" /><span class="small muted num">{{ t.rows.length.toLocaleString('ja-JP') }} 件</span></summary>
              <ul class="rows">
                <li v-for="r in t.rows" :key="r.key" :class="{ playing: playing === r.key }">
                  <Rarity v-if="t.name" box class="row-rar" :name="t.name" :color="colors[t.name] ?? null" />
                  <span class="kind" aria-hidden="true"><Icon :name="r.pending ? 'gift' : r.text == null ? kindIcon(r.mime) : isUrl(r.text) ? 'link' : 'text'" size="sm" /></span>
                  <span class="row-main">
                    <span class="row-title" :title="r.name">{{ r.text == null ? middleName(r.name) : r.name }}</span>
                    <span v-if="r.text != null && !isUrl(r.text) && r.text !== r.name" class="row-sub txt">{{ r.text }}</span>
                    <span v-else-if="r.size" class="row-sub num">{{ fmtSize(r.size) }}</span>
                  </span>
                  <span v-if="r.pending" class="tag">準備中</span>
                  <a v-if="r.text != null && isUrl(r.text)" class="btn sm" :href="r.text" target="_blank" rel="noopener" :aria-label="`${r.name} を開く`"><Icon name="external" size="sm" /><span class="lbl">開く</span></a>
                  <button v-else-if="r.text != null" class="btn icon quiet" type="button" :aria-label="`${r.name} をコピー`" @click="copy(r)"><span :key="st[r.key] ?? 'idle'" class="morph"><Icon :name="st[r.key] === 'done' ? 'check' : 'copy'" /></span></button>
                  <button v-if="media(r)" class="btn sm play" type="button" :aria-label="playing === r.key ? `${r.name} を閉じる` : `${r.name} を再生`" :aria-expanded="playing === r.key" @click="playing = playing === r.key ? null : r.key"><Icon :name="playing === r.key ? 'x' : 'play'" size="sm" /><span class="lbl">{{ playing === r.key ? '閉じる' : '再生' }}</span></button>
                  <button v-if="r.text == null && !r.pending && isRing(r)" class="btn icon quiet" type="button" :aria-label="`${r.name} を試着`" @click="tryOn(r)"><Icon name="user" /></button>
                  <button v-if="r.text == null && !r.pending" class="btn icon quiet" type="button" :aria-label="`${r.name} を保存`" :aria-busy="st[r.key] === 'busy'" @click="save(r.key, () => api.downloadFile(token, r.id))"><span :key="st[r.key] ?? 'idle'" class="morph"><Icon :name="st[r.key] === 'done' ? 'check' : 'download'" /></span></button>
                  <MediaPlayer v-if="playing === r.key" :kind="media(r)!" :mime="r.mime" :label="r.name" :src="api.mediaUrl(token, r.id)" @save="save(r.key, () => api.downloadFile(token, r.id))" />
                </li>
              </ul>
            </details>
            <details v-if="g.set_id != null && rateOf(g.set_id)" class="rcv-fold rates">
              <summary><Icon name="chevron" class="chev" /><span class="small">排出率</span></summary>
              <div class="fold-b">
                <ul class="od-stack">
                  <li v-for="t in rateOf(g.set_id)!.tags" :key="'t' + t.name" class="od-row"><Rarity box :name="t.name" :color="t.color" /><span class="od-fill" /><span class="num small">{{ pct(t.percent) }}</span></li>
                </ul>
                <ul class="rows rates-rows">
                  <li v-for="p in rateOf(g.set_id)!.prizes" :key="'p' + p.name"><span class="row-main"><span class="row-title">{{ p.name }}</span><span v-if="p.tag_name" class="row-sub">{{ p.tag_name }}</span></span><span v-if="p.is_pickup" class="gtag">ピックアップ</span><span class="num small">{{ pct(p.percent) }}</span></li>
                </ul>
              </div>
            </details>
          </section>
        </template>

        <div class="hide-lg rcv-box-n"><RcvBox sfx="" :added="added" :device="deviceCount" :busy="isBusy('addMine')" @add="addMine" /></div>

        <details v-if="total" class="card rcv-fold hist" @toggle="openHist">
          <summary><Icon name="chevron" class="chev" /><span class="od-fill">抽選した記録</span><span class="small muted num">{{ histTotal != null ? `${histTotal.toLocaleString('ja-JP')} 回` : '' }}</span></summary>
          <div class="fold-b">
            <template v-if="histErr">
              <p class="err" role="alert"><Icon name="alert" size="sm" />{{ histErr }}</p>
              <button class="btn quiet" type="button" @click="loadHist()">もう一度読み込む</button>
            </template>
            <div v-else-if="!hist" class="sk sk-row" aria-busy="true"><span class="sr-only">読み込み中</span></div>
            <p v-else-if="!hist.length" class="muted small">まだ抽選していません。</p>
            <template v-else>
              <fieldset class="seg">
                <legend class="sr-only">表示</legend>
                <label><input v-model="histTab" type="radio" name="hist-tab" value="all" />すべて</label>
                <label><input v-model="histTab" type="radio" name="hist-tab" value="win" />当たり</label>
                <label><input v-model="histTab" type="radio" name="hist-tab" value="lose" />ハズレ</label>
                <label><input v-model="histTab" type="radio" name="hist-tab" value="pity" />天井</label>
              </fieldset>
              <div v-for="s in hist" :key="s.gacha_set_id" class="hset">
                <h3 :id="`hs-${s.gacha_set_id}`" class="hname">{{ s.gacha_set_name }}</h3>
                <p class="muted small num">{{ s.total_rolls.toLocaleString('ja-JP') }} 回 · 当たり {{ s.wins.toLocaleString('ja-JP') }} · ハズレ {{ s.loses.toLocaleString('ja-JP') }} · 天井 {{ s.pity_count.toLocaleString('ja-JP') }}<template v-if="s.duplicates > 0"> · 被り {{ s.duplicates.toLocaleString('ja-JP') }}</template></p>
                <ul v-if="histRolls(s).length" class="rows">
                  <li v-for="r in histRolls(s)" :key="r.roll_number + r.rolled_at" class="roll">
                    <time class="muted small num" :datetime="r.rolled_at">{{ time(r.rolled_at) }}</time>
                    <span class="row-main"><span class="row-title" :class="{ muted: r.is_lose }">{{ r.prize_name }}</span></span>
                    <span v-if="r.is_lose" class="tag">ハズレ</span>
                    <span v-if="r.is_pity" class="tag hot">天井</span>
                  </li>
                </ul>
                <div v-else-if="view(s).need || histBusy[slotKey(s.gacha_set_id, histTab as HistKind)] && !histRolls(s).length" class="sk sk-row" aria-busy="true"><span class="sr-only">読み込み中</span></div>
                <p v-else class="muted small">該当する記録はありません。</p>
                <button v-if="view(s).next != null" class="btn quiet more" type="button" :disabled="histBusy[slotKey(s.gacha_set_id, histTab as HistKind)]" @click="loadRolls(s, true)">もっと見る</button>
              </div>
            </template>
          </div>
        </details>
        <AdSlot v-if="total" name="end" variant="banner" :off="adsOff" />
      </div>
    </template>

    <RingTry ref="ringTry" />
    <p class="foot small"><RouterLink to="/">ガチャボックスで作成</RouterLink></p>
  </main>

  <aside v-if="!loading && !error && !archived && page?.total_files" class="rcv-bar hide-lg" aria-label="一括保存">
    <div class="rcv-bar-in">
      <button class="btn primary big block" type="button" :disabled="isBusy('saveAll')" :aria-busy="isBusy('saveAll')" @click="saveAll(() => api.downloadZip(token), page.total_files)"><Icon name="download" size="sm" />{{ isBusy('saveAll') ? '保存中…' : '一括保存' }}</button>
      <span class="xs muted num">ファイル {{ page.total_files.toLocaleString('ja-JP') }} 件<template v-if="page.total_size"> · {{ fmtSize(page.total_size) }}</template></span>
    </div>
  </aside>
  </div>
</template>

<style scoped>
.sk-pre { display: block; width: 30%; height: 16px; }
.sk-title { display: block; width: 45%; height: 32px; margin: 4px 0; }
.sk-sub { display: block; width: 65%; height: 16px; }
.sk-row { display: block; width: 100%; height: 20px; }
.nw { white-space: nowrap; }
.toc { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.toc-a { display: inline-flex; align-items: center; gap: var(--space-2); font-size: var(--text-sm); font-weight: 600; min-height: 44px; padding: 0 var(--space-3); border: 1px solid var(--color-input); border-radius: var(--radius-md); background: var(--color-card); color: var(--color-foreground); text-decoration: none; }
@media (hover: hover) and (pointer: fine) { .toc-a:hover { background: var(--color-muted); } }
.grp h2 { flex: 1 1 0; min-width: 0; font-size: var(--text-md); scroll-margin-top: var(--space-4); }
.grp h2:focus { outline: none; }
.gsave { flex: none; }
.rows li.playing { flex-wrap: wrap; }
.play { flex: none; min-height: 44px; }
.txt { overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.rates-rows li { min-height: 44px; }
.hset { display: grid; gap: var(--space-2); }
.hname { font-size: var(--text-md); }
.roll { min-height: 48px; }
.roll time { flex: none; width: 88px; }
.hset .more { width: 100%; }
.foot { margin: 0; text-align: center; }
.foot a { color: var(--color-muted-foreground); display: inline-flex; align-items: center; min-height: 44px; }
/* 縦のスマホ: 行の操作はアイコンだけにして、名前と本文の列を広く取る（#285） */
@media (max-width: 767px) and (orientation: portrait) {
  .rows li { gap: var(--space-2); }
  .rcv-content a.btn, .rcv-content .btn { min-width: 48px; }
  .aux-count { display: none; }
  .rcv-content .btn.play { padding: 0; }
  .play .lbl { display: none; }
}
@media (max-width: 379px) and (orientation: portrait) {
  .rcv-grp .rows .kind { display: none; }
}
/* 高さの低い横向き: 見出しと余白を詰めて、最初の画面に景品の行を出す（#284） */
@media (orientation: landscape) and (max-height: 500px) {
  .rcv-main { gap: var(--space-2); padding-top: var(--space-3); padding-bottom: var(--space-3); }
  .toc { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; }
  .toc-a { flex: none; }
  .aux-count { display: none; }
  .rcv-bar { padding-top: var(--space-2); padding-bottom: calc(var(--space-2) + env(safe-area-inset-bottom)); }
  .rcv-bar .btn.primary.big { min-height: 48px; }
}
</style>
