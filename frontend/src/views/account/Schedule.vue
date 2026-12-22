<script setup lang="ts">
// 配信予定（#391）。PC は月〜日の 7 列、狭い画面は日ごとの一覧。追加・編集はその場のシート。週間予定の画像（#392）は下に畳む。
import { computed, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import ScheduleImage from '../../components/account/ScheduleImage.vue'
import ScheduleSheet from '../../components/account/ScheduleSheet.vue'
import { api, type Occurrence, type Schedule } from '../../api/index.ts'
import { byDay, dateKey, dayLabel, mondayOf, queryRange, timeRange, weekDates, weekLabel } from '../../domain/schedule.ts'

const now = new Date()
const today = dateKey(now)
const offset = ref(0)
const monday = computed(() => mondayOf(now, offset.value))
const data = ref<{ monday: string; schedules: Schedule[]; occ: Occurrence[] } | null>(null)
const error = ref<unknown>(null)
const loading = ref(false)
const version = ref(0)

let reading = 0
async function load() {
  const n = ++reading, m = monday.value, { start, end } = queryRange(m)
  loading.value = true
  error.value = null
  try {
    const [schedules, occ] = await Promise.all([api.listSchedules(), api.occurrences(start, end)])
    if (n === reading) { data.value = { monday: m, schedules, occ }; error.value = null }
  } catch (e) { if (n === reading) error.value = e } finally { if (n === reading) loading.value = false }
}
watch(monday, load, { immediate: true })

// 週を移った直後は新しい週が届くまで前の週の予定を残し、読み込み中の表示を重ねる
const shownMonday = computed(() => data.value?.monday ?? monday.value)
const switching = computed(() => !!data.value && (loading.value || data.value.monday !== monday.value))
const days = computed(() => byDay(shownMonday.value, data.value?.occ ?? []).map((items, i) => ({ date: weekDates(shownMonday.value)[i], items })))
const empty = computed(() => !switching.value && data.value?.monday === monday.value && days.value.every((d) => !d.items.length))

const sheet = ref<InstanceType<typeof ScheduleSheet>>()
const add = () => sheet.value?.openNew(offset.value === 0 ? today : monday.value)
function edit(o: Occurrence) {
  const s = data.value?.schedules.find((x) => x.id === o.schedule_id)
  if (s) sheet.value?.openEdit(s, o)
}
function changed() { version.value++; void load() }
const imageOpen = ref(false)
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="ph">
      <div class="ph-t"><h1>配信予定</h1></div>
      <div class="ph-acts"><button class="btn primary" type="button" :disabled="!data" @click="add"><Icon name="plus" size="sm" />追加</button></div>
    </header>
    <LoadError v-if="error" :error="error" @retry="load" />
    <div v-else-if="!data" class="stack" aria-busy="true" aria-label="読み込み中">
      <div class="sc-nav" aria-hidden="true">
        <span class="sk sc-sk-nav" />
      </div>
      <ul class="sc-week" aria-hidden="true">
        <li v-for="i in 7" :key="i" class="card sc-day">
          <span class="sk sc-sk-h" />
          <div class="sc-sk-b"><span class="sk sc-sk-ev" /><span class="sk sc-sk-ev short" /></div>
        </li>
      </ul>
    </div>
    <div v-else class="stack">
      <div class="sc-nav" role="group" aria-label="週の移動">
        <button class="btn" type="button" @click="offset--"><Icon name="back" size="sm" />前の週</button>
        <button class="btn" type="button" @click="offset = 0">今週</button>
        <button class="btn" type="button" @click="offset++">次の週<Icon name="chevron" size="sm" /></button>
        <h2 class="num" aria-live="polite">{{ weekLabel(monday, now) }}</h2>
        <span v-if="switching" class="small muted" role="status" aria-live="polite">読み込み中…</span>
      </div>
      <ul class="sc-week" :class="{ busy: switching }" :aria-busy="switching">
        <li v-for="d in days" :key="d.date" class="card sc-day" :aria-current="d.date === today ? 'date' : undefined">
          <h3 class="num">{{ dayLabel(d.date) }}</h3>
          <ul>
            <li v-for="o in d.items" :key="o.schedule_id">
              <button type="button" class="sc-ev" :class="{ off: o.skipped }" @click="edit(o)">
                <span class="sc-time num">{{ timeRange(o) }}</span>
                <span class="sc-title">{{ o.title }}</span>
                <span v-if="!o.is_public" class="badge"><Icon name="lock" size="sm" />非公開</span>
                <span v-if="o.skipped" class="badge">休み</span>
              </button>
            </li>
          </ul>
        </li>
      </ul>
      <p v-if="empty" class="small muted">この週の予定はありません</p>
      <details class="fold ac-fold" @toggle="imageOpen = ($event.target as HTMLDetailsElement).open">
        <summary><Icon name="image" size="sm" />週間予定の画像</summary>
        <div class="body"><ScheduleImage v-if="imageOpen" :version="version" /></div>
      </details>
    </div>
    <ScheduleSheet ref="sheet" @changed="changed" />
  </main>
</template>

<style scoped>
.sc-nav { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); }
.sc-week { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--space-2); transition: opacity var(--dur-enter) var(--ease-out); }
.sc-week.busy { opacity: 0.55; }
.sc-sk-nav { display: block; width: 220px; height: 36px; }
.sc-sk-h { display: block; width: 4.5em; height: 20px; align-self: center; }
.sc-sk-b { display: grid; gap: var(--space-1); align-self: center; min-width: 0; }
.sc-sk-ev { display: block; width: 100%; height: 20px; }
.sc-sk-ev.short { width: 65%; }
/* 狭い画面は 1 日が 1 行: 左に日付、右にその日の回 */
.sc-day { display: grid; grid-template-columns: 5em minmax(0, 1fr); gap: var(--space-2); align-items: start; padding: var(--space-1) var(--space-2) var(--space-1) var(--space-3); }
.sc-day[aria-current] { border-color: var(--color-primary); box-shadow: inset 0 0 0 1px var(--color-primary); }
.sc-day > h3 { display: flex; align-items: center; min-height: 44px; font-size: var(--text-sm); font-weight: 700; white-space: nowrap; }
.sc-day[aria-current] > h3 { color: var(--color-primary-text); }
.sc-day > ul { display: grid; gap: var(--space-1); min-width: 0; align-self: center; }
.sc-ev { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-1) var(--space-2); width: 100%; min-height: 44px; padding: var(--space-1) var(--space-2); border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-card); color: var(--color-foreground); font: inherit; font-size: var(--text-sm); text-align: left; cursor: pointer; }
.sc-time { font-weight: 700; }
/* 長い題名は 3 行まで（全文は開くと出る） */
.sc-title { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; min-width: 0; overflow-wrap: anywhere; }
.sc-ev .badge { gap: var(--space-1); }
.sc-ev.off { background: var(--color-muted); color: var(--color-muted-foreground); }
.sc-ev.off .sc-title { text-decoration: line-through; }
.sc-ev.off .badge { background: var(--color-card); }
@media (hover: hover) and (pointer: fine) { .sc-ev:hover { border-color: var(--color-input); } }
/* PC は 1 週間を 7 列に */
@media (min-width: 1024px) {
  .sc-nav h2 { margin-left: var(--space-2); }
  .sc-week { grid-template-columns: repeat(7, minmax(0, 1fr)); }
  .sc-day { grid-template-columns: minmax(0, 1fr); align-content: start; min-height: 240px; padding: var(--space-1) var(--space-2) var(--space-2); }
  .sc-day > h3 { min-height: 32px; justify-content: center; }
  .sc-day > ul { align-self: start; }
  .sc-ev { flex-direction: column; align-items: flex-start; }
}
</style>
