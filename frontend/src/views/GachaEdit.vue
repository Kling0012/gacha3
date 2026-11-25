<script setup lang="ts">
import PasteRows from '../components/PasteRows.vue'
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import BackLink from '../components/BackLink.vue'
import { isLoseTag, LOSE_TAG_ID, nextTopOrder, RARITY_PRESETS, sortTags } from '../domain/tags.ts'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import RateSim from '../components/RateSim.vue'
import RateExamples from '../components/RateExamples.vue'
import { weightsFor } from '../domain/rateExamples.ts'
import { bundleProblem } from '../domain/pt.ts'
import { prizeRates } from '../domain/draw.ts'
import { uid } from '../domain/templates.ts'
import type { Gacha, PityRule, PityType, Prize, Tag } from '../domain/types.ts'
import { findGacha, ready, removeGacha, ws } from '../store/workspace.ts'
import { toast } from '../toast.ts'

const props = defineProps<{ id: string }>()
const router = useRouter()
const g = computed(() => findGacha(props.id))

const tagMap = computed(() => new Map(ws.tags.map((t) => [t.local_id, t])))
const sortedTags = computed(() => sortTags(ws.tags))
const rates = computed(() => (g.value ? prizeRates(g.value) : new Map<string, number>()))
const fmtRate = (n: number) => (n >= 10 ? n.toFixed(0) : n >= 1 ? n.toFixed(1) : n.toFixed(2)).replace(/\.0+$/, '')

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
  toast(`「${p.name}」を消しました`, { label: '元に戻す', run: () => { gacha.prizes = prizes; gacha.pity_rules = rules } })
}
function setTag(p: Prize, tagId: string) {
  p.tag_local_id = tagId
  p.is_lose = tagId === LOSE_TAG_ID
}

// 数の欄（空 = 使わない）
function optInt(v: string): number | null {
  const n = Number(v)
  return v.trim() === '' || !Number.isFinite(n) || n < 1 ? null : Math.floor(n)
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
  toast(`「${t.name}」を消しました。景品は ${to.name} へ移しました`, { label: '元に戻す', run: () => { ws.tags = before.tags; ws.gachas = before.gachas } })
}
const loses = computed(() => g.value?.prizes.filter((p) => p.is_lose) ?? [])

function duplicate() {
  if (!g.value) return
  const c = JSON.parse(JSON.stringify(g.value)) as Gacha
  c.local_id = uid('g')
  c.name = `${g.value.name} のコピー`
  ws.gachas.push(c)
  toast('複製しました')
  router.push(`/local/g/${c.local_id}`)
}

