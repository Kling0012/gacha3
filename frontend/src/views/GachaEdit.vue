<script setup lang="ts">
import PasteRows from '../components/PasteRows.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { isLoseTag, LOSE_TAG_ID, nextTopOrder, RARITY_PRESETS, sortTags } from '../domain/tags.ts'
import ConfirmSheet from '../components/ConfirmSheet.vue'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import RateSim from '../components/RateSim.vue'
import RateExamples from '../components/RateExamples.vue'
import { weightsFor } from '../domain/rateExamples.ts'
import { bundleProblem } from '../domain/pt.ts'
import { prizeRates } from '../domain/draw.ts'
import { copyGacha, uid } from '../domain/templates.ts'
import type { Gacha, PityRule, PityType, Prize, Tag } from '../domain/types.ts'
import { canClearPtPerRoll, parseStrictInt, validateRequiredName } from '../domain/validate.ts'
import { findGacha, ready, removeGacha, ws } from '../store/workspace.ts'
import { toast } from '../toast.ts'

const props = defineProps<{ id: string }>()
const router = useRouter()
const g = computed(() => findGacha(props.id))

const tagMap = computed(() => new Map(ws.tags.map((t) => [t.local_id, t])))
const sortedTags = computed(() => sortTags(ws.tags))
const rates = computed(() => (g.value ? prizeRates(g.value) : new Map<string, number>()))
const fmtRate = (n: number) => (n >= 10 ? n.toFixed(0) : n >= 1 ? n.toFixed(1) : n.toFixed(2)).replace(/\.0+$/, '')
// 見た目はログインした配信者のガチャの中身（SetEdit、モックの viewGacha）とそろえる。データはこの端末の中だけ
const confirmSheet = ref<InstanceType<typeof ConfirmSheet>>()
const selId = ref<string | null>(null)
const fieldErr = reactive({ gachaName: '', ptPerRoll: '', haipos: '', compPt: '', rarityName: '' })
const prizeNameErr = reactive<Record<string, string>>({})
const stockErr = reactive<Record<string, string>>({})
const rarityInvalid = ref<string | null>(null)

function clearErrors() {
  fieldErr.gachaName = ''
  fieldErr.ptPerRoll = ''
  fieldErr.haipos = ''
  fieldErr.compPt = ''
  fieldErr.rarityName = ''
  rarityInvalid.value = null
  for (const k of Object.keys(prizeNameErr)) delete prizeNameErr[k]
  for (const k of Object.keys(stockErr)) delete stockErr[k]
}
watch(() => props.id, clearErrors)
watch(selId, () => { for (const k of Object.keys(prizeNameErr)) delete prizeNameErr[k] })
const q = ref('')
const closed = ref(new Set<string>())
function onToggle(key: string, e: Event) { if (q.value.trim()) return; const s = new Set(closed.value); if ((e.target as HTMLDetailsElement).open) s.delete(key); else s.add(key); closed.value = s }
const adding = ref(false)
const bulkOpen = ref(false)
const tagsFold = ref<HTMLDetailsElement>()
function openTags() { const d = tagsFold.value; if (!d) return; d.open = true; d.scrollIntoView({ block: 'start' }); d.querySelector('summary')?.focus() }
const priceText = computed(() => (g.value ? [g.value.pt.pt_per_roll != null ? `1 回 ${g.value.pt.pt_per_roll.toLocaleString('ja-JP')}pt` : '1 回の pt 未設定', ...g.value.pt.bundles.map((b) => `${b.rolls}連 ${b.pt.toLocaleString('ja-JP')}pt`)].join(' · ') : ''))
// 等級ごとのまとまり（ハズレの等級も 1 つのまとまり）と、等級の無い景品
const groups = computed(() => {
  const ps = g.value?.prizes ?? []
  const word = q.value.trim().toLowerCase()
  return [
    ...sortedTags.value.map((t) => ({ key: t.local_id, name: isLoseTag(t) ? null : t.name, color: t.color, lose: isLoseTag(t), list: ps.filter((p) => p.tag_local_id === t.local_id) })),
    { key: '', name: null, color: null, lose: false, list: ps.filter((p) => !p.tag_local_id || !tagMap.value.has(p.tag_local_id)) },
  ].filter((x) => x.list.length).map((x) => ({ ...x, pct: x.list.reduce((a, p) => a + (rates.value.get(p.local_id) ?? 0), 0), hits: word ? x.list.filter((p) => p.name.toLowerCase().includes(word)) : x.list }))
    .filter((x) => !word || x.hits.length)
})

