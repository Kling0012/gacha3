<script setup lang="ts">
import PasteRows from '../../components/PasteRows.vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import Rarity from '../../components/Rarity.vue'
import RateSim from '../../components/RateSim.vue'
import RateExamples from '../../components/RateExamples.vue'
import { weightsFor } from '../../domain/rateExamples.ts'
import FilePicker from '../../components/account/FilePicker.vue'
import LoadError from '../../components/account/LoadError.vue'
import MenuImage from '../../components/account/MenuImage.vue'
import { allFiles } from '../../domain/files.ts'
import { canAddPrizes, usedFileIds } from '../../domain/prizeImport.ts'
import { useWide } from '../../composables/wide.ts'
import { api, type FileItem, type GachaPrize, type GachaSet, type GachaSetPatch, type PrizeTag, type ServerPityRule } from '../../api/index.ts'
import { bundleProblem } from '../../domain/pt.ts'
import { fromServerSet } from '../../domain/rateSim.ts'
import { RARITY_PRESETS } from '../../domain/tags.ts'
import type { Bundle, PityType } from '../../domain/types.ts'
import { toast } from '../../toast.ts'
import { byRank, errText, modeLabel, num, optInt, rescale } from '../../components/account/util.ts'

const props = defineProps<{ pid: number; sid: number }>()
const router = useRouter()
const route = useRoute()

const g = ref<GachaSet | null>(null)
const tags = ref<PrizeTag[]>([])
const files = ref<FileItem[]>([])
const loadErr = ref<unknown>(null)
// PC（1024px 以上）は景品を表にして、選んだ景品を右で直す（設計案 見本 Q1）
const wide = useWide()
const selId = ref<number | null>(null)
const sel = computed(() => g.value?.prizes.find((p) => p.id === selId.value) ?? null)
const fileStock = (fid: number | null) => { if (!fid) return null; const f = files.value.find((x) => x.id === fid); return f ? f.stock_quantity : null }
const stockText = (fid: number | null) => { if (!fid) return '—'; const v = fileStock(fid); return v == null ? '無限' : v === 0 ? '在庫切れ' : String(v) }
const simSet = computed(() => (g.value ? fromServerSet(g.value, tags.value, fileStock) : null))
const outCount = computed(() => (g.value?.prizes ?? []).filter((p) => p.file_id && fileStock(p.file_id) === 0).length)
const weightSum = computed(() => (g.value?.prizes ?? []).reduce((a, p) => a + p.weight, 0))
function setWeight(p: GachaPrize, v: string) { const n = Math.max(0, Math.round(Number(v))); if (Number.isFinite(n) && n !== p.weight) void updatePrize(p, { weight: n }) }
const picking = ref<number | 'new' | null>(null) // ファイルの添付（行ごとに 1 つだけ開く）
// 仮置き（ファイル未設定）の景品だけに絞る。回す画面の「ファイル未設定の景品が N 個」から来たときは最初から絞る
const pendingCount = computed(() => (g.value?.prizes ?? []).filter((p) => p.is_pending).length)
const onlyPending = ref(route.query.pending === '1')
const prizesShown = computed(() => (g.value?.prizes ?? []).filter((p) => !onlyPending.value || p.is_pending))
watch(pendingCount, (n) => { if (!n) onlyPending.value = false })

async function reload() {
  try { g.value = await api.getSet(props.pid, props.sid) } catch (e) { toast(errText(e, '読み込めませんでした')) }
}
// 複製した先へ移ると同じ画面が使い回されるので、id が変わるたびに読み直す
watch(() => props.sid, async () => {
  g.value = null; picking.value = null; loadErr.value = null
  try {
    ;[g.value, tags.value, files.value] = await Promise.all([api.getSet(props.pid, props.sid), api.listTags(props.pid, props.sid), allFiles((q) => api.listFiles(props.pid, q))])
  } catch (e) { loadErr.value = e }
}, { immediate: true })

const sortedTags = computed(() => byRank(tags.value))
const tagMap = computed(() => new Map(tags.value.map((t) => [t.id, t])))
const fileMap = computed(() => new Map(files.value.map((f) => [f.id, f])))
const fmtRate = (n: number) => (n >= 10 ? n.toFixed(0) : n >= 1 ? n.toFixed(1) : n.toFixed(2)).replace(/\.0+$/, '')

// ---- ガチャ本体（変えたら送る。失敗したら元に戻して知らせる）
async function patch(body: GachaSetPatch) {
  try { g.value = await api.updateSet(props.pid, props.sid, body) } catch (e) { toast(errText(e, '保存できませんでした')); await reload() }
}
const val = (e: Event) => (e.target as HTMLInputElement).value

