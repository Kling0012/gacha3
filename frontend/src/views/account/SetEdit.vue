<script setup lang="ts">
import PasteRows from '../../components/PasteRows.vue'
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import Rarity from '../../components/Rarity.vue'
import RateSim from '../../components/RateSim.vue'
import RateExamples from '../../components/RateExamples.vue'
import { weightsFor } from '../../domain/rateExamples.ts'
import FilePicker from '../../components/account/FilePicker.vue'
import LoadError from '../../components/account/LoadError.vue'
import MenuImage from '../../components/account/MenuImage.vue'
import PrizeOverrides from '../../components/account/PrizeOverrides.vue'
import { allFiles } from '../../domain/files.ts'
import { canAddPrizes, prizeUndo, usedFileIds } from '../../domain/prizeImport.ts'
import { api, type FileItem, type GachaPrize, type GachaSet, type GachaSetPatch, type PrizeTag, type ServerPityRule } from '../../api/index.ts'
import { bundleProblem } from '../../domain/pt.ts'
import { fromServerSet } from '../../domain/rateSim.ts'
import { RARITY_PRESETS } from '../../domain/tags.ts'
import type { Bundle, PityType } from '../../domain/types.ts'
import { toast } from '../../toast.ts'
import { useFocusReturn, type FocusTarget } from '../../composables/focusReturn.ts'
import { byRank, errText, modeLabel, num, optInt, pityToResync, rescale, statusLabel } from '../../components/account/util.ts'

const props = defineProps<{ pid: number; sid: number }>()
const router = useRouter()
const route = useRoute()

const g = ref<GachaSet | null>(null)
const tags = ref<PrizeTag[]>([])
const files = ref<FileItem[]>([])
const loadErr = ref<unknown>(null)
// 新しいデザイン（docs/design/mock の viewGacha、2026-11-28）: 左に「景品と排出率」、右に天井・排出率の目安・設定・置き場所。
// 景品は等級ごとにまとめ、押した景品だけその下で編集する
const selId = ref<number | null>(null)
const sel = computed(() => g.value?.prizes.find((p) => p.id === selId.value) ?? null)
const fileStock = (fid: number | null) => { if (!fid) return null; const f = files.value.find((x) => x.id === fid); return f ? f.stock_quantity : null }
const stockText = (fid: number | null) => { if (!fid) return '—'; const v = fileStock(fid); return v == null ? '無制限' : v === 0 ? '在庫切れ' : String(v) }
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
const q = ref('')
const closed = ref(new Set<string>())
function onToggle(key: string, e: Event) { if (q.value.trim()) return; const s = new Set(closed.value); if ((e.target as HTMLDetailsElement).open) s.delete(key); else s.add(key); closed.value = s }
const adding = ref(false)
const addPrizeBtn = ref<HTMLButtonElement>()
const addFileBtn = ref<HTMLButtonElement>()
const addFilePanel = ref<HTMLDivElement>()
const bulkOpen = ref(false)
// 「等級を編集」: 右の設定のカードのレアリティの欄を開いて移る
const tagsFold = ref<HTMLDetailsElement>()
function openTags() { const d = tagsFold.value; if (!d) return; d.open = true; d.scrollIntoView({ block: 'start' }); d.querySelector('summary')?.focus() }
const evName = ref('')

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
api.getProject(props.pid).then((p) => { evName.value = p.name }).catch(() => {})
// 「新しく取った景品だけ送る」（#385）は Bot をつないだ配信者にだけ出す
const discordOn = ref(false)
api.discordState().then((s) => { discordOn.value = s.enabled && !!s.guilds?.length }).catch(() => {})