// レアリティごとの確率（weight の合計。景品の weight を比で動かす）
const rarityRows = computed(() => {
  if (!g.value) return []
  return sortedTags.value
    .map((t) => {
      const ps = g.value!.prizes.filter((p) => p.tag_local_id === t.local_id)
      return { tag: t, count: ps.length, sum: ps.reduce((s, p) => s + p.weight, 0) }
    })
    .filter((r) => r.count > 0)
})
const weightTotal = computed(() => rarityRows.value.reduce((s, r) => s + r.sum, 0))
const round = (n: number) => Math.round(n * 100) / 100

function setRarityRate(tagId: string, v: number) {
  if (!g.value || !Number.isFinite(v) || v < 0) return
  const ps = g.value.prizes.filter((p) => p.tag_local_id === tagId)
  const s = ps.reduce((a, p) => a + p.weight, 0)
  for (const p of ps) p.weight = s > 0 ? (p.weight / s) * v : v / ps.length
}

// おすすめの例（#277）: 選んだ時だけ、段ごとの確率をまとめて入れる（端末は重みが % そのもの）
const exampleRows = computed(() => rarityRows.value.map((r) => ({ key: r.tag.local_id, name: r.tag.name, pct: r.sum })))
function applyExample(pct: Map<string, number>) {
  if (!g.value) return
  const ps = g.value.prizes
  const next = weightsFor(ps.map((p) => ({ weight: p.weight, row: p.tag_local_id ?? '' })), pct, 1)
  ps.forEach((p, i) => { p.weight = next[i] })
  toast('確率を入れました')
}

// 景品の追加
const newName = ref('')
const newTag = ref('t-r')
const nameInput = ref<HTMLInputElement>()
watch(sortedTags, (ts) => { if (!ts.some((t) => t.local_id === newTag.value)) newTag.value = ts[0]?.local_id ?? LOSE_TAG_ID }, { immediate: true })
function addMany(names: string[]) {
  for (const n of names) { newName.value = n; addPrize() }
  toast(`${names.length} 件を追加しました`)
}
function addPrize() {
  if (!g.value || !newName.value.trim()) return
  const same = g.value.prizes.filter((p) => p.tag_local_id === newTag.value)
  const tag = tagMap.value.get(newTag.value)
  const weight = same.length ? same.reduce((s, p) => s + p.weight, 0) / same.length : Math.max(1, tag?.probability ?? 10)
  g.value.prizes.push({
    local_id: uid('p'), name: newName.value.trim(), tag_local_id: newTag.value, weight,
    is_lose: !!tag && isLoseTag(tag), lose_message: null, stock_quantity: null,
  })
  newName.value = ''
  nameInput.value?.focus()
}
function removePrize(p: Prize) {
  const gacha = g.value
  if (!gacha) return
  const prizes = [...gacha.prizes]
  const rules = [...gacha.pity_rules]
  gacha.prizes = gacha.prizes.filter((x) => x !== p)
  gacha.pity_rules = gacha.pity_rules.filter((r) => !(r.reward.kind === 'prize' && r.reward.prize_local_id === p.local_id))
  toast(`「${p.name}」を削除しました`, { label: '元に戻す', run: () => { gacha.prizes = prizes; gacha.pity_rules = rules } })
}
function setTag(p: Prize, tagId: string) {
  p.tag_local_id = tagId
  p.is_lose = tagId === LOSE_TAG_ID
}
function renamePrize(p: Prize, e: Event) {
  const el = e.target as HTMLInputElement
  const res = validateRequiredName(el.value, '景品の名前')
  if (!res.ok) { prizeNameErr[p.local_id] = res.error; el.value = p.name; return }
  delete prizeNameErr[p.local_id]
  p.name = res.value
  el.value = res.value
}

