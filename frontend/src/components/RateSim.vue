<script setup lang="ts">
// 排出率の目安（B-4）。開いた時だけ計算する。設定は読むだけ
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Rarity from './Rarity.vue'
import { prizeRates } from '../domain/draw.ts'
import { atLeastOne, simulate, type Sim } from '../domain/rateSim.ts'
import { sortTags } from '../domain/tags.ts'
import type { Gacha, Tag } from '../domain/types.ts'

const props = defineProps<{ gacha: Gacha; tags: Tag[] }>()
const open = ref(false)
// 前に打った連数をガチャごとに覚える。無ければまとめ買いの連数、確定枠の連数、10 の順
const N_KEY = `gacha3-ratesim-n-${props.gacha.local_id}`
const n = ref(Number(localStorage.getItem(N_KEY)) || props.gacha.pt.bundles[0]?.rolls || props.gacha.pity_rules.find((r) => r.type === 'per_draw')?.n || 10)
const sim = ref<Sim | null>(null)

const rows = computed(() => {
  const rates = prizeRates(props.gacha)
  const rate = (id: string) => (rates.get(id) ?? 0) / 100
  const out: { key: string; name: string; color?: string; rate: number; rarity: boolean; sub?: boolean }[] = []
  const prizeRow = (p: Gacha['prizes'][number], sub = false) => out.push({ key: p.local_id, name: p.name, rate: rate(p.local_id), rarity: false, sub })
  for (const t of sortTags(props.tags)) {
    const ps = props.gacha.prizes.filter((p) => p.tag_local_id === t.local_id)
    if (!ps.length) continue
    out.push({ key: `tag:${t.local_id}`, name: t.name, color: t.color, rate: ps.reduce((s, p) => s + rate(p.local_id), 0), rarity: true })
    ps.forEach((p) => prizeRow(p, true))
  }
  const known = new Set(props.tags.map((t) => t.local_id))
  // レアリティの無い景品・ハズレはどのレアリティの下にも入れない
  props.gacha.prizes.filter((p) => p.tag_local_id == null || !known.has(p.tag_local_id)).forEach((p) => prizeRow(p))
  return out
})

const pct = (x: number) => { const v = x * 100; return v > 0 && v < 0.01 ? '<0.01%' : `${(v >= 10 ? v.toFixed(1) : v.toFixed(2)).replace(/\.?0+$/, '')}%` }

// 1 万回。連数が大きい時は引く数の合計を 200 万までにして重くしない
const trials = computed(() => Math.max(100, Math.min(10000, Math.floor(2_000_000 / n.value))))
let run = 0
let timer: ReturnType<typeof setTimeout> | undefined
function restart() {
  const id = ++run
  sim.value = null
  clearTimeout(timer)
  if (!open.value) return
  timer = setTimeout(async () => {
    const g = JSON.parse(JSON.stringify(props.gacha)) as Gacha
    const s = await simulate(g, JSON.parse(JSON.stringify(props.tags)) as Tag[], n.value, trials.value, { stop: () => id !== run })
    if (s) sim.value = s
  }, 300)
}
watch([open, n, () => props.gacha, () => props.tags], restart, { deep: true })
onBeforeUnmount(() => { run++; clearTimeout(timer) })

function setN(v: string) {
  const x = Math.floor(Number(v))
  n.value = Number.isFinite(x) ? Math.min(1000, Math.max(1, x)) : n.value
  localStorage.setItem(N_KEY, String(n.value))
}
const real = (key: string) => (sim.value ? pct((sim.value.got.get(key) ?? 0) / (sim.value.trials * n.value)) : '')
const realTag = (key: string) => {
  if (!sim.value) return ''
  const t = key.slice(4)
  const got = props.gacha.prizes.filter((p) => p.tag_local_id === t).reduce((s, p) => s + (sim.value!.got.get(p.local_id) ?? 0), 0)
  return pct(got / (sim.value.trials * n.value))
}
const realHit = (key: string) => (sim.value ? pct((sim.value.hit.get(key) ?? 0) / sim.value.trials) : '')
</script>

<template>
  <details class="fold" @toggle="open = ($event.target as HTMLDetailsElement).open">
    <summary>排出率の目安<span class="val num">{{ n }}連</span></summary>
    <div v-if="open" class="body">
      <label class="field">連数
        <span class="unit n"><input class="pt" inputmode="numeric" :value="n" @change="setN(($event.target as HTMLInputElement).value)" /><span>連</span></span>
      </label>
      <div class="tablewrap" tabindex="0" role="region" aria-label="排出率の目安の表">
        <table class="tbl">
          <thead>
            <tr>
              <th scope="col">景品</th>
              <th scope="col" class="r">排出率</th>
              <th scope="col" class="r">{{ n }}連で1個以上</th>
              <th scope="col" class="r">実質排出率</th>
              <th scope="col" class="r">天井込みで1個以上</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.key" :class="{ on: r.rarity }">
              <td class="nm"><Rarity v-if="r.rarity" :name="r.name" :color="r.color" /><span v-else :class="{ sub: r.sub }">{{ r.name }}</span></td>
              <td class="r">{{ pct(r.rate) }}</td>
              <td class="r">{{ pct(atLeastOne(r.rate, n)) }}</td>
              <td class="r">{{ r.rarity ? realTag(r.key) : real(r.key) }}</td>
              <td class="r">{{ realHit(r.key) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="small muted" aria-live="polite">{{ sim ? `${sim.trials.toLocaleString('ja-JP')} 回の試算` : '試算中…' }}</p>
    </div>
  </details>
</template>

<style scoped>
.n { max-width: 160px; }
.sub { padding-left: var(--space-3); }
/* 狭い画面では名前を潰さず、表の枠の中で横に送る */
.tbl { min-width: 560px; }
</style>