// ---- 景品
const LOSE = 'lose'
const tagValue = (p: GachaPrize) => (p.is_lose ? LOSE : p.tag_id ? String(p.tag_id) : '')
async function updatePrize(p: GachaPrize, body: Parameters<typeof api.updatePrize>[3], reloadAfter = true) {
  try { await api.updatePrize(props.pid, props.sid, p.id, body); if (reloadAfter) await reload() } catch (e) { toast(errText(e, '保存できませんでした')); await reload() }
}
function setTag(p: GachaPrize, v: string) {
  if (v === LOSE && p.file_id && !confirm(`ハズレにすると、付いているファイル「${fileName(p.file_id)}」が外れます。`)) { void reload(); return }
  void updatePrize(p, v === LOSE ? { is_lose: true, tag_id: null, file_id: null, lose_message: p.lose_message ?? loseMessage.value ?? null } : { is_lose: false, tag_id: v ? Number(v) : null })
  if (v === LOSE && p.file_id) toast('ハズレにして、ファイルを外しました')
}
function rename(p: GachaPrize, v: string) {
  if (v.trim() && v.trim() !== p.name) void updatePrize(p, { name: v.trim() })
}
async function removePrize(p: GachaPrize) {
  const body = { name: p.name, weight: p.weight, is_lose: p.is_lose, lose_message: p.lose_message, file_id: p.file_id, tag_id: p.tag_id }
  try {
    await api.removePrize(props.pid, props.sid, p.id)
    // 天井で名指ししていた景品は外す（サーバーには残らない id になるため）
    const before = g.value!.pity_rules
    const named = (r: (typeof before)[number]) => r.reward.kind === 'prize' && r.reward.prize_id === p.id
    const rules = before.filter((r) => !named(r))
    if (rules.length !== before.length) await patch({ pity_rules: rules })
    else await reload()
    // 元に戻すときは、名指ししていた天井も新しい景品の id で元の位置に戻す
    const undo = async () => {
      const np = await api.addPrize(props.pid, props.sid, body)
      if (rules.length !== before.length) {
        const now = [...g.value!.pity_rules]
        before.forEach((r, i) => { if (named(r)) now.splice(Math.min(i, now.length), 0, { ...r, reward: { ...r.reward, prize_id: np.id } } as typeof r) })
        await patch({ pity_rules: now })
      } else await reload()
    }
    toast(`「${p.name}」を消しました`, { label: '元に戻す', run: () => void undo().catch((e) => toast(errText(e, '戻せませんでした'))) })
  } catch (e) { toast(errText(e, '消せませんでした')) }
}

const fileName = (id: number | null) => (id ? fileMap.value.get(id)?.original_name ?? 'ファイル' : null)
function remember(f: FileItem) { if (!fileMap.value.has(f.id)) files.value = [f, ...files.value] }
async function attach(p: GachaPrize, f: FileItem | null) {
  if (f) remember(f)
  picking.value = null
  await updatePrize(p, { file_id: f?.id ?? null })
  toast(f ? `「${f.original_name}」を設定しました` : 'ファイルを外しました')
}

// 追加
const newTag = ref('')
const newName = ref('')
const addErr = ref('')
const nameInput = ref<HTMLInputElement>()
watch(sortedTags, (ts) => { if (!newTag.value && ts.length) newTag.value = String(ts[ts.length - 1].id) }, { immediate: true })
function newWeight(tagValue: string) {
  const ps = g.value?.prizes ?? []
  const same = ps.filter((p) => (tagValue === LOSE ? p.is_lose : String(p.tag_id) === tagValue))
  const pool = same.length ? same : ps
  return pool.length ? Math.max(1, Math.round(pool.reduce((s, p) => s + p.weight, 0) / pool.length)) : 100
}
const pasting = ref(false)
async function addMany(names: string[]) {
  const lose = newTag.value === LOSE
  pasting.value = true
  let done = 0
  try {
    for (const n of names) {
      await api.addPrize(props.pid, props.sid, { name: n, weight: newWeight(newTag.value), is_lose: lose, tag_id: lose || !newTag.value ? null : Number(newTag.value), file_id: null, lose_message: lose ? loseMessage.value ?? '残念…また来てね' : null })
      done++
    }
    toast(`${done} 件を追加しました`)
  } catch (e) { addErr.value = `${done} 件まで追加しました。${errText(e, '残りを追加できませんでした')}` } finally { pasting.value = false; await reload() }
}
// 景品管理のファイルをまとめて取り込む（2026-11-27 案 A）。レアリティは取り込みの欄で選んだ物
const used = computed(() => usedFileIds(g.value?.prizes ?? []))
const canAdd = computed(() => (g.value ? canAddPrizes(g.value) : false))
async function addFiles(fs: FileItem[]) {
  addErr.value = ''
  const lose = newTag.value === LOSE
  const tag_id = lose || !newTag.value ? null : Number(newTag.value)
  let done = 0
  const failed: string[] = []
  pasting.value = true
  try {
    for (const f of fs) {
      remember(f)
      try { await api.addPrize(props.pid, props.sid, { name: undefined, weight: newWeight(newTag.value), is_lose: false, tag_id, file_id: f.id, lose_message: null }); done++ } catch (e) { failed.push(`${f.original_name}: ${errText(e, '追加できませんでした')}`) }
    }
  } finally { pasting.value = false }
  picking.value = null
  await reload()
  if (done) toast(`${done} 件を追加しました`)
  if (failed.length) addErr.value = failed.join(' / ')
}
async function addPrize(f?: FileItem) {
  addErr.value = ''
  if (!f && !newName.value.trim()) { addErr.value = '名前を入れるか、ファイルを選んでください'; nameInput.value?.focus(); return }
  if (f) remember(f)
  const lose = newTag.value === LOSE
  try {
    await api.addPrize(props.pid, props.sid, { name: newName.value.trim() || undefined, weight: newWeight(newTag.value), is_lose: lose, tag_id: lose || !newTag.value ? null : Number(newTag.value), file_id: lose ? null : f?.id ?? null, lose_message: lose ? loseMessage.value ?? '残念…また来てね' : null })
    newName.value = ''
    picking.value = null
    await reload()
    nameInput.value?.focus()
  } catch (e) { addErr.value = errText(e, '追加できませんでした') }
}

