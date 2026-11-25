<script setup lang="ts">
// 履歴の 1 回の引きを開いた中（#274）: 景品ごとの個数（レアリティ順）。1 連ずつは「1 連ずつ見る」で今の並びのまま
import { ref } from 'vue'
import Icon from '../Icon.vue'
import Rarity from '../Rarity.vue'
import { api, type DrawRow, type HistoryItem, type HistoryQuery } from '../../api/index.ts'
import { errText, num } from './util.ts'

const props = defineProps<{ pid: number; row: DrawRow; query: HistoryQuery }>()
const emit = defineEmits<{ edit: [ref: string] }>()
const rolls = ref<HistoryItem[] | null>(null)
const page = ref(0)
const pages = ref(0)
const busy = ref(false)
const err = ref('')
const shown = ref(false)

async function load(more = false) {
  busy.value = true; err.value = ''
  try {
    const r = await api.history(props.pid, { ...props.query, draw_key: props.row.key, include_voided: true, page: more ? page.value + 1 : 1, page_size: 200 })
    rolls.value = more ? [...(rolls.value ?? []), ...r.items] : r.items
    page.value = r.page; pages.value = r.pages
  } catch (e) { err.value = errText(e, '読めませんでした') } finally { busy.value = false }
}
function toggleRolls() { shown.value = !shown.value; if (shown.value && !rolls.value) void load() }
</script>

<template>
  <div class="dopen">
    <ul class="list ditems">
      <li v-for="it in row.items" :key="it.prize_id ?? 'x'" class="item">
        <span class="rar"><Rarity :name="it.tag?.name" :color="it.tag?.color" /></span>
        <span class="grow title" :class="{ muted: it.is_lose }">{{ it.prize_name }}</span>
        <span v-if="it.pity_count" class="badge">天井</span>
        <span class="num cnt">×{{ num(it.count) }}</span>
      </li>
    </ul>
    <div class="row dacts">
      <button class="btn" type="button" :aria-expanded="shown" :aria-controls="`dr-rolls-${row.key}`" @click="toggleRolls"><Icon name="list" size="sm" />1 連ずつ見る</button>
      <button v-if="row.draw_ref" class="btn" type="button" @click="emit('edit', row.draw_ref)"><Icon name="edit" size="sm" />直す</button>
    </div>
    <div v-if="shown" :id="`dr-rolls-${row.key}`" class="stack drolls" :aria-busy="busy">
      <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
      <ol v-if="rolls" class="list">
        <li v-for="h in rolls" :key="h.id" class="item small">
          <span class="num muted idx">{{ num(h.roll_number) }}</span>
          <span class="grow title" :class="{ muted: h.is_lose }">{{ h.prize_name }}</span>
          <span v-if="h.is_pity" class="badge">天井</span>
          <button v-if="!row.draw_ref && h.draw_ref" class="btn icon quiet" type="button" :aria-label="`${h.prize_name ?? ''}の行を直す`" @click="emit('edit', h.draw_ref)"><Icon name="edit" size="sm" /></button>
        </li>
      </ol>
      <button v-if="rolls && page < pages" class="btn block" type="button" :disabled="busy" @click="load(true)">もっと見る</button>
    </div>
  </div>
</template>

<style scoped>
.dopen { display: grid; gap: var(--space-2); padding: var(--space-2) 0; }
.ditems .item, .drolls .item { min-height: 44px; }
.rar { width: 56px; flex: none; }
.cnt { font-weight: 700; }
.idx { width: 4em; flex: none; text-align: right; }
.dacts { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.drolls ol { margin: 0; padding: 0; list-style: none; }
</style>