// 数の欄（空 = 使わない）
function setGachaName(e: Event) {
  if (!g.value) return
  const el = e.target as HTMLInputElement
  const res = validateRequiredName(el.value, 'ガチャの名前')
  if (!res.ok) { fieldErr.gachaName = res.error; el.value = g.value.name; return }
  fieldErr.gachaName = ''
  g.value.name = res.value
  el.value = res.value
}
function setPtPerRoll(e: Event) {
  if (!g.value) return
  const el = e.target as HTMLInputElement
  const res = parseStrictInt(el.value, { allowEmpty: true, min: 1 })
  if (!res.ok) { fieldErr.ptPerRoll = res.error; return }
  if (res.value == null) {
    const warn = canClearPtPerRoll(g.value.pt.bundles.length, g.value.pity_rules.some((r) => r.type === 'total_pt'))
    if (warn) { fieldErr.ptPerRoll = warn; return }
  }
  fieldErr.ptPerRoll = ''
  g.value.pt.pt_per_roll = res.value
}
function setHaipos(e: Event) {
  if (!g.value) return
  const el = e.target as HTMLInputElement
  const res = parseStrictInt(el.value, { allowEmpty: true, min: 1 })
  if (!res.ok) { fieldErr.haipos = res.error; return }
  fieldErr.haipos = ''
  g.value.pt.haipos_free_rolls = res.value
}
function setCompPt(e: Event) {
  if (!g.value) return
  const el = e.target as HTMLInputElement
  const res = parseStrictInt(el.value, { allowEmpty: true, min: 1 })
  if (!res.ok) { fieldErr.compPt = res.error; return }
  fieldErr.compPt = ''
  g.value.pt.comp_pt = res.value
}
function setStock(p: Prize, e: Event) {
  const el = e.target as HTMLInputElement
  const res = parseStrictInt(el.value, { allowEmpty: true, min: 0 })
  if (!res.ok) { stockErr[p.local_id] = res.error; return }
  delete stockErr[p.local_id]
  p.stock_quantity = res.value
}
function renameRarity(t: Tag, e: Event) {
  const el = e.target as HTMLInputElement
  const res = validateRequiredName(el.value, 'レアリティの名前')
  if (!res.ok) { fieldErr.rarityName = res.error; rarityInvalid.value = t.local_id; el.value = t.name; return }
  fieldErr.rarityName = ''
  rarityInvalid.value = null
  t.name = res.value
  el.value = res.value
}
const ptLabel = (n: number | null | undefined) => (n == null ? '' : `${n.toLocaleString('ja-JP')}pt`)

function addBundle() {
  if (!g.value || g.value.pt.bundles.length >= 5) return
  const ppr = g.value.pt.pt_per_roll ?? 300
  g.value.pt.bundles.push({ rolls: 11, pt: ppr * 10 })
}

// 天井
// 'all' = サーバーの既存の天井（g.pity_count。累計 n 連で、持っていない当たりを全部）。1 つまで。
const PITY_TYPES: { v: PityType | 'all'; label: string }[] = [
  { v: 'all', label: '累計 n 連で残り全部確定' },
  { v: 'per_draw', label: '1 回 n 連以上で確定枠' },
  { v: 'every_n', label: 'n 連ごと' },
  { v: 'total_count', label: '累計 n 連で天井' },
  { v: 'total_pt', label: '累計 n pt で天井' },
]
function addPity() {
  if (!g.value || g.value.pity_rules.length >= 5) return
  g.value.pity_rules.push({ type: 'total_count', n: 100, quantity: 1, reward: topReward() })
}
function topReward(): PityRule['reward'] {
  const top = sortedTags.value.find((t) => g.value!.prizes.some((p) => p.tag_local_id === t.local_id && !p.is_lose))
  return top ? { kind: 'tag_at_least', tag_local_id: top.local_id } : { kind: 'choice' }
}
function setRuleType(i: number, v: string) {
  const gacha = g.value!
  if (v !== 'all') { gacha.pity_rules[i].type = v as PityType; return }
  gacha.pity_count = gacha.pity_rules[i].n
  gacha.pity_rules.splice(i, 1)
}
function setCountType(v: string) {
  const gacha = g.value!
  if (v === 'all') return
  gacha.pity_rules.unshift({ type: v as PityType, n: gacha.pity_count ?? 100, quantity: 1, reward: topReward() })
  gacha.pity_count = null
}
function rewardValue(r: PityRule) {
  return r.reward.kind === 'choice' ? 'choice' : r.reward.kind === 'prize' ? `p:${r.reward.prize_local_id}` : `t:${r.reward.tag_local_id}`
}
function setReward(r: PityRule, v: string) {
  if (v === 'choice') r.reward = { kind: 'choice' }
  else if (v.startsWith('p:')) r.reward = { kind: 'prize', prize_local_id: v.slice(2) }
  else r.reward = { kind: 'tag_at_least', tag_local_id: v.slice(2) }
}
function pityProblem(r: PityRule): string | null {
  if (!Number.isInteger(r.n) || r.n < 1) return 'n は 1 以上'
  if (r.type === 'total_pt' && g.value?.pt.pt_per_roll == null) return '1 回の pt が要ります'
  if (r.type === 'per_draw' && r.reward.kind === 'choice') return '確定枠では交換を選べません'
  return null
}
const pitySummary = computed(() => {
  const n = (g.value?.pity_rules.length ?? 0) + (g.value?.pity_count != null ? 1 : 0)
  return n ? `${n} 件` : 'なし'
})

