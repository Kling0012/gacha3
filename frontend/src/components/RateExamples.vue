<script setup lang="ts">
// 確率の欄の「おすすめの例」（#277）。今の確率と並べて見せ、「入れる」を押した時だけ確率に入る
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { useFocusReturn } from '../composables/focusReturn.ts'
import { EXAMPLES, exampleRates } from '../domain/rateExamples.ts'

const props = defineProps<{ rows: { key: string; name: string; pct: number }[]; busy?: boolean }>()
const emit = defineEmits<{ apply: [pct: Map<string, number>] }>()
const open = ref(false)
const toggleBtn = ref<HTMLButtonElement>()
const listEl = ref<HTMLUListElement>()
const { restoreFocus } = useFocusReturn(toggleBtn, { panel: listEl })
const fmt = (n: number) => String(Math.round(n * 10) / 10)
const examples = computed(() => EXAMPLES.map((e) => ({ pt: e.pt, rates: exampleRates(e, props.rows.length) })))
function apply(rates: number[]) { emit('apply', new Map(props.rows.map((r, i) => [r.key, rates[i]]))); open.value = false; void restoreFocus() }
</script>

<template>
  <div class="rex">
    <button ref="toggleBtn" class="btn quiet rex-open" type="button" :aria-expanded="open" aria-controls="rex-list" @click="open = !open"><Icon name="star" size="sm" />おすすめの例</button>
    <ul v-if="open" id="rex-list" ref="listEl" class="list rex-list" aria-label="おすすめの例">
      <li class="item rex-row now">
        <span class="rex-pt">今の確率</span>
        <span class="rex-rates num"><span v-for="r in rows" :key="r.key">{{ r.name }} {{ fmt(r.pct) }}%</span></span>
      </li>
      <li v-for="e in examples" :key="e.pt" class="item rex-row">
        <span class="rex-pt num">1 回 {{ e.pt.toLocaleString('ja-JP') }}pt</span>
        <span class="rex-rates num"><span v-for="(r, i) in rows" :key="r.key">{{ r.name }} {{ fmt(e.rates[i]) }}%</span></span>
        <button class="btn" type="button" :disabled="busy" :aria-label="`1 回 ${e.pt}pt の例を確率に入れる`" @click="apply(e.rates)">入れる</button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.rex { display: grid; gap: var(--space-2); }
.rex-open { justify-self: start; padding: 0 var(--space-2); font-size: var(--text-sm); color: var(--color-muted-foreground); }
.rex-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: var(--space-1) var(--space-3); }
.rex-pt { font-weight: 600; }
.rex-rates { grid-column: 1 / -1; grid-row: 2; display: flex; flex-wrap: wrap; gap: 0 var(--space-3); min-width: 0; font-size: var(--text-sm); color: var(--color-muted-foreground); }
.now .rex-rates { color: var(--color-foreground); }
.rex-row > .btn { grid-column: 2; grid-row: 1; }
@media (min-width: 768px) {
  .rex-row { grid-template-columns: 8em minmax(0, 1fr) auto; }
  .rex-rates { grid-column: 2; grid-row: 1; }
  .rex-row > .btn { grid-column: 3; }
}
</style>
