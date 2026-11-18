<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import BackLink from '../components/BackLink.vue'
import Rarity from '../components/Rarity.vue'
import { bundleProblem } from '../domain/pt.ts'
import { prizeRates } from '../domain/draw.ts'
import { uid } from '../domain/templates.ts'
import type { PityRule, PityType, Prize } from '../domain/types.ts'
import { findGacha, ready, removeGacha, ws } from '../store/workspace.ts'
import { toast } from '../toast.ts'

const props = defineProps<{ id: string }>()
const router = useRouter()
const g = computed(() => findGacha(props.id))

const tagMap = computed(() => new Map(ws.tags.map((t) => [t.local_id, t])))
const sortedTags = computed(() => [...ws.tags].sort((a, b) => a.sort_order - b.sort_order))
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

// 景品の追加
const newName = ref('')
const newTag = ref('t-r')
const nameInput = ref<HTMLInputElement>()
function addPrize() {
  if (!g.value || !newName.value.trim()) return
  const same = g.value.prizes.filter((p) => p.tag_local_id === newTag.value)
  const tag = tagMap.value.get(newTag.value)
  const weight = same.length ? same.reduce((s, p) => s + p.weight, 0) / same.length : Math.max(1, tag?.probability ?? 10)
  g.value.prizes.push({
    local_id: uid('p'), name: newName.value.trim(), tag_local_id: newTag.value, weight,
    is_lose: tag?.name === 'ハズレ', lose_message: null, stock_quantity: null,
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
  p.is_lose = tagMap.value.get(tagId)?.name === 'ハズレ'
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
const PITY_TYPES: { v: PityType; label: string }[] = [
  { v: 'per_draw', label: '確定枠（1 回で n 連以上）' },
  { v: 'every_n', label: 'n 連ごと' },
  { v: 'total_count', label: '回数天井（累計 n 連）' },
  { v: 'total_pt', label: 'pt 天井（累計 n pt）' },
]
function addPity() {
  if (!g.value || g.value.pity_rules.length >= 5) return
  const top = sortedTags.value.find((t) => g.value!.prizes.some((p) => p.tag_local_id === t.local_id && !p.is_lose))
  g.value.pity_rules.push({ type: 'total_count', n: 100, quantity: 1, reward: top ? { kind: 'tag_at_least', tag_local_id: top.local_id } : { kind: 'choice' } })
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
  const n = g.value?.pity_rules.length ?? 0
  return n ? `${n} 件` : 'なし'
})

function del() {
  if (!g.value || !confirm(`「${g.value.name}」と引いた記録を消します`)) return
  removeGacha(g.value.local_id)
  router.replace('/local')
}
</script>

<template>
  <main class="page">
    <header class="bar">
      <BackLink to="/local" label="ガチャ一覧へ" />
      <h1>{{ g?.name || 'ガチャ' }}</h1>
      <RouterLink v-if="g" class="btn primary" :to="`/local/g/${g.local_id}/run`">回す</RouterLink>
    </header>

    <p v-if="ready && !g" class="empty muted">このガチャはありません <RouterLink to="/local">一覧へ</RouterLink></p>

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
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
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
      </section>

      <div class="folds">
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
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
                </button>
              </div>
              <p v-if="bundleProblem(b, g.pt.pt_per_roll)" class="err">{{ bundleProblem(b, g.pt.pt_per_roll) }}</p>
            </div>
            <button class="btn quiet add-btn" type="button" :disabled="g.pt.bundles.length >= 5 || g.pt.pt_per_roll == null" @click="addBundle">まとめ買いを足す</button>
          </div>
        </details>

        <details class="fold">
          <summary>配ポス特典<span class="val num">{{ g.pt.haipos_free_rolls ? `${g.pt.haipos_free_rolls}回無料` : 'なし' }}</span></summary>
          <div class="body">
            <label class="field">無料の回数（1 人 1 回まで）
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
            <fieldset v-for="(r, i) in g.pity_rules" :key="i" class="pity">
              <legend class="sr-only">天井 {{ i + 1 }}</legend>
              <select v-model="r.type" :aria-label="`天井 ${i + 1} の形`">
                <option v-for="t in PITY_TYPES" :key="t.v" :value="t.v">{{ t.label }}</option>
              </select>
              <div class="row">
                <span class="unit grow"><input class="pt" inputmode="numeric" :value="r.n" :aria-label="`天井 ${i + 1} の n`" :aria-invalid="!!pityProblem(r)"
                  @change="r.n = Math.floor(Number(($event.target as HTMLInputElement).value) || 0)" /><span>{{ r.type === 'total_pt' ? 'pt' : '連' }}</span></span>
                <select class="grow" :value="rewardValue(r)" :aria-label="`天井 ${i + 1} で出す物`" @change="setReward(r, ($event.target as HTMLSelectElement).value)">
                  <option v-for="t in sortedTags.filter((t) => t.name !== 'ハズレ')" :key="t.local_id" :value="`t:${t.local_id}`">{{ t.name }} 以上</option>
                  <option v-for="p in g.prizes.filter((p) => !p.is_lose)" :key="p.local_id" :value="`p:${p.local_id}`">{{ p.name }}</option>
                  <option value="choice" :disabled="r.type === 'per_draw'">好きな物と交換</option>
                </select>
                <select v-model.number="r.quantity" class="qty" :aria-label="`天井 ${i + 1} の個数`">
                  <option v-for="q in 10" :key="q" :value="q">×{{ q }}</option>
                </select>
                <button class="btn icon quiet" type="button" :aria-label="`天井 ${i + 1} を消す`" @click="g.pity_rules.splice(i, 1)">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
                </button>
              </div>
              <p v-if="pityProblem(r)" class="err">{{ pityProblem(r) }}</p>
            </fieldset>
            <button class="btn quiet add-btn" type="button" :disabled="g.pity_rules.length >= 5" @click="addPity">天井を足す</button>
          </div>
        </details>

        <details class="fold">
          <summary>引き方・在庫<span class="val">{{ g.draw_mode === 'repeatable' ? '重複あり' : g.draw_mode === 'exhaustible_target' ? '引切（1 人ごと）' : '引切（全体）' }}</span></summary>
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
      </div>

      <button class="btn quiet danger del" type="button" @click="del">このガチャを消す</button>
    </div>
  </main>
</template>

<style scoped>
.head { grid-template-columns: 1fr 120px; padding-top: 8px; }
.prize { display: flex; align-items: center; gap: 4px; min-height: 52px; padding: 4px 4px 4px 8px; }
.prize .grow { flex: 1; min-width: 0; }
.tag { width: 88px; flex: none; min-height: 36px; padding: 0 6px 0 22px; font-size: 13px; font-weight: 600; border-color: transparent; background: radial-gradient(circle at 11px 50%, var(--c, var(--muted)) 4px, transparent 4.5px) var(--soft); }
.rate { width: 44px; text-align: right; flex: none; }
.rate-in { width: 104px; }
.rate-in input, .stock input { min-height: 36px; }
.stock { width: 120px; }
.total { min-height: 44px; font-weight: 600; }
.add { background: var(--soft); }
.add .tag { background-color: var(--bg); }
.add input::placeholder { color: var(--muted); }
.bundle { display: grid; gap: 4px; }
.pity { display: grid; gap: 8px; margin: 0; padding: 10px; border: 1px solid var(--line); border-radius: 10px; }
.pity .qty { width: 72px; flex: none; }
.add-btn { justify-self: start; }
.del { justify-self: center; margin-top: 16px; }
</style>