// レアリティ（ws.tags は端末の全部のガチャで共通）
const rarities = computed(() => sortedTags.value.filter((t) => !isLoseTag(t)))
const usedBy = (t: Tag) => ws.gachas.reduce((n, x) => n + x.prizes.filter((p) => p.tag_local_id === t.local_id).length, 0)
const presetsLeft = computed(() => RARITY_PRESETS.filter((p) => !ws.tags.some((t) => t.name === p.name)))
const newRarity = ref('')
const newColor = ref('#64748b')
watch(newRarity, (n) => { const p = RARITY_PRESETS.find((x) => x.name === n.trim()); if (p) newColor.value = p.color })
function addRarity() {
  const name = newRarity.value.trim()
  if (!name) return
  if (ws.tags.some((t) => t.name === name)) { toast(`「${name}」はもうあります`); return }
  const probs = rarities.value.map((t) => t.probability)
  // probability は上ほど小さく保つ（normalizeTagOrder が古い向きと見分けるのに使う）
  ws.tags.push({ local_id: uid('t'), name, color: newColor.value, probability: probs.length ? Math.min(...probs) : 1, sort_order: nextTopOrder(ws.tags) })
  newRarity.value = ''
}
function moveRarity(i: number, d: -1 | 1) {
  const a = rarities.value[i], b = rarities.value[i + d]
  if (!a || !b) return
  ;[a.sort_order, b.sort_order] = [b.sort_order, a.sort_order]
  ;[a.probability, b.probability] = [b.probability, a.probability]
}
function removeRarity(t: Tag) {
  const list = rarities.value
  const i = list.indexOf(t)
  const to = list[i + 1] ?? list[i - 1]
  if (!to) return
  const before = JSON.parse(JSON.stringify({ tags: ws.tags, gachas: ws.gachas })) as { tags: Tag[]; gachas: Gacha[] }
  for (const x of ws.gachas) {
    for (const p of x.prizes) if (p.tag_local_id === t.local_id) p.tag_local_id = to.local_id
    for (const r of x.pity_rules) if (r.reward.kind === 'tag_at_least' && r.reward.tag_local_id === t.local_id) r.reward.tag_local_id = to.local_id
  }
  ws.tags = ws.tags.filter((x) => x !== t)
  toast(`「${t.name}」を削除しました。景品は ${to.name} へ移しました`, { label: '元に戻す', run: () => { ws.tags = before.tags; ws.gachas = before.gachas } })
}
const loses = computed(() => g.value?.prizes.filter((p) => p.is_lose) ?? [])

function duplicate() {
  if (!g.value) return
  const c = copyGacha(g.value, `${g.value.name} のコピー`) // 景品にも新しい local_id を振る（#542）
  ws.gachas.push(c)
  toast('複製しました')
  router.push(`/local/g/${c.local_id}`)
}

async function del() {
  if (!g.value) return
  const ok = await confirmSheet.value?.ask({
    title: 'ガチャの削除',
    message: `「${g.value.name}」と引いた記録を削除します。`,
    confirmLabel: '削除',
    danger: true,
  })
  if (!ok) return
  removeGacha(g.value.local_id)
  router.replace('/local')
}
</script>