// ---- レアリティごとの確率
const rarityRows = computed(() => {
  const ps = g.value?.prizes ?? []
  const rows: { key: string; name: string; color: string | null; count: number; pct: number }[] = []
  for (const t of sortedTags.value) {
    const mine = ps.filter((p) => !p.is_lose && p.tag_id === t.id)
    if (mine.length) rows.push({ key: String(t.id), name: t.name, color: t.color, count: mine.length, pct: mine.reduce((s, p) => s + (p.calculated_probability ?? 0), 0) })
  }
  const lose = ps.filter((p) => p.is_lose)
  if (lose.length) rows.push({ key: LOSE, name: 'ハズレ', color: null, count: lose.length, pct: lose.reduce((s, p) => s + (p.calculated_probability ?? 0), 0) })
  return rows
})
const round = (n: number) => Math.round(n * 100) / 100
async function setRarityRate(key: string, v: number) {
  if (!g.value || !Number.isFinite(v) || v < 0 || v > 100) { toast('0〜100 の % で入れてください'); await reload(); return }
  // 固定確率（レアリティの確率で決まる・他のガチャと共有）は、先にこのガチャだけ同じ確率の重みへ写す（D10）
  if (g.value.probability_mode === 'fixed') {
    try { g.value = await api.toWeight(props.pid, props.sid) } catch (e) { toast(errText(e, '保存できませんでした')); await reload(); return }
  }
  const ps = g.value.prizes
  const next = rescale(ps.map((p) => ({ weight: p.weight, mine: key === LOSE ? p.is_lose : !p.is_lose && String(p.tag_id) === key })), v)
  try {
    await Promise.all(ps.map((p, i) => (next[i] !== p.weight ? api.updatePrize(props.pid, props.sid, p.id, { weight: next[i] }) : null)))
  } catch (e) { toast(errText(e, '保存できませんでした')) }
  await reload()
}

// おすすめの例（#277）: 選んだ時だけ、段ごとの確率をまとめて入れる。段の中の比は保つ
const rateBusy = ref(false)
async function applyExample(pct: Map<string, number>) {
  if (!g.value || rateBusy.value) return
  rateBusy.value = true
  try {
    if (g.value.probability_mode === 'fixed') g.value = await api.toWeight(props.pid, props.sid)
    const ps = g.value.prizes
    const next = weightsFor(ps.map((p) => ({ weight: p.weight, row: p.is_lose ? LOSE : p.tag_id != null ? String(p.tag_id) : '' })), pct, 100)
    await Promise.all(ps.map((p, i) => (next[i] !== p.weight ? api.updatePrize(props.pid, props.sid, p.id, { weight: next[i] }) : null)))
    toast('確率を入れました')
  } catch (e) { toast(errText(e, '保存できませんでした')) } finally { rateBusy.value = false }
  await reload()
}

// ---- レアリティの管理
const presetLeft = computed(() => RARITY_PRESETS.filter((r) => !tags.value.some((t) => t.name === r.name)))
const newRarity = ref('')
const customName = ref('')
const customColor = ref('#64748b')
const tagErr = ref('')
async function tagCall<T>(f: () => Promise<T>) {
  tagErr.value = ''
  try { await f(); tags.value = await api.listTags(props.pid, props.sid); await reload() } catch (e) { tagErr.value = errText(e, 'レアリティを変えられませんでした') }
}
const topOrder = () => Math.max(-1, ...tags.value.map((t) => t.sort_order)) + 1
function addRarity() {
  const preset = RARITY_PRESETS.find((r) => r.name === newRarity.value)
  const name = preset ? preset.name : customName.value.trim()
  if (!name) { tagErr.value = '名前を入れてください'; return }
  void tagCall(async () => { await api.createTag(props.pid, { name, color: preset?.color ?? customColor.value, sort_order: topOrder(), gacha_set_id: props.sid }); newRarity.value = ''; customName.value = '' })
}
function moveTag(i: number, d: -1 | 1) {
  const a = sortedTags.value[i], b = sortedTags.value[i + d]
  if (!a || !b) return
  const [up, down] = d === -1 ? [a, b] : [b, a]
  const hi = Math.max(a.sort_order, b.sort_order), lo = Math.min(a.sort_order, b.sort_order)
  // 同じ sort_order の時も入れ替わるよう、上へ行く方を 1 大きく
  void tagCall(() => Promise.all([api.updateTag(props.pid, up.id, { sort_order: hi === lo ? hi + 1 : hi }), api.updateTag(props.pid, down.id, { sort_order: lo })]))
}
function delTag(t: PrizeTag) {
  if (!confirm(`レアリティ「${t.name}」を消します。この等級の景品は等級なしになります`)) return
  void tagCall(() => api.deleteTag(props.pid, t.id))
}

// ---- まとめ買い
const bundles = ref<Bundle[]>([])
watch(() => g.value?.bundles, (b) => { bundles.value = (b ?? []).map((x) => ({ ...x })) }, { immediate: true })
function saveBundles() {
  if (!g.value || bundles.value.some((b) => bundleProblem(b, g.value!.pt_per_roll))) return
  void patch({ bundles: bundles.value })
}
function addBundle() {
  if (!g.value || bundles.value.length >= 5 || g.value.pt_per_roll == null) return
  bundles.value.push({ rolls: 11, pt: g.value.pt_per_roll * 10 })
  saveBundles()
}