const sortedTags = computed(() => byRank(tags.value))
const tagMap = computed(() => new Map(tags.value.map((t) => [t.id, t])))
const fileMap = computed(() => new Map(files.value.map((f) => [f.id, f])))
const fmtRate = (n: number) => (n >= 10 ? n.toFixed(0) : n >= 1 ? n.toFixed(1) : n.toFixed(2)).replace(/\.0+$/, '')
const priceText = computed(() => (g.value ? [g.value.pt_per_roll != null ? `1 回 ${num(g.value.pt_per_roll)}pt` : '1 回の pt 未設定', ...g.value.bundles.map((b) => `${b.rolls}連 ${num(b.pt)}pt`)].join(' · ') : ''))
const hasWin = computed(() => (g.value?.prizes ?? []).some((p) => !p.is_lose))
// 等級ごとのまとまり（等級の高い順・等級なし・ハズレ）。検索の時は当たったまとまりだけ開いて見せる
const groups = computed(() => {
  const ps = prizesShown.value
  const word = q.value.trim().toLowerCase()
  return [
    ...sortedTags.value.map((t) => ({ key: String(t.id), name: t.name, color: t.color, lose: false, list: ps.filter((p) => !p.is_lose && p.tag_id === t.id) })),
    { key: 'none', name: null, color: null, lose: false, list: ps.filter((p) => !p.is_lose && !(p.tag_id && tagMap.value.has(p.tag_id))) },
    { key: LOSE, name: null, color: null, lose: true, list: ps.filter((p) => p.is_lose) },
  ].filter((x) => x.list.length).map((x) => ({ ...x, pct: x.list.reduce((a, p) => a + (p.calculated_probability ?? 0), 0), hits: word ? x.list.filter((p) => p.name.toLowerCase().includes(word)) : x.list }))
    .filter((x) => !word || x.hits.length)
})
const subText = (p: GachaPrize) => (p.is_lose ? `メッセージ「${p.lose_message ?? ''}」` : p.is_pending ? 'ファイル未設定' : `${fileName(p.file_id) ?? 'ファイルなし'}${p.file_id ? ` · 在庫 ${stockText(p.file_id)}` : ''}`)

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
  if (v === LOSE && p.file_id && !confirm(`ハズレにすると、付いているファイル「${fileName(p.file_id)}」が解除されます。`)) { void reload(); return }
  void updatePrize(p, v === LOSE ? { is_lose: true, tag_id: null, file_id: null, lose_message: p.lose_message ?? loseMessage.value ?? null } : { is_lose: false, tag_id: v ? Number(v) : null })
  if (v === LOSE && p.file_id) toast('ハズレにして、ファイルを解除しました')
}
// ピックアップの倍率（#381）。サーバーは百分率で 150・200・300・500 だけ受け付ける
const PICKUP_RATES = [150, 200, 300, 500]
const pickupLabel = (r: number) => `${r / 100} 倍`
const checked = (e: Event) => (e.target as HTMLInputElement).checked
function rename(p: GachaPrize, v: string) {
  if (v.trim() && v.trim() !== p.name) void updatePrize(p, { name: v.trim() })
}
async function removePrize(p: GachaPrize) {
  // 元に戻す時に同じ景品になるよう、仮置き（ファイル未設定）・説明・ピックアップ・コンプの設定も控える（#496）
  const body = prizeUndo(p)
  try {
    // メンバーごとのファイルは景品と一緒に消えるので、元に戻せるように先に控える（#383）
    const own = p.is_lose ? [] : await api.listPrizeOverrides(props.pid, props.sid, p.id)
    await api.removePrize(props.pid, props.sid, p.id)
    // 天井で名指ししていた景品は外す（サーバーには残らない id になるため）
    const before = g.value!.pity_rules
    const named = (r: (typeof before)[number]) => r.reward.kind === 'prize' && r.reward.prize_id === p.id
    const rules = before.filter((r) => !named(r))
    if (rules.length !== before.length) await patch({ pity_rules: rules })
    else await reload()
    // 元に戻すときは、名指ししていた天井も新しい景品の id で元の位置に戻す
    const undo = async () => {
      const np = await api.addPrize(props.pid, props.sid, body.create)
      if (body.patch) await api.updatePrize(props.pid, props.sid, np.id, body.patch)
      if (rules.length !== before.length) {
        const now = [...g.value!.pity_rules]
        before.forEach((r, i) => { if (named(r)) now.splice(Math.min(i, now.length), 0, { ...r, reward: { ...r.reward, prize_id: np.id } } as typeof r) })
        await patch({ pity_rules: now })
      } else await reload()
      for (const o of own) await api.setPrizeOverride(props.pid, props.sid, np.id, o.target_id, o.file_id)
    }
    toast(`「${p.name}」を削除しました`, { label: '元に戻す', run: () => void undo().catch((e) => toast(errText(e, '戻せませんでした'))) })
  } catch (e) { toast(errText(e, '削除できませんでした')) }
}

// 表示の並び（#275）: 同じ等級の中で隣と入れ替え、全部の景品の並びを送る。抽選済みでも通る
async function movePrize(list: GachaPrize[], p: GachaPrize, d: -1 | 1) {
  const q = list[list.indexOf(p) + d]
  if (!g.value || !q) return
  const ids = g.value.prizes.map((x) => x.id)
  const i = ids.indexOf(p.id), j = ids.indexOf(q.id)
  ;[ids[i], ids[j]] = [ids[j], ids[i]]
  try { g.value = await api.reorderPrizes(props.pid, props.sid, ids) } catch (e) { toast(errText(e, '並べ替えられませんでした')); await reload() }
  // 行が動いても押した側のボタンに戻す（端まで来たら反対側）
  await nextTick()
  const btn = (k: string) => document.getElementById(`mv-${k}-${p.id}`) as HTMLButtonElement | null
  const at = btn(d < 0 ? 'up' : 'dn')
  ;(at && !at.disabled ? at : btn(d < 0 ? 'dn' : 'up'))?.focus()
}