<template>
  <main id="main" class="page ge" tabindex="-1">
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish" to="/local"><Icon name="back" size="sm" />ガチャ一覧</RouterLink>
        <h1>{{ g?.name || 'ガチャ' }}</h1>
        <p v-if="g" class="ge-meta small muted"><span class="num">{{ priceText }}</span></p>
      </div>
      <div v-if="g" class="ph-acts">
        <RouterLink class="btn primary big" :to="`/local/g/${g.local_id}/run`"><Icon name="play" size="sm" />実行</RouterLink>
      </div>
    </header>

    <div v-if="ready && !g" class="empty"><Icon name="box" /><p>このガチャはありません</p><RouterLink class="btn" to="/local">ガチャ一覧</RouterLink></div>

    <div v-if="g" class="ge-cols">
      <section class="card ge-pz" aria-labelledby="pz-h">
        <div class="card-h">
          <h2 id="pz-h">景品と排出率</h2>
          <button class="btn" type="button" :aria-expanded="adding || !g.prizes.length" aria-controls="ge-add" @click="adding = !adding"><Icon name="plus" size="sm" />景品を追加</button>
        </div>

        <div v-if="adding || !g.prizes.length" id="ge-add" class="card-b ge-add">
          <form class="ge-addf" @submit.prevent="addPrize">
            <label class="field ge-addt">レアリティ<select v-model="newTag">
              <option v-for="t in sortedTags" :key="t.local_id" :value="t.local_id">{{ t.name }}</option>
            </select></label>
            <label class="field ge-addn">景品の名前<input ref="nameInput" v-model="newName" maxlength="80" enterkeyhint="done" autocomplete="off" /></label>
            <button class="btn primary" type="submit" :disabled="!newName.trim()">追加</button>
          </form>
          <PasteRows :existing="g.prizes.map((p) => p.name)" @add="addMany" />
        </div>

        <div class="card-b ge-adj">
          <span class="ge-lbl">確率の調整</span>
          <span class="ge-adjb">
            <button class="btn" type="button" @click="openTags"><Icon name="tag" size="sm" />等級を編集</button>
            <button class="btn" type="button" :disabled="!rarityRows.length" :aria-expanded="bulkOpen" aria-controls="ge-bulk" @click="bulkOpen = !bulkOpen"><Icon name="check" size="sm" />排出率をまとめて変更</button>
          </span>
          <span class="small muted">等級ごとの合計は右の %</span>
        </div>
        <div v-if="bulkOpen && rarityRows.length" id="ge-bulk" class="card-b ge-bulk">
          <ul class="ge-rr">
            <li v-for="r in rarityRows" :key="r.tag.local_id">
              <Rarity box :name="isLoseTag(r.tag) ? null : r.tag.name" :color="r.tag.color" :lose="isLoseTag(r.tag)" />
              <span class="grow muted small num">{{ r.count }} 個</span>
              <span class="unit ge-pct"><input class="pt" inputmode="decimal" :value="round(r.sum)" :aria-label="`${r.tag.name} の確率`"
                @change="setRarityRate(r.tag.local_id, Number(($event.target as HTMLInputElement).value))" /><span>%</span></span>
            </li>
            <li class="ge-total"><span class="grow">合計</span><span class="num" :class="{ err: Math.abs(weightTotal - 100) > 0.01 }">{{ round(weightTotal) }}%</span></li>
          </ul>
          <RateExamples :rows="exampleRows" @apply="applyExample" />
        </div>

        <template v-if="g.prizes.length">
          <div class="card-b ge-tools">
            <label class="field ge-q">景品の名前で検索<input v-model="q" type="search" autocomplete="off" /></label>
            <span class="small muted num">{{ g.prizes.length }} 件</span>
          </div>
          <details v-for="x in groups" :key="x.key" class="ge-grp" :open="!!q.trim() || !closed.has(x.key)" @toggle="onToggle(x.key, $event)">
            <summary class="ge-gh"><Icon name="chevron" size="sm" class="chev" /><Rarity box :name="x.name" :color="x.color" :lose="x.lose" /><span class="grow small muted num">{{ q.trim() ? `${x.hits.length} / ` : '' }}{{ x.list.length }} 件</span><span class="ge-rate num">{{ fmtRate(x.pct) }}%</span></summary>
            <ul class="ge-rows">
              <li v-for="p in x.hits" :key="p.local_id" :class="{ on: selId === p.local_id }">
                <button class="ge-row" type="button" :aria-expanded="selId === p.local_id" :aria-controls="`pe-${p.local_id}`" @click="selId = selId === p.local_id ? null : p.local_id">
                  <span class="ge-rm"><span class="ge-rt">{{ p.name }}</span><span v-if="p.is_lose || p.stock_quantity != null" class="ge-rs">{{ p.is_lose ? `メッセージ「${p.lose_message ?? ''}」` : `在庫 ${p.stock_quantity}` }}</span></span>
                  <span class="ge-rate num">{{ fmtRate(rates.get(p.local_id) ?? 0) }}%</span>
                </button>
                <div v-if="selId === p.local_id" :id="`pe-${p.local_id}`" class="ge-edit">
                  <label class="field">名前<input :value="p.name" maxlength="80" autocomplete="off" :aria-invalid="!!prizeNameErr[p.local_id]" :aria-describedby="`pe-name-err-${p.local_id}`" @change="renamePrize(p, $event)" /></label>
                  <label class="field">レアリティ<select :value="p.tag_local_id ?? ''" @change="setTag(p, ($event.target as HTMLSelectElement).value)">
                    <option v-for="t in sortedTags" :key="t.local_id" :value="t.local_id">{{ t.name }}</option>
                  </select></label>
                  <p :id="`pe-name-err-${p.local_id}`" class="err ge-span" role="alert"><template v-if="prizeNameErr[p.local_id]"><Icon name="alert" size="sm" />{{ prizeNameErr[p.local_id] }}</template></p>
                  <div class="ge-editf">
                    <span class="small muted num">確率 {{ fmtRate(rates.get(p.local_id) ?? 0) }}%</span>
                    <button class="btn quiet danger" type="button" @click="removePrize(p); selId = null"><Icon name="trash" size="sm" />削除</button>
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
            <button class="btn" type="button" :disabled="g.pity_rules.length >= 5" @click="addPity"><Icon name="plus" size="sm" />天井を追加</button>
          </div>
          <div class="card-b ge-rules">
            <fieldset v-if="g.pity_count != null" class="ge-rule">
              <legend class="sr-only">残り全部確定</legend>
              <select :value="'all'" aria-label="残り全部確定 の種類" @change="setCountType(($event.target as HTMLSelectElement).value)">
                <option v-for="t in PITY_TYPES" :key="t.v" :value="t.v">{{ t.label }}</option>
              </select>
              <div class="ge-sent">
                <span class="unit ge-n"><input class="pt" inputmode="numeric" :value="g.pity_count" aria-label="残り全部確定 の値" :aria-invalid="g.pity_count < 1" aria-describedby="pt-all"
                  @change="g.pity_count = Math.floor(Number(($event.target as HTMLInputElement).value) || 0)" /><span>連</span></span>
                <span class="grow small muted">未排出の当たりをすべて</span>
                <button class="btn icon quiet" type="button" aria-label="残り全部確定 を削除" @click="g.pity_count = null"><Icon name="x" /></button>
              </div>
              <p id="pt-all" class="err" role="alert">{{ g.pity_count < 1 ? 'n は 1 以上' : '' }}</p>
            </fieldset>
            <fieldset v-for="(r, i) in g.pity_rules" :key="i" class="ge-rule">
              <legend class="sr-only">天井 {{ i + 1 }}</legend>
              <select :value="r.type" :aria-label="`天井 ${i + 1} の種類`" @change="setRuleType(i, ($event.target as HTMLSelectElement).value)">
                <option v-for="t in PITY_TYPES" :key="t.v" :value="t.v" :disabled="t.v === 'all' && g.pity_count != null">{{ t.label }}</option>
              </select>
              <div class="ge-sent">
                <span class="unit ge-n"><input class="pt" inputmode="numeric" :value="r.n" :aria-label="`天井 ${i + 1} の値`" :aria-invalid="!!pityProblem(r)" :aria-describedby="`pt-${i}`"
                  @change="r.n = Math.floor(Number(($event.target as HTMLInputElement).value) || 0)" /><span>{{ r.type === 'total_pt' ? 'pt' : '連' }}</span></span>
                <select class="grow" :value="rewardValue(r)" :aria-label="`天井 ${i + 1} の景品`" @change="setReward(r, ($event.target as HTMLSelectElement).value)">
                  <option v-for="t in sortedTags.filter((t) => !isLoseTag(t))" :key="t.local_id" :value="`t:${t.local_id}`">{{ t.name }} 以上</option>
                  <option v-for="p in g.prizes.filter((p) => !p.is_lose)" :key="p.local_id" :value="`p:${p.local_id}`">{{ p.name }}</option>
                  <option value="choice" :disabled="r.type === 'per_draw'">任意の景品と交換</option>
                </select>
                <select v-model.number="r.quantity" class="ge-qty" :aria-label="`天井 ${i + 1} の個数`">
                  <option v-for="n in 10" :key="n" :value="n">×{{ n }}</option>
                </select>
                <button class="btn icon quiet" type="button" :aria-label="`天井 ${i + 1} を削除`" @click="g.pity_rules.splice(i, 1)"><Icon name="x" /></button>
              </div>
              <p :id="`pt-${i}`" class="err" role="alert">{{ pityProblem(r) ?? '' }}</p>
              <label v-if="r.type === 'per_draw' && g.pt.haipos_free_rolls" class="check"><input v-model="r.include_haipos" type="checkbox" /><span class="grow">配ポスの無料分を連数に含める</span></label>
            </fieldset>
            <p v-if="g.pity_count == null && !g.pity_rules.length" class="small muted">天井はまだありません。</p>
          </div>
        </section>

        <RateSim :gacha="g" :tags="ws.tags" />

        <section class="card" aria-labelledby="set-h">
          <div class="card-h"><h2 id="set-h">設定</h2></div>
          <div class="card-b ge-base">
            <label class="field">ガチャの名前
              <input :value="g.name" maxlength="60" autocomplete="off" :aria-invalid="!!fieldErr.gachaName" aria-describedby="ge-name-err" @change="setGachaName($event)" />
            </label>
            <label class="field ge-ppr">1 回
              <span class="unit"><input class="pt" inputmode="numeric" :value="g.pt.pt_per_roll ?? ''" placeholder="回数だけ" :aria-invalid="!!fieldErr.ptPerRoll" aria-describedby="ge-ppr-err"
                @change="setPtPerRoll($event)" /><span>pt</span></span>
            </label>
            <p id="ge-name-err" class="err ge-span" role="alert"><template v-if="fieldErr.gachaName"><Icon name="alert" size="sm" />{{ fieldErr.gachaName }}</template></p>
            <p id="ge-ppr-err" class="err ge-span" role="alert"><template v-if="fieldErr.ptPerRoll"><Icon name="alert" size="sm" />{{ fieldErr.ptPerRoll }}</template></p>
          </div>
          <div class="folds ge-folds">
            <details class="fold">
              <summary>まとめ買い<span class="val num">{{ g.pt.bundles.map((b) => `${b.rolls}連 ${b.pt.toLocaleString('ja-JP')}pt`).join('、') || 'なし' }}</span></summary>
              <div class="body">
                <div v-for="(b, i) in g.pt.bundles" :key="i" class="ge-bundle">
                  <div class="row">
                    <span class="unit grow"><input class="pt" inputmode="numeric" :value="b.rolls" :aria-label="`まとめ買い ${i + 1} の連数`" :aria-invalid="!!bundleProblem(b, g.pt.pt_per_roll)" :aria-describedby="`bd-${i}`"
                      @change="b.rolls = Math.floor(Number(($event.target as HTMLInputElement).value) || 0)" /><span>連</span></span>
                    <span class="unit grow"><input class="pt" inputmode="numeric" :value="b.pt" :aria-label="`まとめ買い ${i + 1} の pt`" :aria-invalid="!!bundleProblem(b, g.pt.pt_per_roll)" :aria-describedby="`bd-${i}`"
                      @change="b.pt = Math.floor(Number(($event.target as HTMLInputElement).value) || 0)" /><span>pt</span></span>
                    <button class="btn icon quiet" type="button" :aria-label="`まとめ買い ${i + 1} を削除`" @click="g.pt.bundles.splice(i, 1)"><Icon name="x" /></button>
                  </div>
                  <p :id="`bd-${i}`" class="err" role="alert">{{ bundleProblem(b, g.pt.pt_per_roll) ?? '' }}</p>
                </div>
                <button class="btn quiet ge-start" type="button" :disabled="g.pt.bundles.length >= 5 || g.pt.pt_per_roll == null" @click="addBundle">まとめ買いを追加</button>
              </div>
            </details>

            <details class="fold">
              <summary>配ポス特典<span class="val num">{{ g.pt.haipos_free_rolls ? `${g.pt.haipos_free_rolls}回無料` : 'なし' }}</span></summary>
              <div class="body">
                <label class="field">1 人 1 回の無料回数
                  <span class="unit"><input class="pt" inputmode="numeric" :value="g.pt.haipos_free_rolls ?? ''" placeholder="なし" :aria-invalid="!!fieldErr.haipos" aria-describedby="ge-haipos-err"
                    @change="setHaipos($event)" /><span>回</span></span>
                </label>
                <p id="ge-haipos-err" class="err" role="alert"><template v-if="fieldErr.haipos"><Icon name="alert" size="sm" />{{ fieldErr.haipos }}</template></p>
              </div>
            </details>

            <details class="fold">
              <summary>コンプ<span class="val num">{{ ptLabel(g.pt.comp_pt) || 'なし' }}</span></summary>
              <div class="body">
                <label class="field">全種類の当たりを 1 個ずつ
                  <span class="unit"><input class="pt" inputmode="numeric" :value="g.pt.comp_pt ?? ''" placeholder="なし" :aria-invalid="!!fieldErr.compPt" aria-describedby="ge-comp-err"
                    @change="setCompPt($event)" /><span>pt</span></span>
                </label>
                <p id="ge-comp-err" class="err" role="alert"><template v-if="fieldErr.compPt"><Icon name="alert" size="sm" />{{ fieldErr.compPt }}</template></p>
              </div>
            </details>

            <details class="fold">
              <summary>引き方・在庫<span class="val">{{ g.draw_mode === 'repeatable' ? '重複あり' : g.draw_mode === 'exhaustible_target' ? '1 人ごとに引切' : '全体で引切' }}</span></summary>
              <div class="body">
                <fieldset class="seg" aria-label="引き方">
                  <label><input v-model="g.draw_mode" type="radio" value="repeatable" />重複あり</label>
                  <label><input v-model="g.draw_mode" type="radio" value="exhaustible_target" />引切・1 人</label>
                  <label><input v-model="g.draw_mode" type="radio" value="exhaustible_set" />引切・全体</label>
                </fieldset>
                <ul class="list">
                  <li v-for="p in g.prizes.filter((p) => !p.is_lose)" :key="p.local_id" class="ge-stock-li">
                    <div class="item">
                      <span class="grow title">{{ p.name }}</span>
                      <span class="unit ge-stock"><input class="pt" inputmode="numeric" :value="p.stock_quantity ?? ''" placeholder="無制限" :aria-label="`${p.name} の在庫`"
                        :aria-invalid="!!stockErr[p.local_id]" :aria-describedby="`fold-stock-err-${p.local_id}`" @change="setStock(p, $event)" /><span>個</span></span>
                    </div>
                    <p :id="`fold-stock-err-${p.local_id}`" class="err" role="alert"><template v-if="stockErr[p.local_id]"><Icon name="alert" size="sm" />{{ stockErr[p.local_id] }}</template></p>
                  </li>
                </ul>
              </div>
            </details>

            <details v-if="loses.length" class="fold">
              <summary>ハズレ<span class="val">{{ loses.length }} 個</span></summary>
              <div class="body">
                <label v-for="p in loses" :key="p.local_id" class="field">{{ p.name }} のメッセージ
                  <input :value="p.lose_message ?? ''" maxlength="100" placeholder="なし" autocomplete="off"
                    @change="p.lose_message = ($event.target as HTMLInputElement).value.trim() || null" />
                </label>
              </div>
            </details>

            <details ref="tagsFold" class="fold">
              <summary>レアリティ<span class="val">{{ rarities.map((t) => t.name).join('・') }}</span></summary>
              <div class="body">
                <ul class="list">
                  <li v-for="(t, i) in rarities" :key="t.local_id" class="ge-tagrow">
                    <input v-model="t.color" class="ge-color" type="color" :aria-label="`${t.name} の色`" />
                    <input :value="t.name" class="inline grow" maxlength="20" :aria-label="`${t.name} の名前`" :aria-invalid="rarityInvalid === t.local_id" aria-describedby="ge-tag-err" @change="renameRarity(t, $event)" />
                    <span class="muted small num">{{ usedBy(t) }}</span>
                    <button class="btn icon quiet" type="button" :aria-label="`${t.name} を上へ`" :disabled="i === 0" @click="moveRarity(i, -1)"><Icon name="arrowUp" /></button>
                    <button class="btn icon quiet" type="button" :aria-label="`${t.name} を下へ`" :disabled="i === rarities.length - 1" @click="moveRarity(i, 1)"><Icon name="arrowDown" /></button>
                    <button class="btn icon quiet" type="button" :aria-label="`${t.name} を削除`" :disabled="rarities.length < 2" @click="removeRarity(t)"><Icon name="x" /></button>
                  </li>
                  <li>
                    <form class="ge-tagrow" @submit.prevent="addRarity">
                      <input v-model="newColor" class="ge-color" type="color" aria-label="追加するレアリティの色" />
                      <input v-model="newRarity" class="inline grow" maxlength="20" list="rarity-presets" placeholder="レアリティを追加…" aria-label="追加するレアリティの名前" enterkeyhint="done" />
                      <datalist id="rarity-presets"><option v-for="p in presetsLeft" :key="p.name" :value="p.name" /></datalist>
                      <button class="btn quiet" type="submit" :disabled="!newRarity.trim()">追加</button>
                    </form>
                  </li>
                </ul>
                <p id="ge-tag-err" class="err" role="alert"><template v-if="fieldErr.rarityName"><Icon name="alert" size="sm" />{{ fieldErr.rarityName }}</template></p>
              </div>
            </details>
          </div>
        </section>

        <section class="card" aria-labelledby="pl-h">
          <div class="card-h"><h2 id="pl-h">置き場所</h2><span class="gtag">この端末</span></div>
          <div class="card-b ge-place">
            <p class="small muted">この端末のブラウザに保存したガチャです。</p>
            <div class="ge-acts">
              <button class="btn" type="button" @click="duplicate"><Icon name="copy" size="sm" />複製</button>
              <button class="btn quiet danger" type="button" @click="del"><Icon name="trash" size="sm" />このガチャを削除</button>
            </div>
          </div>
        </section>
      </div>
    </div>
    <ConfirmSheet ref="confirmSheet" />
  </main>
</template>

<style scoped>
.ge-total { min-height: 44px; font-weight: 600; }
</style>
