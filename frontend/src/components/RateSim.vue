<script setup lang="ts">
// 排出率の目安（B-4、モック 2026-11-28 の viewGacha の右の列のカード）。等級ごとの棒と、畳んだ景品ごとの表。設定は読むだけ
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Rarity from './Rarity.vue'
import { prizeRates } from '../domain/draw.ts'
import { atLeastOne, simInputKey, simulate, type Sim } from '../domain/rateSim.ts'
import { sortTags } from '../domain/tags.ts'
import type { Gacha, Tag } from '../domain/types.ts'

const props = defineProps<{ gacha: Gacha; tags: Tag[] }>()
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
const detailsOpen = ref(false)
const simKey = computed(() => simInputKey(props.gacha, props.tags, n.value))
let run = 0
let timer: ReturnType<typeof setTimeout> | undefined
let lastSimKey = ''
function restart(key: string, delay: number) {
  const id = ++run
  sim.value = null
  clearTimeout(timer)
  timer = setTimeout(async () => {
    const g = JSON.parse(JSON.stringify(props.gacha)) as Gacha
    const s = await simulate(g, JSON.parse(JSON.stringify(props.tags)) as Tag[], n.value, trials.value, { stop: () => id !== run })
    if (s && id === run) {
      sim.value = s
      lastSimKey = key
    }
  }, delay)
}
watch([detailsOpen, simKey], ([open, key], [wasOpen]) => {
  if (!open) {
    run++
    clearTimeout(timer)
    if (key !== lastSimKey) sim.value = null
    return
  }
  if (sim.value && key === lastSimKey) return
  restart(key, wasOpen ? 300 : 0)
})
onBeforeUnmount(() => { run++; clearTimeout(timer) })

function setN(v: string | number) {
  const x = Math.floor(Number(v))
  n.value = Number.isFinite(x) ? Math.min(1000, Math.max(1, x)) : n.value
  localStorage.setItem(N_KEY, String(n.value))
}
// よく使う連数: 1・まとめ買い・50・100
const quick = computed(() => [...new Set([1, props.gacha.pt.bundles[0]?.rolls ?? 10, 50, 100])])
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
  <section class="card rs" aria-labelledby="rs-h">
    <div class="card-h"><h2 id="rs-h">排出率の目安</h2></div>
    <div class="card-b rs-b">
      <div class="rs-n">
        <label class="unit rs-in"><span class="sr-only">連数</span><input class="pt" inputmode="numeric" :value="n" aria-describedby="rs-cap" @change="setN(($event.target as HTMLInputElement).value)" /><span>連</span></label>
        <span class="rs-quick" role="group" aria-label="よく使う連数"><button v-for="q in quick" :key="q" class="btn" type="button" :aria-pressed="n === q" @click="setN(q)">{{ q }}連</button></span>
      </div>
      <p id="rs-cap" class="small muted">{{ n }}連抽選した場合に、それぞれの等級が 1 つ以上排出される確率</p>
      <ul v-if="rows.some((r) => r.rarity)" class="rs-rows">
        <li v-for="r in rows.filter((r) => r.rarity)" :key="r.key" class="rs-row">
          <Rarity box :name="r.name" :color="r.color" />
          <span class="meter-bar" aria-hidden="true"><i :style="{ '--w': `${Math.max(atLeastOne(r.rate, n) * 100, 1)}%`, '--c': r.color }" /></span>
          <span class="num">{{ pct(atLeastOne(r.rate, n)) }}</span>
        </li>
      </ul>
      <p v-else class="small muted">等級の付いた景品を追加すると、ここに確率が表示されます。</p>
      <details class="rs-more" @toggle="detailsOpen = ($event.target as HTMLDetailsElement).open">
        <summary>景品ごとの詳細</summary>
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
      </details>
    </div>
  </section>
</template>

<style scoped>
.rs-b { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--space-3); }
.rs-n { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); }
.rs-in { width: 120px; flex: none; }
.rs-quick { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.rs-quick .btn[aria-pressed="true"] { border: 2px solid var(--color-foreground); font-weight: 700; }
.rs-rows { display: grid; gap: var(--space-3); }
.rs-row { display: grid; grid-template-columns: 5.5em minmax(0, 1fr) 4.5em; align-items: center; gap: var(--space-3); }
.rs-row .rar { max-width: 100%; justify-self: start; }
.rs-row .num { text-align: right; font-weight: 600; }
.rs-more > summary { display: flex; align-items: center; min-height: 44px; font-size: var(--text-sm); font-weight: 600; color: var(--color-muted-foreground); cursor: pointer; }
.rs-more[open] > summary { margin-bottom: var(--space-2); }
.sub { padding-left: var(--space-3); }
/* 狭い画面では名前を潰さず、表の枠の中で横に送る */
.tbl { min-width: 560px; }
</style>