const fileName = (id: number | null) => (id ? fileMap.value.get(id)?.original_name ?? 'ファイル' : null)
function remember(f: FileItem) { if (!fileMap.value.has(f.id)) files.value = [f, ...files.value] }
// 抽選したガチャで在庫が絡むファイルの差し替え（サーバーが断る、#275）を選んだ景品。その行に案内と「複製して調整」を出す
const stockLocked = ref<number | null>(null)
async function attach(p: GachaPrize, f: FileItem | null) {
  if (f) remember(f)
  const { restoreFocus } = useFocusReturn(
    () => document.getElementById(`pk-btn-${p.id}`),
    {
      panel: () => document.getElementById(`pk-${p.id}`),
      fallbacks: [() => document.getElementById(`pr-btn-${p.id}`), addPrizeBtn],
    },
  )
  picking.value = null
  await restoreFocus()
  if (f && !g.value?.can_edit && p.file_id && p.file_id !== f.id && (fileStock(p.file_id) != null || f.stock_quantity != null)) { stockLocked.value = p.id; return }
  stockLocked.value = null
  await updatePrize(p, { file_id: f?.id ?? null })
  await restoreFocus()
  toast(f ? `「${f.original_name}」を設定しました` : 'ファイルを解除しました')
}
function deletePrize(group: (typeof groups.value)[number], p: GachaPrize) {
  const idx = group.hits.findIndex((item) => item.id === p.id)
  const nextId = idx >= 0 && idx + 1 < group.hits.length ? group.hits[idx + 1].id : null
  const prevId = idx > 0 ? group.hits[idx - 1].id : null
  const gIdx = groups.value.findIndex((gr) => gr.key === group.key)
  const nextGroupKey = gIdx >= 0 && gIdx + 1 < groups.value.length ? groups.value[gIdx + 1].key : null
  const prevGroupKey = gIdx > 0 ? groups.value[gIdx - 1].key : null

  const targets: FocusTarget[] = []
  if (nextId != null) targets.push(() => document.getElementById(`pr-btn-${nextId}`))
  if (prevId != null) targets.push(() => document.getElementById(`pr-btn-${prevId}`))
  if (group.hits.length > 1) targets.push(() => document.getElementById(`grp-sum-${group.key}`))
  if (nextGroupKey != null) targets.push(() => document.getElementById(`grp-sum-${nextGroupKey}`))
  if (prevGroupKey != null) targets.push(() => document.getElementById(`grp-sum-${prevGroupKey}`))
  targets.push(addPrizeBtn)

  const [primary, ...fallbacks] = targets
  const { restoreFocus } = useFocusReturn(primary, {
    panel: () => document.getElementById(`pe-${p.id}`),
    fallbacks,
  })
  selId.value = null
  void restoreFocus()
  void removePrize(p)
}