// ---- 天井（今の「残り全部確定」= pity_enabled + pity_count も、同じ並びの 1 つの形として見せる）
type UIType = PityType | 'all'
interface UIRule { type: UIType; n: number; quantity: number; reward: string; include_haipos?: boolean }
const PITY_TYPES: { v: UIType; label: string }[] = [
  { v: 'per_draw', label: '1 回 n 連以上で確定枠' },
  { v: 'every_n', label: 'n 連ごと' },
  { v: 'total_count', label: '累計 n 連で天井' },
  { v: 'total_pt', label: '累計 n pt で天井' },
  { v: 'all', label: '累計 n 連で残り全部確定' },
]
const rewardStr = (r: ServerPityRule) => (r.reward.kind === 'choice' ? 'choice' : r.reward.kind === 'prize' ? `p:${r.reward.prize_id}` : `t:${r.reward.tag_id}`)
const rules = ref<UIRule[]>([])
watch(g, (s) => {
  if (!s) return
  rules.value = s.pity_rules.map((r) => ({ type: r.type, n: r.n, quantity: r.quantity, reward: rewardStr(r), include_haipos: !!r.include_haipos }))
  if (s.pity_enabled && s.pity_count) rules.value.push({ type: 'all', n: s.pity_count, quantity: 1, reward: 'choice' })
}, { immediate: true })
const hasAll = computed(() => rules.value.some((r) => r.type === 'all'))
function pityProblem(r: UIRule): string | null {
  if (!Number.isInteger(r.n) || r.n < 1) return 'n は 1 以上'
  if (r.type === 'total_pt' && g.value?.pt_per_roll == null) return '1 回の pt が要ります'
  if (r.type === 'per_draw' && r.reward === 'choice') return '確定枠では交換を選べません'
  return null
}
function saveRules() {
  if (rules.value.some(pityProblem)) return
  const all = rules.value.find((r) => r.type === 'all')
  const pity_rules: ServerPityRule[] = rules.value.filter((r) => r.type !== 'all').map((r) => ({
    type: r.type as PityType, n: r.n, quantity: r.quantity, ...(r.type === 'per_draw' && r.include_haipos ? { include_haipos: true } : {}),
    reward: r.reward === 'choice' ? { kind: 'choice' } : r.reward.startsWith('p:') ? { kind: 'prize', prize_id: Number(r.reward.slice(2)) } : { kind: 'tag_at_least', tag_id: Number(r.reward.slice(2)) },
  }))
  void patch({ pity_rules, pity_enabled: !!all, pity_count: all ? all.n : null })
}
function addPity() {
  if (!g.value || rules.value.length >= 6) return
  const top = sortedTags.value.find((t) => g.value!.prizes.some((p) => p.tag_id === t.id && !p.is_lose))
  rules.value.push({ type: 'total_count', n: 100, quantity: 1, reward: top ? `t:${top.id}` : 'choice' })
  saveRules()
}
const pitySummary = computed(() => (rules.value.length ? `${rules.value.length} 件` : 'なし'))

// ---- 在庫（ファイルごと）
async function setStock(fid: number, v: string) {
  try { const f = await api.updateFileStock(props.pid, fid, v.trim() === '0' ? 0 : optInt(v)); files.value = files.value.map((x) => (x.id === f.id ? f : x)) } catch (e) { toast(errText(e, '在庫を変えられませんでした')) }
}
const withFile = computed(() => {
  const seen = new Set<number>()
  return (g.value?.prizes ?? []).filter((p) => p.file_id && !p.is_lose && !seen.has(p.file_id) && seen.add(p.file_id))
})

// ---- ハズレの言葉
const losePrizes = computed(() => (g.value?.prizes ?? []).filter((p) => p.is_lose))
const loseMessage = computed(() => losePrizes.value[0]?.lose_message ?? null)
async function setLoseMessage(v: string) {
  await Promise.all(losePrizes.value.map((p) => updatePrize(p, { lose_message: v.trim() || null }, false)))
  await reload()
}

async function copy() {
  try { const c = await api.copySet(props.pid, props.sid); toast(`「${c.name}」を作りました`); router.push(`/p/${props.pid}/g/${c.id}`) } catch (e) { toast(errText(e, '複製できませんでした')) }
}
async function finish() {
  if (!g.value || !confirm(`「${g.value.name}」を終えます。回せなくなります。受け取りリンクと記録はそのまま残ります`)) return
  try {
    await api.finishSet(props.pid, props.sid); await reload()
    toast('終えました', { label: '元に戻す', run: () => void api.reopenSet(props.pid, props.sid).then(reload).catch((e) => toast(errText(e, '戻せませんでした'))) })
  } catch (e) { toast(errText(e, '終えられませんでした')) }
}
async function reopen() {
  try { await api.reopenSet(props.pid, props.sid); await reload(); toast('回せるように戻しました') } catch (e) { toast(errText(e, '戻せませんでした')) }
}
async function del() {
  if (!g.value || !confirm(`「${g.value.name}」と引いた記録を消します`)) return
  try { await api.deleteSet(props.pid, props.sid); toast('消しました'); router.replace(`/p/${props.pid}/sets`) } catch (e) { toast(errText(e, '消せませんでした')) }
}
</script>

