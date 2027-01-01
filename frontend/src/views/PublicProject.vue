<script setup lang="ts">
// 公開イベントのページ（D8・D11）。ログイン不要。今の本番の /projects/:id と同じ物（説明・ガチャ・引いた記録）。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import PubShell from '../components/PubShell.vue'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import LoadError from '../components/account/LoadError.vue'
import { api, type PublicHistory, type PublicPage } from '../api/index.ts'
import { modeLabel, num, timeText } from '../components/account/util.ts'
import { usePageTitle } from '../composables/pageTitle.ts'

const props = defineProps<{ id: number }>()
const page = ref<PublicPage | null>(null)
const hist = ref<PublicHistory | null>(null)
const loadErr = ref<unknown>(null)
const setId = ref<number | ''>('')
const pageNo = ref(1)
const SIZE = 50
let pageSeq = 0
let histSeq = 0

watch(() => props.id, async () => {
  const my = ++pageSeq
  page.value = null; loadErr.value = null
  try { const p = await api.publicPage(props.id); if (my !== pageSeq) return; page.value = p } catch (e) { if (my === pageSeq) loadErr.value = e }
}, { immediate: true })
onBeforeUnmount(() => { pageSeq++; histSeq++ })
usePageTitle(computed(() => (page.value ? page.value.name : '公開イベント')))
watch([() => props.id, setId, pageNo], async ([pid, set, page], old) => {
  const my = ++histSeq
  // ガチャを変えたら 1 ページ目から読む（その回は古いページの要求を出さない。別の watcher にすると要求が 2 本出る）
  if (old && set !== old[1] && page !== 1) { pageNo.value = 1; return }
  hist.value = null
  try { const v = await api.publicHistory(pid, { gacha_set_id: set || undefined, page, page_size: SIZE }); if (my === histSeq) hist.value = v } catch { if (my === histSeq) hist.value = { items: [], total: 0, page: 1, page_size: SIZE, pages: 0 } }
}, { immediate: true })
const range = computed(() => hist.value && hist.value.total ? `${num(hist.value.total)} 件中 ${num((pageNo.value - 1) * SIZE + 1)}–${num(Math.min(pageNo.value * SIZE, hist.value.total))}` : '')
</script>

<template>
  <PubShell>
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish up" to="/projects"><Icon name="back" size="sm" />公開中のイベントへ</RouterLink>
        <h1>{{ page?.name ?? '公開イベント' }}</h1>
        <p v-if="page?.streamer_name" class="ph-lead">配信者: {{ page.streamer_name }}</p>
      </div>
    </header>
    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!page" class="stack" aria-busy="true" aria-label="読み込み中"><span class="sk" style="height: 64px" /></div>
    <div v-else class="stack">
      <p v-if="page.description" class="desc">{{ page.description }}</p>

      <section class="stack" aria-labelledby="pp-sets">
        <h2 id="pp-sets">ガチャ</h2>
        <ul v-if="page.sets.length" class="grid-cards">
          <li v-for="s in page.sets" :key="s.id" class="card">
            <div class="card-h"><h3>{{ s.name }}</h3><span v-if="s.status === 'distributed'" class="tag">終了</span><span v-else class="tag ok">有効</span></div>
            <div class="card-b pp-set">
              <p class="small num">{{ modeLabel(s.draw_mode) }} · これまで {{ num(s.roll_count) }} 回</p>
              <p v-if="s.description" class="small muted desc">{{ s.description }}</p>
            </div>
          </li>
        </ul>
        <div v-else class="card empty"><Icon name="box" /><p class="small muted">公開中のガチャはありません。</p></div>
      </section>

      <section class="card" aria-labelledby="pp-hist">
        <div class="card-h"><h2 id="pp-hist">抽選の記録</h2><span v-if="range" class="small muted num">{{ range }}</span></div>
        <div v-if="page.sets.length > 1" class="card-b pp-filter">
          <label class="field">ガチャ<select v-model="setId"><option value="">すべて</option><option v-for="s in page.sets" :key="s.id" :value="s.id">{{ s.name }}</option></select></label>
        </div>
        <ul v-if="hist == null" class="rows" aria-busy="true" aria-label="読み込み中"><li><span class="sk" style="height: 16px; width: 50%" /></li></ul>
        <ul v-else-if="hist.items.length" class="rows">
          <li v-for="h in hist.items" :key="h.id">
            <Rarity v-if="h.tag" :name="h.tag.name" :color="h.tag.color" />
            <span class="row-main"><span class="row-title" :class="{ muted: h.is_lose }">{{ h.prize_name }}</span>
              <span class="row-sub num"><time :datetime="h.rolled_at">{{ timeText(h.rolled_at) }}</time> · {{ h.target_name }} · {{ h.gacha_set_name }}</span></span>
            <span v-if="h.is_pity" class="tag hot">天井</span>
          </li>
        </ul>
        <div v-else class="empty"><Icon name="history" /><p class="small muted">まだ抽選していません。</p></div>
        <div v-if="hist && hist.pages > 1" class="card-f pp-pager">
          <button class="btn quiet" type="button" :disabled="pageNo <= 1" @click="pageNo--">前へ</button>
          <span class="small muted num">{{ pageNo }} / {{ hist.pages }}</span>
          <button class="btn quiet" type="button" :disabled="pageNo >= hist.pages" @click="pageNo++">次へ</button>
        </div>
      </section>
    </div>
  </PubShell>
</template>

<style scoped>
.desc { white-space: pre-wrap; overflow-wrap: anywhere; }
.card-h h3 { flex: 1 1 0; min-width: 0; font-size: var(--text-md); overflow-wrap: anywhere; }
.pp-set { display: grid; gap: var(--space-2); }
.pp-filter { border-bottom: 1px solid var(--color-border); }
.pp-filter > .field { max-width: 360px; }
.pp-pager { justify-content: center; }
</style>