// 追加
const newTag = ref('')
const newName = ref('')
const addErr = ref('')
const nameInput = ref<HTMLInputElement>()
const { restoreFocus: restoreAddFileFocus } = useFocusReturn(addFileBtn, {
  panel: addFilePanel,
  fallbacks: [nameInput, addPrizeBtn],
})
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
  await restoreAddFileFocus()
  await reload()
  await restoreAddFileFocus()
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
// resync: レアリティの並びが変わる時（足す・動かす・消す）は、「〜以上」の天井を今の並びで送り直す（#586）
async function tagCall<T>(f: () => Promise<T>, resync = false) {
  tagErr.value = ''
  try { await f(); tags.value = await api.listTags(props.pid, props.sid); await reload() } catch (e) { tagErr.value = errText(e, 'レアリティを変えられませんでした'); return }
  const rules = resync && g.value ? pityToResync(g.value, tags.value) : null
  if (rules) await patch({ pity_rules: rules })
}
const topOrder = () => Math.max(-1, ...tags.value.map((t) => t.sort_order)) + 1
function addRarity() {
  const preset = RARITY_PRESETS.find((r) => r.name === newRarity.value)
  const name = preset ? preset.name : customName.value.trim()
  if (!name) { tagErr.value = '名前を入れてください'; return }
  void tagCall(async () => { await api.createTag(props.pid, { name, color: preset?.color ?? customColor.value, sort_order: topOrder(), gacha_set_id: props.sid }); newRarity.value = ''; customName.value = '' }, true)
}
function moveTag(i: number, d: -1 | 1) {
  const a = sortedTags.value[i], b = sortedTags.value[i + d]
  if (!a || !b) return
  const [up, down] = d === -1 ? [a, b] : [b, a]
  const hi = Math.max(a.sort_order, b.sort_order), lo = Math.min(a.sort_order, b.sort_order)
  // 同じ sort_order の時も入れ替わるよう、上へ行く方を 1 大きく
  void tagCall(() => Promise.all([api.updateTag(props.pid, up.id, { sort_order: hi === lo ? hi + 1 : hi }), api.updateTag(props.pid, down.id, { sort_order: lo })]), true)
}
function delTag(t: PrizeTag) {
  if (!confirm(`レアリティ「${t.name}」を削除します。この等級の景品は等級なしになります`)) return
  void tagCall(() => api.deleteTag(props.pid, t.id), true)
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
// 抽選したガチャの天井は読むだけ（サーバーが変更を断る）
const pityTitle = (r: UIRule) => PITY_TYPES.find((t) => t.v === r.type)!.label.replace('n', num(r.n))
function pityReward(r: UIRule): string {
  if (r.type === 'all') return '未排出の当たりをすべて'
  const id = Number(r.reward.slice(2))
  const tag = tagMap.value.get(id)
  const what = r.reward === 'choice' ? '任意の景品と交換' : r.reward.startsWith('p:') ? g.value?.prizes.find((p) => p.id === id)?.name ?? '—' : tag ? `${tag.name} 以上` : '—'
  return `${what} ×${r.quantity}${r.include_haipos && g.value?.haipos_free_rolls ? ' · 配ポスの無料分を連数に含める' : ''}`
}
const pitySummary = computed(() => (rules.value.length ? `${rules.value.length} 件` : 'なし'))

// ---- 在庫（ファイルごと）
async function setStock(fid: number, v: string) {
  try { const f = await api.updateFileStock(props.pid, fid, v.trim() === '0' ? 0 : optInt(v)); files.value = files.value.map((x) => (x.id === f.id ? f : x)) } catch (e) { toast(errText(e, '在庫を変更できませんでした')) }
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
async function activate() {
  try { await api.reopenSet(props.pid, props.sid); await reload(); toast('有効にしました') } catch (e) { toast(errText(e, '有効にできませんでした')) }
}
async function reopen() {
  try { await api.reopenSet(props.pid, props.sid); await reload(); toast('再開しました') } catch (e) { toast(errText(e, '戻せませんでした')) }
}
async function del() {
  if (!g.value || !confirm(`「${g.value.name}」と引いた記録を削除します`)) return
  try { await api.deleteSet(props.pid, props.sid); toast('削除しました'); router.replace(`/p/${props.pid}/sets`) } catch (e) { toast(errText(e, '削除できませんでした')) }
}
</script>

<template>
  <main id="main" class="page ge" tabindex="-1">
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish" :to="`/p/${pid}/sets`"><Icon name="back" size="sm" />ガチャ一覧</RouterLink>
        <h1>{{ g?.name || 'ガチャ' }}</h1>
        <p v-if="g" class="ge-meta small muted"><span class="gtag" :class="{ ok: g.status === 'active' }">{{ statusLabel(g.status) }}</span><span class="num">{{ priceText }}</span></p>
      </div>
      <div v-if="g" class="ph-acts">
        <button v-if="g.status === 'distributed'" class="btn primary big" type="button" @click="reopen">再開</button>
        <template v-else>
          <button v-if="g.status === 'draft'" class="btn primary big" type="button" :disabled="!hasWin" :aria-describedby="hasWin ? undefined : 'pub-why'" @click="activate">有効にする</button>
          <RouterLink class="btn big" :class="{ primary: g.status === 'active' }" :to="`/p/${pid}/g/${sid}/run`"><Icon name="play" size="sm" />実行</RouterLink>
        </template>
        <p v-if="g.status === 'draft' && !hasWin" id="pub-why" class="ge-why small muted">当たりの景品を 1 つ以上追加すると有効にできます。</p>
      </div>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!g" class="stack" aria-busy="true" aria-label="読み込み中"><span class="sk h" /><span class="sk b" /></div>

    <div v-else class="ge-cols">
      <section class="card ge-pz" aria-labelledby="pz-h">
        <div class="card-h">
          <h2 id="pz-h">景品と排出率</h2>
          <button ref="addPrizeBtn" class="btn" type="button" :aria-expanded="adding || !g.prizes.length" aria-controls="ge-add" @click="adding = !adding"><Icon name="plus" size="sm" />景品を追加</button>
        </div>

        <div v-if="adding || !g.prizes.length" id="ge-add" class="card-b ge-add">
          <div v-if="!canAdd" class="ge-locked">
            <span class="small muted">抽選したガチャには景品を追加できません。複製して追加してください。</span>
            <button class="btn" type="button" @click="copy"><Icon name="copy" size="sm" />複製して追加</button>
          </div>
          <template v-else>
            <form class="ge-addf" novalidate @submit.prevent="addPrize()">
              <label class="field ge-addt">レアリティ<select v-model="newTag">
                <option v-for="t in sortedTags" :key="t.id" :value="String(t.id)">{{ t.name }}</option>
                <option :value="LOSE">ハズレ</option>
              </select></label>
              <label class="field ge-addn">景品の名前<input ref="nameInput" v-model="newName" maxlength="80" enterkeyhint="done" autocomplete="off" aria-describedby="add-err" @input="addErr = ''" /></label>
              <button class="btn primary" type="submit">追加</button>
            </form>
            <div class="ge-addx">
              <button v-if="newTag !== LOSE" ref="addFileBtn" class="btn quiet" type="button" :aria-expanded="picking === 'new'" aria-controls="pk-new" @click="picking = picking === 'new' ? null : 'new'"><Icon name="file" size="sm" />ファイルから追加</button>
            </div>
            <div v-if="picking === 'new'" id="pk-new" ref="addFilePanel" class="ge-pick">
              <FilePicker :pid="pid" label="追加する景品のファイル" multiple :exclude="used" @pick="addPrize($event)" @pick-many="addFiles" />
            </div>
            <PasteRows :existing="g.prizes.map((p) => p.name)" :busy="pasting" @add="addMany" />
          </template>
          <p id="add-err" class="err" role="alert"><template v-if="addErr"><Icon name="alert" size="sm" />{{ addErr }}</template></p>
        </div>

        <div class="card-b ge-adj">
          <span class="ge-lbl">{{ g.can_edit ? '確率の調整' : '確率' }}</span>
          <span v-if="!g.can_edit" class="gtag">抽選済み</span>
          <span class="ge-adjb">
            <button class="btn" type="button" @click="openTags"><Icon name="tag" size="sm" />等級を編集</button>
            <button v-if="g.can_edit" class="btn" type="button" :disabled="!rarityRows.length" :aria-expanded="bulkOpen" aria-controls="ge-bulk" @click="bulkOpen = !bulkOpen"><Icon name="check" size="sm" />排出率をまとめて変更</button>
            <button v-else class="btn" type="button" @click="copy"><Icon name="copy" size="sm" />複製して調整</button>
          </span>
          <span class="small muted">等級ごとの合計は右の %</span>
        </div>
        <div v-if="g.can_edit && bulkOpen && rarityRows.length" id="ge-bulk" class="card-b ge-bulk">
          <ul class="ge-rr">
            <li v-for="r in rarityRows" :key="r.key">
              <Rarity box :name="r.key === LOSE ? null : r.name" :color="r.color" :lose="r.key === LOSE" />
              <span class="grow muted small num">{{ r.count }} 個</span>
              <span class="unit ge-pct"><input class="pt" inputmode="decimal" :value="round(r.pct)" :aria-label="`${r.name} の確率`" @change="setRarityRate(r.key, Number(val($event)))" /><span>%</span></span>
            </li>
          </ul>
          <RateExamples :rows="rarityRows" :busy="rateBusy" @apply="applyExample" />
        </div>

        <div v-if="pendingCount" class="card-b ge-need">
          <span class="gtag bad">未設定</span>
          <span class="small grow">ファイルが選ばれていない景品が {{ num(pendingCount) }} 個あります。</span>
          <label class="check small"><input v-model="onlyPending" type="checkbox" />未設定だけ表示</label>
        </div>

        <template v-if="g.prizes.length">
          <div class="card-b ge-tools">
            <label class="field ge-q">景品の名前で検索<input v-model="q" type="search" autocomplete="off" /></label>
            <span class="small muted num">{{ num(g.prizes.length) }} 件 · 重みの合計 {{ num(weightSum) }}<span :class="{ warn: outCount }"> · 在庫切れ {{ num(outCount) }}</span></span>
          </div>
          <details v-for="x in groups" :key="x.key" class="ge-grp" :open="!!q.trim() || !closed.has(x.key)" @toggle="onToggle(x.key, $event)">
            <summary :id="`grp-sum-${x.key}`" class="ge-gh"><Icon name="chevron" size="sm" class="chev" /><Rarity box :name="x.name" :color="x.color" :lose="x.lose" /><span class="grow small muted num">{{ q.trim() ? `${num(x.hits.length)} / ` : '' }}{{ num(x.list.length) }} 件</span><span class="ge-rate num">{{ fmtRate(x.pct) }}%</span></summary>
            <ul class="ge-rows">
              <li v-for="p in x.hits" :key="p.id" :class="{ on: selId === p.id }">
                <button :id="`pr-btn-${p.id}`" class="ge-row" type="button" :aria-expanded="selId === p.id" :aria-controls="`pe-${p.id}`" @click="selId = selId === p.id ? null : p.id; picking = null; stockLocked = null">
                  <span class="ge-rm"><span class="ge-rt">{{ p.name }}</span><span class="ge-rs">{{ subText(p) }}</span></span>
                  <span v-if="p.is_pending" class="gtag bad">未設定</span>
                  <span v-else-if="p.file_id && fileStock(p.file_id) === 0" class="gtag bad">在庫切れ</span>
                  <span v-if="p.is_pickup" class="gtag">ピックアップ</span>
                  <span class="ge-rate num">{{ fmtRate(p.calculated_probability ?? 0) }}%</span>
                </button>
                <div v-if="selId === p.id" :id="`pe-${p.id}`" class="ge-edit">
                  <label class="field">名前<input :value="p.name" maxlength="80" autocomplete="off" @change="rename(p, val($event))" /></label>
                  <label v-if="g.can_edit" class="field">レアリティ<select :value="tagValue(p)" @change="setTag(p, val($event))">
                    <option v-if="!p.is_lose && !p.tag_id" value="">なし</option>
                    <option v-for="t in sortedTags" :key="t.id" :value="String(t.id)">{{ t.name }}</option>
                    <option :value="LOSE">ハズレ</option>
                  </select></label>
                  <div v-else class="field">レアリティ<span class="ge-ro"><Rarity box :name="tagMap.get(p.tag_id ?? 0)?.name ?? null" :color="tagMap.get(p.tag_id ?? 0)?.color" :lose="p.is_lose" /></span></div>
                  <label v-if="g.can_edit" class="field">重み<input :value="p.weight" inputmode="numeric" @change="setWeight(p, val($event))" /></label>
                  <div v-else class="field">重み<span class="ge-ro num">{{ num(p.weight) }}</span></div>
                  <label v-if="g.can_edit && !p.is_lose" class="check"><input type="checkbox" :checked="!!p.is_pickup" @change="updatePrize(p, { is_pickup: checked($event) })" /><span class="grow">ピックアップ</span></label>
                  <label v-if="g.comp_pt != null && !p.is_lose" class="check"><input type="checkbox" :checked="p.comp_eligible !== false" @change="updatePrize(p, { comp_eligible: checked($event) })" /><span class="grow">コンプの対象</span></label>
                  <label v-if="p.file_id" class="field">ファイルの在庫<input :value="fileStock(p.file_id) ?? ''" inputmode="numeric" placeholder="無制限" @change="setStock(p.file_id!, val($event))" /></label>
                  <div v-if="!p.is_lose" class="field ge-file">ファイル
                    <span class="ge-fl"><span class="grow small"><span v-if="p.is_pending" class="gtag bad">未設定</span><template v-else>{{ fileName(p.file_id) ?? 'なし' }}</template></span>
                      <button :id="`pk-btn-${p.id}`" class="btn" type="button" :aria-expanded="picking === p.id" :aria-controls="`pk-${p.id}`" @click="picking = picking === p.id ? null : p.id">{{ p.file_id ? '変更' : '設定' }}</button></span>
                  </div>
                  <div v-if="picking === p.id" :id="`pk-${p.id}`" class="ge-pick">
                    <FilePicker :pid="pid" :label="`${p.name} のファイル`" @pick="attach(p, $event)" />
                    <button v-if="p.file_id && g.can_edit" class="btn quiet danger" type="button" @click="attach(p, null)">ファイルを解除</button>
                  </div>
                  <div v-if="stockLocked === p.id" class="ge-locked ge-file" role="alert">
                    <span class="small muted">抽選したガチャでは、在庫を設定したファイルを差し替えられません。</span>
                    <button class="btn" type="button" @click="copy"><Icon name="copy" size="sm" />複製して調整</button>
                  </div>
                  <PrizeOverrides v-if="!p.is_lose" :pid="pid" :sid="sid" :prize-id="p.id" />
                  <div class="ge-editf">
                    <span class="small muted num">確率 {{ fmtRate(p.calculated_probability ?? 0) }}%</span>
                    <span v-if="x.list.length > 1" class="ge-ord">
                      <button :id="`mv-up-${p.id}`" class="btn icon quiet" type="button" :disabled="x.list[0] === p" :aria-label="`${p.name} を上へ`" @click="movePrize(x.list, p, -1)"><Icon name="arrowUp" /></button>
                      <button :id="`mv-dn-${p.id}`" class="btn icon quiet" type="button" :disabled="x.list[x.list.length - 1] === p" :aria-label="`${p.name} を下へ`" @click="movePrize(x.list, p, 1)"><Icon name="arrowDown" /></button>
                    </span>
                    <button v-if="g.can_edit" class="btn quiet danger" type="button" @click="deletePrize(x, p)"><Icon name="trash" size="sm" />削除</button>
                  </div>
                </div>
              </li>
            </ul>
          </details>
          <div v-if="!groups.length" class="empty"><Icon name="search" /><p class="small muted">「{{ q.trim() }}」に合う景品はありません。</p></div>
        </template>
        <div v-else class="empty"><Icon name="gift" /><p class="small muted">景品がまだありません。上の欄から追加してください。</p></div>
      </section>

      <div class="ge-side">
        <section class="card" aria-labelledby="pity-h">
          <div class="card-h">
            <h2 id="pity-h">天井</h2>
            <button v-if="g.can_edit" class="btn" type="button" :disabled="rules.length >= 6" @click="addPity"><Icon name="plus" size="sm" />天井を追加</button>
            <span v-else class="gtag">抽選済み</span>
          </div>
          <div v-if="g.can_edit" class="card-b ge-rules">
            <fieldset class="ge-rule">
              <legend class="ge-lbl">天井の数え方</legend>
              <div class="seg">
                <label><input type="radio" name="pity-count-free" value="paid" :checked="!g.pity_counts_free" @change="patch({ pity_counts_free: false })" />有料の回だけ</label>
                <label><input type="radio" name="pity-count-free" value="free" :checked="g.pity_counts_free" @change="patch({ pity_counts_free: true })" />無料の回も含める</label>
              </div>
            </fieldset>
            <fieldset v-for="(r, i) in rules" :key="i" class="ge-rule">
              <legend class="sr-only">天井 {{ i + 1 }}</legend>
              <select v-model="r.type" :aria-label="`天井 ${i + 1} の種類`" @change="saveRules">
                <option v-for="t in PITY_TYPES" :key="t.v" :value="t.v" :disabled="t.v === 'all' && hasAll && r.type !== 'all'">{{ t.label }}</option>
              </select>
              <div class="ge-sent">
                <span class="unit ge-n"><input class="pt" inputmode="numeric" :value="r.n" :aria-label="`天井 ${i + 1} の値`" :aria-invalid="!!pityProblem(r)" :aria-describedby="`pt-${i}`"
                  @change="r.n = Math.floor(Number(val($event)) || 0); saveRules()" /><span>{{ r.type === 'total_pt' ? 'pt' : '連' }}</span></span>
                <template v-if="r.type !== 'all'">
                  <select v-model="r.reward" class="grow" :aria-label="`天井 ${i + 1} の景品`" @change="saveRules">
                    <option v-for="t in sortedTags" :key="t.id" :value="`t:${t.id}`">{{ t.name }} 以上</option>
                    <option v-for="p in g.prizes.filter((p) => !p.is_lose)" :key="p.id" :value="`p:${p.id}`">{{ p.name }}</option>
                    <option value="choice" :disabled="r.type === 'per_draw'">任意の景品と交換</option>
                  </select>
                  <select v-model.number="r.quantity" class="ge-qty" :aria-label="`天井 ${i + 1} の個数`" @change="saveRules">
                    <option v-for="n in 10" :key="n" :value="n">×{{ n }}</option>
                  </select>
                </template>
                <span v-else class="grow small muted">未排出の当たりをすべて</span>
                <button class="btn icon quiet" type="button" :aria-label="`天井 ${i + 1} を削除`" @click="rules.splice(i, 1); saveRules()"><Icon name="x" /></button>
              </div>
              <p :id="`pt-${i}`" class="err">{{ pityProblem(r) ?? '' }}</p>
              <label v-if="r.type === 'per_draw' && g.haipos_free_rolls" class="check"><input v-model="r.include_haipos" type="checkbox" @change="saveRules" /><span class="grow">配ポスの無料分を連数に含める</span></label>
            </fieldset>
            <p v-if="!rules.length" class="small muted">天井はまだありません。</p>
          </div>
          <div v-else class="card-b ge-rules">
            <div class="ge-rule"><span class="ge-lbl">天井の数え方</span><span class="small muted">{{ g.pity_counts_free ? '無料の回も含める' : '有料の回だけ' }}</span></div>
            <div v-for="(r, i) in rules" :key="i" class="ge-rule"><span class="ge-lbl">{{ pityTitle(r) }}</span><span class="small muted">{{ pityReward(r) }}</span></div>
            <p v-if="!rules.length" class="small muted">天井はありません。</p>
          </div>
        </section>

        <RateSim v-if="simSet" :gacha="simSet.gacha" :tags="simSet.tags" />

        <section class="card" aria-labelledby="set-h">
          <div class="card-h"><h2 id="set-h">設定</h2></div>
          <div class="card-b ge-base">
            <label class="field">ガチャの名前
              <input :value="g.name" maxlength="60" autocomplete="off" @change="val($event).trim() && patch({ name: val($event).trim() })" />
            </label>
            <label class="field ge-ppr">1 回
              <span class="unit"><input class="pt" inputmode="numeric" :value="g.pt_per_roll ?? ''" placeholder="回数だけ" @change="patch({ pt_per_roll: optInt(val($event)) })" /><span>pt</span></span>
            </label>
          </div>
          <div class="folds ge-folds">
            <details class="fold">
              <summary>まとめ買い<span class="val num">{{ g.bundles.map((b) => `${b.rolls}連 ${num(b.pt)}pt`).join('、') || 'なし' }}</span></summary>
              <div class="body">
                <div v-for="(b, i) in bundles" :key="i" class="ge-bundle">
                  <div class="row">
                    <span class="unit grow"><input class="pt" inputmode="numeric" :value="b.rolls" :aria-label="`まとめ買い ${i + 1} の連数`" :aria-invalid="!!bundleProblem(b, g.pt_per_roll)" :aria-describedby="`bd-${i}`"
                      @change="b.rolls = Math.floor(Number(val($event)) || 0); saveBundles()" /><span>連</span></span>
                    <span class="unit grow"><input class="pt" inputmode="numeric" :value="b.pt" :aria-label="`まとめ買い ${i + 1} の pt`" :aria-invalid="!!bundleProblem(b, g.pt_per_roll)" :aria-describedby="`bd-${i}`"
                      @change="b.pt = Math.floor(Number(val($event)) || 0); saveBundles()" /><span>pt</span></span>
                    <button class="btn icon quiet" type="button" :aria-label="`まとめ買い ${i + 1} を削除`" @click="bundles.splice(i, 1); saveBundles()"><Icon name="x" /></button>
                  </div>
                  <p :id="`bd-${i}`" class="err">{{ bundleProblem(b, g.pt_per_roll) ?? '' }}</p>
                </div>
                <button class="btn quiet ge-start" type="button" :disabled="bundles.length >= 5 || g.pt_per_roll == null" @click="addBundle">まとめ買いを追加</button>
              </div>
            </details>

            <details class="fold">
              <summary>配ポス特典<span class="val num">{{ g.haipos_free_rolls ? `${g.haipos_free_rolls}回無料` : 'なし' }}</span></summary>
              <div class="body">
                <label v-if="g.can_edit" class="field">1 人 1 回の無料回数
                  <span class="unit"><input class="pt" inputmode="numeric" :value="g.haipos_free_rolls ?? ''" placeholder="なし" @change="patch({ haipos_free_rolls: optInt(val($event)) })" /><span>回</span></span>
                </label>
                <div v-else class="field">1 人 1 回の無料回数<span class="ge-ro">{{ g.haipos_free_rolls ? `${g.haipos_free_rolls}回無料` : 'なし' }}<span class="gtag">抽選済み</span></span></div>
              </div>
            </details>

            <details class="fold">
              <summary>コンプ<span class="val num">{{ g.comp_pt != null ? `${num(g.comp_pt)}pt` : 'なし' }}</span></summary>
              <div class="body">
                <label class="field">全種類の当たりを 1 個ずつ
                  <span class="unit"><input class="pt" inputmode="numeric" :value="g.comp_pt ?? ''" placeholder="なし" @change="patch({ comp_pt: optInt(val($event)) })" /><span>pt</span></span>
                </label>
              </div>
            </details>

            <details class="fold">
              <summary>引き方・在庫<span class="val">{{ modeLabel(g.draw_mode) }}</span></summary>
              <div class="body">
                <fieldset v-if="g.can_edit" class="seg" aria-label="引き方">
                  <label><input type="radio" name="draw-mode" value="repeatable" :checked="g.draw_mode === 'repeatable'" @change="patch({ draw_mode: 'repeatable' })" />重複あり</label>
                  <label><input type="radio" name="draw-mode" value="exhaustible_target" :checked="g.draw_mode === 'exhaustible_target'" @change="patch({ draw_mode: 'exhaustible_target' })" />引切・1 人</label>
                  <label><input type="radio" name="draw-mode" value="exhaustible_set" :checked="g.draw_mode === 'exhaustible_set'" @change="patch({ draw_mode: 'exhaustible_set' })" />引切・全体</label>
                </fieldset>
                <div v-else class="field">引き方<span class="ge-ro">{{ modeLabel(g.draw_mode) }}<span class="gtag">抽選済み</span></span></div>
                <ul v-if="withFile.length" class="list">
                  <li v-for="p in withFile" :key="p.id" class="item">
                    <span class="grow"><span class="title">{{ p.name }}</span><span class="sub">{{ fileName(p.file_id) }}</span></span>
                    <span class="unit ge-stock"><input class="pt" inputmode="numeric" :value="fileMap.get(p.file_id!)?.stock_quantity ?? ''" placeholder="無制限" :aria-label="`${p.name} の在庫`"
                      @change="setStock(p.file_id!, val($event))" /><span>個</span></span>
                  </li>
                </ul>
                <p v-else class="small muted">在庫はファイルを設定した景品ごとに設定します。</p>
              </div>
            </details>

            <details v-if="g.prizes.some((p) => p.is_pickup)" class="fold">
              <summary>ピックアップの倍率<span class="val num">{{ pickupLabel(g.pickup_rate) }}</span></summary>
              <div class="body">
                <label v-if="g.can_edit" class="field">同じレアリティの中での出やすさ
                  <select :value="String(g.pickup_rate)" @change="patch({ pickup_rate: Number(val($event)) })">
                    <option v-for="r in PICKUP_RATES" :key="r" :value="String(r)">{{ pickupLabel(r) }}</option>
                  </select>
                </label>
                <div v-else class="field">同じレアリティの中での出やすさ<span class="ge-ro">{{ pickupLabel(g.pickup_rate) }}<span class="gtag">抽選済み</span></span></div>
              </div>
            </details>

            <details class="fold">
              <summary>排出率の公開<span class="val">{{ g.show_rates ? '表示' : '非表示' }}</span></summary>
              <div class="body">
                <label class="check"><input type="checkbox" :checked="g.show_rates" @change="patch({ show_rates: ($event.target as HTMLInputElement).checked })" /><span class="grow">受け取りページに排出率を表示</span></label>
              </div>
            </details>

            <details v-if="discordOn" class="fold">
              <summary>個人チャンネルに送る景品<span class="val">{{ g.discord_new_only ? '新しい景品だけ' : 'すべて' }}</span></summary>
              <div class="body">
                <label class="check"><input type="checkbox" role="switch" :checked="g.discord_new_only" @change="patch({ discord_new_only: ($event.target as HTMLInputElement).checked })" /><span class="grow">新しく取った景品だけ送る</span></label>
              </div>
            </details>

            <details class="fold">
              <summary>説明<span class="val">{{ g.description ? '' : 'なし' }}</span></summary>
              <div class="body">
                <label class="field">公開ページの説明
                  <textarea :value="g.description ?? ''" rows="3" maxlength="1000" @change="patch({ description: (($event.target as HTMLTextAreaElement).value).trim() || null })" />
                </label>
              </div>
            </details>

            <details v-if="losePrizes.length" class="fold">
              <summary>ハズレ<span class="val">{{ loseMessage ?? 'なし' }}</span></summary>
              <div class="body">
                <label class="field">ハズレの文言
                  <input :value="loseMessage ?? ''" maxlength="80" autocomplete="off" @change="setLoseMessage(val($event))" />
                </label>
              </div>
            </details>

            <details ref="tagsFold" class="fold">
              <summary>レアリティ<span class="val">{{ sortedTags.map((t) => t.name).join(' ') || 'なし' }}</span></summary>
              <div class="body">
                <ul class="list">
                  <li v-for="(t, i) in sortedTags" :key="t.id" class="ge-tagrow">
                    <input type="color" class="ge-color" :value="t.color ?? '#64748b'" :aria-label="`${t.name} の色`" @change="tagCall(() => api.updateTag(pid, t.id, { color: val($event) }))" />
                    <input :value="t.name" class="inline grow" maxlength="20" :aria-label="`レアリティの名前 ${t.name}`" @change="val($event).trim() && tagCall(() => api.updateTag(pid, t.id, { name: val($event).trim() }))" />
                    <button v-if="g.can_edit" class="btn icon quiet" type="button" :disabled="i === 0" :aria-label="`${t.name} を上へ`" @click="moveTag(i, -1)"><Icon name="arrowUp" /></button>
                    <button v-if="g.can_edit" class="btn icon quiet" type="button" :disabled="i === sortedTags.length - 1" :aria-label="`${t.name} を下へ`" @click="moveTag(i, 1)"><Icon name="arrowDown" /></button>
                    <button v-if="g.can_edit || !g.prizes.some((x) => x.tag_id === t.id)" class="btn icon quiet" type="button" :aria-label="`${t.name} を削除`" @click="delTag(t)"><Icon name="trash" /></button>
                  </li>
                </ul>
                <form class="stack ge-addtag" novalidate @submit.prevent="addRarity">
                  <label class="field">追加するレアリティ
                    <select v-model="newRarity">
                      <option v-for="r in presetLeft" :key="r.name" :value="r.name">{{ r.name }}</option>
                      <option value="">名前と色を指定</option>
                    </select>
                  </label>
                  <div v-if="!newRarity" class="row">
                    <label class="field grow">名前<input v-model="customName" maxlength="20" autocomplete="off" /></label>
                    <label class="field">色<input v-model="customColor" type="color" class="ge-color" /></label>
                  </div>
                  <button class="btn ge-start" type="submit"><Icon name="plus" size="sm" />レアリティを追加</button>
                </form>
                <p class="err" role="alert"><template v-if="tagErr"><Icon name="alert" size="sm" />{{ tagErr }}</template></p>
              </div>
            </details>

            <MenuImage :g="g" :tags="tags" :files="fileMap" />
          </div>
        </section>

        <section class="card" aria-labelledby="pl-h">
          <div class="card-h"><h2 id="pl-h">置き場所</h2><span class="gtag">イベント</span></div>
          <div class="card-b ge-place">
            <p class="small muted">{{ evName ? `「${evName}」のガチャです。` : 'このイベントのガチャです。' }}</p>
            <div class="ge-acts">
              <button class="btn" type="button" @click="copy"><Icon name="copy" size="sm" />複製</button>
              <button v-if="g.status === 'active'" class="btn" type="button" @click="finish">このガチャを終了</button>
              <button class="btn quiet danger" type="button" @click="del"><Icon name="trash" size="sm" />このガチャを削除</button>
            </div>
          </div>
        </section>
      </div>
    </div>
  </main>
</template>

<style scoped>
.sk.h { display: block; height: 72px; }
.sk.b { display: block; height: 320px; }
</style>