<template>
  <main id="main" class="page" :class="{ wide }" tabindex="-1">
    <header class="bar">
      <BackLink :to="`/p/${pid}/sets`" label="ガチャ設定へ" />
      <h1>{{ g?.name || 'ガチャ' }}</h1>
      <span v-if="g?.status === 'distributed'" class="badge">終了</span>
      <RouterLink v-else-if="g" class="btn primary" :to="`/p/${pid}/g/${sid}/run`"><Icon name="play" size="sm" />回す</RouterLink>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!g" class="stack" aria-busy="true" aria-label="読み込み中"><span class="sk h" /><span class="sk b" /></div>

    <div v-else class="stack">
      <div class="grid2 head">
        <label class="field">ガチャの名前
          <input :value="g.name" maxlength="60" autocomplete="off" @change="val($event).trim() && patch({ name: val($event).trim() })" />
        </label>
        <label class="field">1 回
          <span class="unit"><input class="pt" inputmode="numeric" :value="g.pt_per_roll ?? ''" placeholder="回数だけ" @change="patch({ pt_per_roll: optInt(val($event)) })" /><span>pt</span></span>
        </label>
      </div>

      <section class="section" aria-labelledby="prizes-h">
        <div class="row phead">
          <h2 id="prizes-h" class="grow">景品 <span class="num">{{ g.prizes.length }}</span></h2>
          <label v-if="pendingCount" class="check small"><input v-model="onlyPending" type="checkbox" />ファイル未設定だけ<span class="num muted">{{ pendingCount }}</span></label>
        </div>
        <div v-if="wide && g.prizes.length" class="q1">
          <div class="tablewrap">
            <table class="tbl">
              <caption class="sr-only">景品</caption>
              <thead><tr><th scope="col">レアリティ</th><th scope="col">景品</th><th scope="col">ファイル</th><th scope="col" class="r">重み</th><th scope="col" class="r">確率</th><th scope="col" class="r">在庫</th></tr></thead>
              <tbody>
                <tr v-for="p in prizesShown" :key="p.id" :class="{ on: selId === p.id }">
                  <td><Rarity v-if="p.tag_id && tagMap.get(p.tag_id)" :name="tagMap.get(p.tag_id)!.name" :color="tagMap.get(p.tag_id)!.color" /><span v-else-if="p.is_lose" class="small muted">ハズレ</span></td>
                  <td class="nm" :title="p.name"><button class="linkbtn" type="button" :aria-pressed="selId === p.id" @click="selId = selId === p.id ? null : p.id">{{ p.name }}</button></td>
                  <td class="small muted"><span v-if="p.is_pending" class="badge">未設定</span><template v-else>{{ p.is_lose ? (p.lose_message ?? '') : fileName(p.file_id) ?? '—' }}</template></td>
                  <td class="r num">{{ num(p.weight) }}</td>
                  <td class="r num">{{ fmtRate(p.calculated_probability ?? 0) }}%</td>
                  <td class="r num" :class="{ warn: p.file_id && fileStock(p.file_id) === 0 }">{{ stockText(p.file_id) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <aside class="detail" aria-labelledby="dt-h">
            <template v-if="sel">
              <h3 id="dt-h">{{ sel.name }}</h3>
              <label class="field">名前<input :value="sel.name" maxlength="80" autocomplete="off" @change="rename(sel, val($event))" /></label>
              <label class="field">レアリティ<select :value="tagValue(sel)" @change="setTag(sel, val($event))">
                <option v-if="!sel.is_lose && !sel.tag_id" value="">なし</option>
                <option v-for="t in sortedTags" :key="t.id" :value="String(t.id)">{{ t.name }}</option>
                <option :value="LOSE">ハズレ</option>
              </select></label>
              <div v-if="!sel.is_lose" class="field">ファイル
                <span class="row fl"><span class="grow small"><span v-if="sel.is_pending" class="badge">未設定</span><template v-else>{{ fileName(sel.file_id) ?? 'なし' }}</template></span>
                  <button class="btn quiet" type="button" :aria-expanded="picking === sel.id" :aria-controls="`pkd-${sel.id}`" @click="picking = picking === sel.id ? null : sel.id">{{ sel.file_id ? '変更' : '設定' }}</button></span>
              </div>
              <div v-if="picking === sel.id" :id="`pkd-${sel.id}`" class="stack">
                <FilePicker :pid="pid" :label="`${sel.name} のファイル`" @pick="attach(sel, $event)" />
                <button v-if="sel.file_id" class="btn quiet danger" type="button" @click="attach(sel, null)">ファイルを外す</button>
              </div>
              <label class="field">重み<input :value="sel.weight" inputmode="numeric" @change="setWeight(sel, val($event))" /></label>
              <label v-if="sel.file_id" class="field">ファイルの在庫<input :value="fileStock(sel.file_id) ?? ''" inputmode="numeric" placeholder="無限" @change="setStock(sel.file_id!, val($event))" /></label>
              <p class="small muted num">確率 {{ fmtRate(sel.calculated_probability ?? 0) }}%</p>
              <button class="btn quiet danger start" type="button" @click="removePrize(sel); selId = null"><Icon name="trash" size="sm" />消す</button>
            </template>
            <p v-else id="dt-h" class="small muted">景品を選ぶと、ここで直せます</p>
          </aside>
        </div>
        <ul class="list">
          <template v-for="p in (wide ? [] : prizesShown)" :key="p.id">
            <li class="prize">
              <div class="line">
                <select class="tag" :value="tagValue(p)" :aria-label="`${p.name} のレアリティ`" :style="{ '--c': p.tag_id ? tagMap.get(p.tag_id)?.color ?? undefined : undefined }" @change="setTag(p, val($event))">
                  <option v-if="!p.is_lose && !p.tag_id" value="">なし</option>
                  <option v-for="t in sortedTags" :key="t.id" :value="String(t.id)">{{ t.name }}</option>
                  <option :value="LOSE">ハズレ</option>
                </select>
                <input :value="p.name" class="inline grow" maxlength="80" :aria-label="`景品の名前（${p.name}）`" @change="rename(p, val($event))" />
                <span class="rate muted num small">{{ fmtRate(p.calculated_probability ?? 0) }}%</span>
                <button class="btn icon quiet" type="button" :aria-label="`${p.name} を消す`" @click="removePrize(p)"><Icon name="x" /></button>
              </div>
              <button v-if="!p.is_lose" class="btn quiet attach" :class="{ none: !p.file_id }" type="button" :aria-expanded="picking === p.id" :aria-controls="`pk-${p.id}`"
                :aria-label="`${p.name} のファイル: ${fileName(p.file_id) ?? (p.is_pending ? '未設定' : 'なし')}`" @click="picking = picking === p.id ? null : p.id">
                <Icon :name="p.file_id ? 'file' : 'plus'" size="sm" /><span class="fname">{{ fileName(p.file_id) ?? 'ファイル' }}</span><span v-if="p.is_pending" class="badge" aria-hidden="true">未設定</span>
              </button>
            </li>
            <li v-if="picking === p.id" :id="`pk-${p.id}`" class="pick-row">
              <FilePicker :pid="pid" :label="`${p.name} のファイル`" @pick="attach(p, $event)" />
              <button v-if="p.file_id" class="btn quiet danger" type="button" @click="attach(p, null)">ファイルを外す</button>
            </li>
          </template>
          <li v-if="!canAdd" class="locked item">
            <span class="grow small muted">回したガチャには景品を追加できません</span>
            <button class="btn" type="button" @click="copy"><Icon name="copy" size="sm" />複製して追加</button>
          </li>
          <li v-else>
            <form class="prize add" novalidate @submit.prevent="addPrize()">
              <div class="line">
                <select v-model="newTag" class="tag" aria-label="追加する景品のレアリティ" :style="{ '--c': tagMap.get(Number(newTag))?.color ?? undefined }">
                  <option v-for="t in sortedTags" :key="t.id" :value="String(t.id)">{{ t.name }}</option>
                  <option :value="LOSE">ハズレ</option>
                </select>
                <input ref="nameInput" v-model="newName" class="inline grow" maxlength="80" placeholder="景品を追加…" aria-label="追加する景品の名前" enterkeyhint="done" aria-describedby="add-err" @input="addErr = ''" />
                <button class="btn quiet" type="submit">追加</button>
              </div>
              <button v-if="newTag !== LOSE" class="btn quiet attach none" type="button" :aria-expanded="picking === 'new'" aria-controls="pk-new" @click="picking = picking === 'new' ? null : 'new'">
                <Icon name="file" size="sm" />ファイルから追加
              </button>
            </form>
            <PasteRows :existing="(g?.prizes ?? []).map((p) => p.name)" :busy="pasting" @add="addMany" />
          </li>
          <li v-if="canAdd && picking === 'new'" id="pk-new" class="pick-row">
            <label v-if="sortedTags.length" class="field imp-tag">レアリティ<select v-model="newTag">
              <option v-for="t in sortedTags" :key="t.id" :value="String(t.id)">{{ t.name }}</option>
            </select></label>
            <FilePicker :pid="pid" label="追加する景品のファイル" multiple :exclude="used" @pick="addPrize($event)" @pick-many="addFiles" />
          </li>
        </ul>
        <p id="add-err" class="err" role="alert"><template v-if="addErr"><Icon name="alert" size="sm" />{{ addErr }}</template></p>
        <footer v-if="wide" class="statusbar num" :class="{ still: picking != null }" aria-label="ガチャの状態">
          <span>景品 {{ num(g.prizes.length) }}</span><span>重みの合計 {{ num(weightSum) }}</span>
          <span :class="{ warn: outCount }">在庫切れ {{ num(outCount) }}</span><span v-if="g.pt_per_roll != null">1回 {{ num(g.pt_per_roll) }}pt</span>
        </footer>
      </section>

      <section v-if="rarityRows.length" class="section" aria-labelledby="rate-h">
        <h2 id="rate-h">確率</h2>
        <ul class="list">
          <li v-for="r in rarityRows" :key="r.key" class="item">
            <span class="grow"><Rarity v-if="r.color" :name="r.name" :color="r.color" /><span v-else class="chip">{{ r.name }}</span></span>
            <span class="muted small num">{{ r.count }} 個</span>
            <span class="unit rate-in"><input class="pt" inputmode="decimal" :value="round(r.pct)" :aria-label="`${r.name} の確率`" @change="setRarityRate(r.key, Number(val($event)))" /><span>%</span></span>
          </li>
        </ul>
        <RateExamples v-if="g.can_edit" :rows="rarityRows" :busy="rateBusy" @apply="applyExample" />
      </section>

      <div class="folds">
        <details class="fold">
          <summary>レアリティ<span class="val">{{ sortedTags.map((t) => t.name).join(' ') || 'なし' }}</span></summary>
          <div class="body">
            <ul class="list">
              <li v-for="(t, i) in sortedTags" :key="t.id" class="tagrow">
                <input type="color" class="color" :value="t.color ?? '#64748b'" :aria-label="`${t.name} の色`" @change="tagCall(() => api.updateTag(pid, t.id, { color: val($event) }))" />
                <input :value="t.name" class="inline grow" maxlength="20" :aria-label="`レアリティの名前（${t.name}）`" @change="val($event).trim() && tagCall(() => api.updateTag(pid, t.id, { name: val($event).trim() }))" />
                <button class="btn icon quiet" type="button" :disabled="i === 0" :aria-label="`${t.name} を上へ`" @click="moveTag(i, -1)"><Icon name="arrowUp" /></button>
                <button class="btn icon quiet" type="button" :disabled="i === sortedTags.length - 1" :aria-label="`${t.name} を下へ`" @click="moveTag(i, 1)"><Icon name="arrowDown" /></button>
                <button class="btn icon quiet" type="button" :aria-label="`${t.name} を消す`" @click="delTag(t)"><Icon name="trash" /></button>
              </li>
            </ul>
            <form class="stack add-tag" novalidate @submit.prevent="addRarity">
              <label class="field">追加するレアリティ
                <select v-model="newRarity">
                  <option v-for="r in presetLeft" :key="r.name" :value="r.name">{{ r.name }}</option>
                  <option value="">自分で決める</option>
                </select>
              </label>
              <div v-if="!newRarity" class="row">
                <label class="field grow">名前<input v-model="customName" maxlength="20" autocomplete="off" /></label>
                <label class="field">色<input v-model="customColor" type="color" class="color" /></label>
              </div>
              <button class="btn" type="submit"><Icon name="plus" size="sm" />レアリティを追加</button>
            </form>
            <p class="err" role="alert"><template v-if="tagErr"><Icon name="alert" size="sm" />{{ tagErr }}</template></p>
          </div>
        </details>

        <details class="fold">
          <summary>まとめ買い<span class="val num">{{ g.bundles.map((b) => `${b.rolls}連 ${num(b.pt)}pt`).join('、') || 'なし' }}</span></summary>
          <div class="body">
            <div v-for="(b, i) in bundles" :key="i" class="bundle">
              <div class="row">
                <span class="unit grow"><input class="pt" inputmode="numeric" :value="b.rolls" :aria-label="`まとめ買い ${i + 1} の連数`" :aria-invalid="!!bundleProblem(b, g.pt_per_roll)" :aria-describedby="`bd-${i}`"
                  @change="b.rolls = Math.floor(Number(val($event)) || 0); saveBundles()" /><span>連</span></span>
                <span class="unit grow"><input class="pt" inputmode="numeric" :value="b.pt" :aria-label="`まとめ買い ${i + 1} の pt`" :aria-invalid="!!bundleProblem(b, g.pt_per_roll)" :aria-describedby="`bd-${i}`"
                  @change="b.pt = Math.floor(Number(val($event)) || 0); saveBundles()" /><span>pt</span></span>
                <button class="btn icon quiet" type="button" :aria-label="`まとめ買い ${i + 1} を消す`" @click="bundles.splice(i, 1); saveBundles()"><Icon name="x" /></button>
              </div>
              <p :id="`bd-${i}`" class="err">{{ bundleProblem(b, g.pt_per_roll) ?? '' }}</p>
            </div>
            <button class="btn quiet add-btn" type="button" :disabled="bundles.length >= 5 || g.pt_per_roll == null" @click="addBundle">まとめ買いを追加</button>
          </div>
        </details>

        <details class="fold">
          <summary>配ポス特典<span class="val num">{{ g.haipos_free_rolls ? `${g.haipos_free_rolls}回無料` : 'なし' }}</span></summary>
          <div class="body">
            <label class="field">1 人 1 回だけ無料で引ける回数
              <span class="unit"><input class="pt" inputmode="numeric" :value="g.haipos_free_rolls ?? ''" placeholder="なし" @change="patch({ haipos_free_rolls: optInt(val($event)) })" /><span>回</span></span>
            </label>
          </div>
        </details>

        <details class="fold">
          <summary>コンプ<span class="val num">{{ g.comp_pt != null ? `${num(g.comp_pt)}pt` : 'なし' }}</span></summary>
          <div class="body">
            <label class="field">当たりを全部 1 個ずつ
              <span class="unit"><input class="pt" inputmode="numeric" :value="g.comp_pt ?? ''" placeholder="なし" @change="patch({ comp_pt: optInt(val($event)) })" /><span>pt</span></span>
            </label>
          </div>
        </details>

        <details class="fold">
          <summary>天井<span class="val">{{ pitySummary }}</span></summary>
          <div class="body">
            <fieldset v-for="(r, i) in rules" :key="i" class="pity">
              <legend class="sr-only">天井 {{ i + 1 }}</legend>
              <select v-model="r.type" :aria-label="`天井 ${i + 1} の形`" @change="saveRules">
                <option v-for="t in PITY_TYPES" :key="t.v" :value="t.v" :disabled="t.v === 'all' && hasAll && r.type !== 'all'">{{ t.label }}</option>
              </select>
              <div class="row">
                <span class="unit grow"><input class="pt" inputmode="numeric" :value="r.n" :aria-label="`天井 ${i + 1} の n`" :aria-invalid="!!pityProblem(r)" :aria-describedby="`pt-${i}`"
                  @change="r.n = Math.floor(Number(val($event)) || 0); saveRules()" /><span>{{ r.type === 'total_pt' ? 'pt' : '連' }}</span></span>
                <template v-if="r.type !== 'all'">
                  <select v-model="r.reward" class="grow" :aria-label="`天井 ${i + 1} で出す物`" @change="saveRules">
                    <option v-for="t in sortedTags" :key="t.id" :value="`t:${t.id}`">{{ t.name }} 以上</option>
                    <option v-for="p in g.prizes.filter((p) => !p.is_lose)" :key="p.id" :value="`p:${p.id}`">{{ p.name }}</option>
                    <option value="choice" :disabled="r.type === 'per_draw'">好きな物と交換</option>
                  </select>
                  <select v-model.number="r.quantity" class="qty" :aria-label="`天井 ${i + 1} の個数`" @change="saveRules">
                    <option v-for="q in 10" :key="q" :value="q">×{{ q }}</option>
                  </select>
                </template>
                <span v-else class="grow small muted">まだ出ていない当たりを全部</span>
                <button class="btn icon quiet" type="button" :aria-label="`天井 ${i + 1} を消す`" @click="rules.splice(i, 1); saveRules()"><Icon name="x" /></button>
              </div>
              <p :id="`pt-${i}`" class="err">{{ pityProblem(r) ?? '' }}</p>
              <details v-if="r.type === 'per_draw' && g.haipos_free_rolls" class="ropt">
                <summary>細かい設定<span class="val">{{ r.include_haipos ? '配ポスも数える' : '' }}</span></summary>
                <label class="check"><input v-model="r.include_haipos" type="checkbox" @change="saveRules" /><span class="grow">配ポスの無料分も連数に入れる</span></label>
              </details>
            </fieldset>
            <button class="btn quiet add-btn" type="button" :disabled="rules.length >= 6" @click="addPity">天井を追加</button>
          </div>
        </details>

        <details class="fold">
          <summary>引き方・在庫<span class="val">{{ modeLabel(g.draw_mode) }}</span></summary>
          <div class="body">
            <fieldset class="seg" aria-label="引き方">
              <label><input type="radio" name="draw-mode" value="repeatable" :checked="g.draw_mode === 'repeatable'" @change="patch({ draw_mode: 'repeatable' })" />重複あり</label>
              <label><input type="radio" name="draw-mode" value="exhaustible_target" :checked="g.draw_mode === 'exhaustible_target'" @change="patch({ draw_mode: 'exhaustible_target' })" />引切・1 人</label>
              <label><input type="radio" name="draw-mode" value="exhaustible_set" :checked="g.draw_mode === 'exhaustible_set'" @change="patch({ draw_mode: 'exhaustible_set' })" />引切・全体</label>
            </fieldset>
            <ul v-if="withFile.length" class="list">
              <li v-for="p in withFile" :key="p.id" class="item">
                <span class="grow"><span class="title">{{ p.name }}</span><span class="sub">{{ fileName(p.file_id) }}</span></span>
                <span class="unit stock"><input class="pt" inputmode="numeric" :value="fileMap.get(p.file_id!)?.stock_quantity ?? ''" placeholder="無制限" :aria-label="`${p.name} の在庫`"
                  @change="setStock(p.file_id!, val($event))" /><span>個</span></span>
              </li>
            </ul>
            <p v-else class="small muted">在庫はファイルを設定した景品ごとに決められます</p>
          </div>
        </details>

        <details class="fold">
          <summary>排出率の公開<span class="val">{{ g.show_rates ? '受け取りページに出す' : '出さない' }}</span></summary>
          <div class="body">
            <label class="check"><input type="checkbox" :checked="g.show_rates" @change="patch({ show_rates: ($event.target as HTMLInputElement).checked })" /><span class="grow">受け取りページに排出率を出す</span></label>
          </div>
        </details>

        <RateSim v-if="simSet" :gacha="simSet.gacha" :tags="simSet.tags" />

        <details class="fold">
          <summary>説明<span class="val">{{ g.description ? '' : 'なし' }}</span></summary>
          <div class="body">
            <label class="field">公開ページに出す説明
              <textarea :value="g.description ?? ''" rows="3" maxlength="1000" @change="patch({ description: (($event.target as HTMLTextAreaElement).value).trim() || null })" />
            </label>
          </div>
        </details>

        <details v-if="losePrizes.length" class="fold">
          <summary>ハズレ<span class="val">{{ loseMessage ?? 'なし' }}</span></summary>
          <div class="body">
            <label class="field">ハズレの時の言葉
              <input :value="loseMessage ?? ''" maxlength="80" autocomplete="off" @change="setLoseMessage(val($event))" />
            </label>
          </div>
        </details>

        <MenuImage :g="g" :tags="tags" :files="fileMap" />
      </div>

      <div class="grid2 foot">
        <button class="btn quiet" type="button" @click="copy"><Icon name="copy" size="sm" />複製</button>
        <button v-if="g.status === 'distributed'" class="btn quiet" type="button" @click="reopen">回せるように戻す</button>
        <button v-else class="btn quiet" type="button" @click="finish">このガチャを終える</button>
        <button class="btn quiet danger" type="button" @click="del"><Icon name="trash" size="sm" />このガチャを消す</button>
      </div>
    </div>
  </main>
</template>

<style scoped>
.phead { align-items: center; gap: var(--space-3); }
.phead .check { display: inline-flex; align-items: center; gap: var(--space-2); min-height: 44px; }
.attach .badge { margin-left: var(--space-2); }
.q1 { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: var(--space-4); align-items: start; margin-bottom: var(--space-3); }
.detail { position: sticky; top: 72px; display: grid; gap: var(--space-3); padding: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-md); }
.detail h3 { margin: 0; font-size: var(--text-md); overflow-wrap: anywhere; }
.detail .fl { align-items: center; gap: var(--space-2); }
.detail .start { justify-self: start; }
.linkbtn { padding: 0; border: 0; background: none; color: inherit; font: inherit; font-weight: 600; text-align: left; text-decoration: underline; cursor: pointer; }
.head { grid-template-columns: 1fr 120px; padding-top: 8px; }
@media (max-width: 299px) { .head { grid-template-columns: 1fr; } }
.sk.h { display: block; height: 72px; }
.sk.b { display: block; height: 320px; }
.prize { display: grid; gap: 0; padding: 4px 4px 4px 8px; }
.line { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-1); min-height: 52px; }
.line .grow { flex-basis: 96px; }
.line .grow { flex: 1; min-width: 0; }
.tag { width: 88px; flex: none; min-height: 44px; padding: 0 6px 0 22px; font-size: var(--text-sm); font-weight: 600; border-color: transparent; background: radial-gradient(circle at 11px 50%, var(--c, var(--color-muted-foreground)) 4px, transparent 4.5px) var(--color-muted); }
.rate { width: 44px; text-align: right; flex: none; }
.attach { justify-self: start; min-height: 44px; max-width: 100%; margin-left: 88px; font-size: var(--text-sm); color: var(--color-foreground); }
.attach.none { color: var(--color-foreground); }
.fname { overflow: hidden; text-overflow: ellipsis; }
.pick-row { display: grid; gap: var(--space-2); padding: var(--space-3); background: var(--color-muted); }
.rate-in { width: 104px; }
.locked { gap: var(--space-3); flex-wrap: wrap; }
.imp-tag { max-width: 240px; }
/* 取り込みの一覧を開いている間は下に張り付けない（一覧に重なるため） */
.statusbar.still { position: static; }
.rate-in input, .stock input { min-height: 40px; }
.stock { width: 120px; flex: none; }
.add { background: var(--color-muted); }
.add .tag { background-color: var(--color-card); }
.tagrow { display: flex; align-items: center; gap: var(--space-1); padding: 4px 4px 4px 8px; }
.tagrow .grow { flex: 1; min-width: 0; }
.color { width: 44px; min-height: 44px; padding: 2px; flex: none; }
.add-tag { gap: var(--space-2); }
.bundle { display: grid; gap: 4px; }
.pity { display: grid; gap: 8px; margin: 0; padding: 10px; border: 1px solid var(--color-border); border-radius: var(--radius-lg); min-width: 0; }
.pity .qty { width: 72px; flex: none; }
.add-btn { justify-self: start; }
.foot { margin-top: var(--space-4); }
.ropt > summary { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; font-size: var(--text-sm); font-weight: 600; color: var(--color-muted-foreground); cursor: pointer; }
.ropt .val { margin-left: auto; font-weight: 400; }
.ropt .check { display: flex; align-items: center; gap: var(--space-3); min-height: 44px; }
</style>