function del() {
  if (!g.value || !confirm(`「${g.value.name}」と引いた記録を消します`)) return
  removeGacha(g.value.local_id)
  router.replace('/local')
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/local" label="ガチャ一覧へ" />
      <h1>{{ g?.name || 'ガチャ' }}</h1>
      <RouterLink v-if="g" class="btn primary" :to="`/local/g/${g.local_id}/run`"><Icon name="play" size="sm" />回す</RouterLink>
    </header>

    <div v-if="ready && !g" class="empty"><Icon name="box" /><p>このガチャはありません</p><RouterLink class="btn" to="/local">一覧へ</RouterLink></div>

    <div v-if="g" class="stack">
      <div class="grid2 head">
        <label class="field">ガチャの名前
          <input v-model="g.name" maxlength="60" autocomplete="off" />
        </label>
        <label class="field">1 回
          <span class="unit"><input class="pt" inputmode="numeric" :value="g.pt.pt_per_roll ?? ''" placeholder="回数だけ"
            @change="g.pt.pt_per_roll = optInt(($event.target as HTMLInputElement).value)" /><span>pt</span></span>
        </label>
      </div>

      <section class="section" aria-labelledby="prizes-h">
        <h2 id="prizes-h">景品 <span class="num">{{ g.prizes.length }}</span></h2>
        <ul class="list">
          <li v-for="p in g.prizes" :key="p.local_id" class="prize">
            <select class="tag" :value="p.tag_local_id ?? ''" :aria-label="`${p.name} のレアリティ`" :style="{ '--c': tagMap.get(p.tag_local_id ?? '')?.color }"
              @change="setTag(p, ($event.target as HTMLSelectElement).value)">
              <option v-for="t in sortedTags" :key="t.local_id" :value="t.local_id">{{ t.name }}</option>
            </select>
            <input v-model.lazy="p.name" class="inline grow" maxlength="80" :aria-label="'景品の名前'" />
            <span class="rate muted num small">{{ fmtRate(rates.get(p.local_id) ?? 0) }}%</span>
            <button class="btn icon quiet" type="button" :aria-label="`${p.name} を消す`" @click="removePrize(p)">
              <Icon name="x" />
            </button>
          </li>
          <li>
            <form class="prize add" @submit.prevent="addPrize">
              <select v-model="newTag" class="tag" aria-label="追加する景品のレアリティ" :style="{ '--c': tagMap.get(newTag)?.color }">
                <option v-for="t in sortedTags" :key="t.local_id" :value="t.local_id">{{ t.name }}</option>
              </select>
              <input ref="nameInput" v-model="newName" class="inline grow" maxlength="80" placeholder="景品を追加…" aria-label="追加する景品の名前" enterkeyhint="done" />
              <button class="btn quiet" type="submit" :disabled="!newName.trim()">追加</button>
            </form>
            <PasteRows :existing="g.prizes.map((p) => p.name)" @add="addMany" />
          </li>
        </ul>
      </section>

      <section v-if="rarityRows.length" class="section" aria-labelledby="rate-h">
        <h2 id="rate-h">確率</h2>
        <ul class="list">
          <li v-for="r in rarityRows" :key="r.tag.local_id" class="item">
            <Rarity class="grow" :name="r.tag.name" :color="r.tag.color" />
            <span class="muted small num">{{ r.count }} 個</span>
            <span class="unit rate-in"><input class="pt" inputmode="decimal" :value="round(r.sum)" :aria-label="`${r.tag.name} の確率`"
              @change="setRarityRate(r.tag.local_id, Number(($event.target as HTMLInputElement).value))" /><span>%</span></span>
          </li>
          <li class="item total">
            <span class="grow">合計</span>
            <span class="num" :class="{ err: Math.abs(weightTotal - 100) > 0.01 }">{{ round(weightTotal) }}%</span>
          </li>
        </ul>
        <RateExamples :rows="exampleRows" @apply="applyExample" />
      </section>

      <div class="folds">
        <details class="fold">
          <summary>レアリティ<span class="val">{{ rarities.map((t) => t.name).join('・') }}</span></summary>
          <div class="body">
            <ul class="list">
              <li v-for="(t, i) in rarities" :key="t.local_id" class="rty">
                <input v-model="t.color" class="swatch" type="color" :aria-label="`${t.name} の色`" />
                <input v-model.lazy="t.name" class="inline grow" maxlength="20" :aria-label="`${t.name} の名前`" @change="t.name = t.name.trim() || 'レアリティ'" />
                <span class="muted small num">{{ usedBy(t) }}</span>
                <button class="btn icon quiet" type="button" :aria-label="`${t.name} を上へ`" :disabled="i === 0" @click="moveRarity(i, -1)"><Icon name="arrowUp" /></button>
                <button class="btn icon quiet" type="button" :aria-label="`${t.name} を下へ`" :disabled="i === rarities.length - 1" @click="moveRarity(i, 1)"><Icon name="arrowDown" /></button>
                <button class="btn icon quiet" type="button" :aria-label="`${t.name} を消す`" :disabled="rarities.length < 2" @click="removeRarity(t)"><Icon name="x" /></button>
              </li>
              <li>
                <form class="rty add" @submit.prevent="addRarity">
                  <input v-model="newColor" class="swatch" type="color" aria-label="追加するレアリティの色" />
                  <input v-model="newRarity" class="inline grow" maxlength="20" list="rarity-presets" placeholder="レアリティを追加…" aria-label="追加するレアリティの名前" enterkeyhint="done" />
                  <datalist id="rarity-presets"><option v-for="p in presetsLeft" :key="p.name" :value="p.name" /></datalist>
                  <button class="btn quiet" type="submit" :disabled="!newRarity.trim()">追加</button>
                </form>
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

        <details class="fold">
          <summary>まとめ買い<span class="val num">{{ g.pt.bundles.map((b) => `${b.rolls}連 ${b.pt.toLocaleString('ja-JP')}pt`).join('、') || 'なし' }}</span></summary>
          <div class="body">
            <div v-for="(b, i) in g.pt.bundles" :key="i" class="bundle">
              <div class="row">
                <span class="unit grow"><input class="pt" inputmode="numeric" :value="b.rolls" :aria-label="`まとめ買い ${i + 1} の連数`" :aria-invalid="!!bundleProblem(b, g.pt.pt_per_roll)"
                  @change="b.rolls = Math.floor(Number(($event.target as HTMLInputElement).value) || 0)" /><span>連</span></span>
                <span class="unit grow"><input class="pt" inputmode="numeric" :value="b.pt" :aria-label="`まとめ買い ${i + 1} の pt`" :aria-invalid="!!bundleProblem(b, g.pt.pt_per_roll)"
                  @change="b.pt = Math.floor(Number(($event.target as HTMLInputElement).value) || 0)" /><span>pt</span></span>
                <button class="btn icon quiet" type="button" :aria-label="`まとめ買い ${i + 1} を消す`" @click="g.pt.bundles.splice(i, 1)">
                  <Icon name="x" />
                </button>
              </div>
              <p v-if="bundleProblem(b, g.pt.pt_per_roll)" class="err">{{ bundleProblem(b, g.pt.pt_per_roll) }}</p>
            </div>
            <button class="btn quiet add-btn" type="button" :disabled="g.pt.bundles.length >= 5 || g.pt.pt_per_roll == null" @click="addBundle">まとめ買いを追加</button>
          </div>
        </details>

        <details class="fold">
          <summary>配ポス特典<span class="val num">{{ g.pt.haipos_free_rolls ? `${g.pt.haipos_free_rolls}回無料` : 'なし' }}</span></summary>
          <div class="body">
            <label class="field">1 人 1 回だけ無料で引ける回数
              <span class="unit"><input class="pt" inputmode="numeric" :value="g.pt.haipos_free_rolls ?? ''" placeholder="なし"
                @change="g.pt.haipos_free_rolls = optInt(($event.target as HTMLInputElement).value)" /><span>回</span></span>
            </label>
          </div>
        </details>

        <details class="fold">
          <summary>コンプ<span class="val num">{{ ptLabel(g.pt.comp_pt) || 'なし' }}</span></summary>
          <div class="body">
            <label class="field">当たりを全部 1 個ずつ
              <span class="unit"><input class="pt" inputmode="numeric" :value="g.pt.comp_pt ?? ''" placeholder="なし"
                @change="g.pt.comp_pt = optInt(($event.target as HTMLInputElement).value)" /><span>pt</span></span>
            </label>
          </div>
        </details>

        <details class="fold">
          <summary>天井<span class="val">{{ pitySummary }}</span></summary>
          <div class="body">
            <fieldset v-if="g.pity_count != null" class="pity">
              <legend class="sr-only">残り全部確定</legend>
              <select :value="'all'" aria-label="残り全部確定 の形" @change="setCountType(($event.target as HTMLSelectElement).value)">
                <option v-for="t in PITY_TYPES" :key="t.v" :value="t.v">{{ t.label }}</option>
              </select>
              <div class="row">
                <span class="unit grow"><input class="pt" inputmode="numeric" :value="g.pity_count" aria-label="残り全部確定 の n" :aria-invalid="g.pity_count < 1"
                  @change="g.pity_count = Math.floor(Number(($event.target as HTMLInputElement).value) || 0)" /><span>連</span></span>
                <span class="grow muted small">持っていない当たりを全部</span>
                <button class="btn icon quiet" type="button" aria-label="残り全部確定 を消す" @click="g.pity_count = null">
                  <Icon name="x" />
                </button>
              </div>
              <p v-if="g.pity_count < 1" class="err">n は 1 以上</p>
            </fieldset>
            <fieldset v-for="(r, i) in g.pity_rules" :key="i" class="pity">
              <legend class="sr-only">天井 {{ i + 1 }}</legend>
              <select :value="r.type" :aria-label="`天井 ${i + 1} の形`" @change="setRuleType(i, ($event.target as HTMLSelectElement).value)">
                <option v-for="t in PITY_TYPES" :key="t.v" :value="t.v" :disabled="t.v === 'all' && g.pity_count != null">{{ t.label }}</option>
              </select>
              <div class="row">
                <span class="unit grow"><input class="pt" inputmode="numeric" :value="r.n" :aria-label="`天井 ${i + 1} の n`" :aria-invalid="!!pityProblem(r)"
                  @change="r.n = Math.floor(Number(($event.target as HTMLInputElement).value) || 0)" /><span>{{ r.type === 'total_pt' ? 'pt' : '連' }}</span></span>
                <select class="grow" :value="rewardValue(r)" :aria-label="`天井 ${i + 1} で出す物`" @change="setReward(r, ($event.target as HTMLSelectElement).value)">
                  <option v-for="t in sortedTags.filter((t) => !isLoseTag(t))" :key="t.local_id" :value="`t:${t.local_id}`">{{ t.name }} 以上</option>
                  <option v-for="p in g.prizes.filter((p) => !p.is_lose)" :key="p.local_id" :value="`p:${p.local_id}`">{{ p.name }}</option>
                  <option value="choice" :disabled="r.type === 'per_draw'">好きな物と交換</option>
                </select>
                <select v-model.number="r.quantity" class="qty" :aria-label="`天井 ${i + 1} の個数`">
                  <option v-for="q in 10" :key="q" :value="q">×{{ q }}</option>
                </select>
                <button class="btn icon quiet" type="button" :aria-label="`天井 ${i + 1} を消す`" @click="g.pity_rules.splice(i, 1)">
                  <Icon name="x" />
                </button>
              </div>
              <p v-if="pityProblem(r)" class="err">{{ pityProblem(r) }}</p>
              <details v-if="r.type === 'per_draw' && g.pt.haipos_free_rolls" class="ropt">
                <summary>細かい設定<span class="val">{{ r.include_haipos ? '配ポスも数える' : '' }}</span></summary>
                <label class="check"><input v-model="r.include_haipos" type="checkbox" /><span class="grow">配ポスの無料分も連数に入れる</span></label>
              </details>
            </fieldset>
            <button class="btn quiet add-btn" type="button" :disabled="g.pity_rules.length >= 5" @click="addPity">天井を追加</button>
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
              <li v-for="p in g.prizes.filter((p) => !p.is_lose)" :key="p.local_id" class="item">
                <span class="grow title">{{ p.name }}</span>
                <span class="unit stock"><input class="pt" inputmode="numeric" :value="p.stock_quantity ?? ''" placeholder="無制限" :aria-label="`${p.name} の在庫`"
                  @change="p.stock_quantity = optInt(($event.target as HTMLInputElement).value)" /><span>個</span></span>
              </li>
            </ul>
          </div>
        </details>

        <RateSim :gacha="g" :tags="ws.tags" />
      </div>

      <div class="row ends">
        <button class="btn quiet" type="button" @click="duplicate"><Icon name="copy" size="sm" />複製</button>
        <button class="btn quiet danger" type="button" @click="del"><Icon name="trash" size="sm" />このガチャを消す</button>
      </div>
    </div>
  </main>
</template>

<style scoped>
.head { grid-template-columns: 1fr 120px; padding-top: 8px; }
@media (max-width: 299px) { .head { grid-template-columns: 1fr; } }
.prize { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-1); min-height: 56px; padding: 4px 4px 4px 8px; }
.prize .grow { flex-basis: 96px; }
.prize .grow { flex: 1; min-width: 0; }
.tag { width: 88px; flex: none; min-height: 44px; padding: 0 6px 0 22px; font-size: 13px; font-weight: 600; border-color: transparent; background: radial-gradient(circle at 11px 50%, var(--c, var(--color-muted-foreground)) 4px, transparent 4.5px) var(--color-muted); }
.rate { width: 44px; text-align: right; flex: none; }
.rate-in { width: 104px; }
.rate-in input, .stock input { min-height: 40px; }
.stock { width: 120px; }
.total { min-height: 44px; font-weight: 600; }
.add { background: var(--color-muted); }
.add .tag { background-color: var(--color-card); }
.add input::placeholder { color: var(--color-muted-foreground); }
.bundle { display: grid; gap: 4px; }
.pity { display: grid; gap: 8px; margin: 0; padding: 10px; border: 1px solid var(--color-border); border-radius: 10px; }
.pity .qty { width: 72px; flex: none; }
.add-btn { justify-self: start; }
.ends { justify-content: center; margin-top: 16px; }
.rty { display: flex; align-items: center; gap: var(--space-1); min-height: 56px; padding: 4px 4px 4px 8px; }
.rty .grow { flex: 1; min-width: 0; }
.swatch { width: 44px; min-height: 44px; padding: 4px; flex: none; }
.ropt > summary { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; font-size: var(--text-sm); font-weight: 600; color: var(--color-muted-foreground); cursor: pointer; }
.ropt .val { margin-left: auto; font-weight: 400; }
.ropt .check { display: flex; align-items: center; gap: var(--space-3); min-height: 44px; }
</style>
