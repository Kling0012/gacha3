<script setup lang="ts">
// 公開プロジェクトのページ（D8・D11）。ログイン不要。今の本番の /projects/:id と同じ物（説明・ガチャ・引いた記録）。
import { computed, ref, watch } from 'vue'
import BackLink from '../components/BackLink.vue'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import LoadError from '../components/account/LoadError.vue'
import { api, type PublicHistory, type PublicPage } from '../api/index.ts'
import { modeLabel, num, timeText } from '../components/account/util.ts'

const props = defineProps<{ id: number }>()
const page = ref<PublicPage | null>(null)
const hist = ref<PublicHistory | null>(null)
const loadErr = ref<unknown>(null)
const setId = ref<number | ''>('')
const pageNo = ref(1)
const SIZE = 50

watch(() => props.id, async () => {
  page.value = null; loadErr.value = null
  try { page.value = await api.publicPage(props.id); document.title = `${page.value.name} | ガチャボックス` } catch (e) { loadErr.value = e }
}, { immediate: true })
watch([() => props.id, setId, pageNo], async () => {
  hist.value = null
  try { hist.value = await api.publicHistory(props.id, { gacha_set_id: setId.value || undefined, page: pageNo.value, page_size: SIZE }) } catch { hist.value = { items: [], total: 0, page: 1, page_size: SIZE, pages: 0 } }
}, { immediate: true })
watch(setId, () => { pageNo.value = 1 })
const range = computed(() => hist.value && hist.value.total ? `${num(hist.value.total)} 件中 ${num((pageNo.value - 1) * SIZE + 1)}–${num(Math.min(pageNo.value * SIZE, hist.value.total))}` : '')
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/projects" label="公開中のプロジェクトへ" />
      <h1>{{ page?.name ?? '公開プロジェクト' }}</h1>
    </header>
    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!page" class="stack" aria-busy="true" aria-label="読み込み中"><span class="sk" style="height: 64px" /></div>
    <template v-else>
      <p v-if="page.streamer_name" class="small muted">{{ page.streamer_name }}</p>
      <p v-if="page.description" class="desc">{{ page.description }}</p>

      <section class="section" aria-labelledby="pp-sets">
        <h2 id="pp-sets">ガチャ</h2>
        <ul v-if="page.sets.length" class="list">
          <li v-for="s in page.sets" :key="s.id" class="item">
            <span class="grow"><span class="title">{{ s.name }}</span>
              <span class="sub num">{{ modeLabel(s.draw_mode) }} · {{ num(s.roll_count) }}回<template v-if="s.status === 'distributed'"> · 終了</template></span>
              <span v-if="s.description" class="sub desc">{{ s.description }}</span></span>
          </li>
        </ul>
        <div v-else class="empty"><Icon name="box" /><p>ガチャがありません</p></div>
      </section>

      <section class="section" aria-labelledby="pp-hist">
        <h2 id="pp-hist">引いた記録</h2>
        <label v-if="page.sets.length > 1" class="field">ガチャ<select v-model="setId"><option value="">全部</option><option v-for="s in page.sets" :key="s.id" :value="s.id">{{ s.name }}</option></select></label>
        <p v-if="range" class="small muted num">{{ range }}</p>
        <ul v-if="hist == null" class="list" aria-busy="true" aria-label="読み込み中"><li class="item"><span class="sk" style="height: 16px; width: 50%" /></li></ul>
        <ul v-else-if="hist.items.length" class="list">
          <li v-for="h in hist.items" :key="h.id" class="item">
            <Rarity v-if="h.tag" :name="h.tag.name" :color="h.tag.color" />
            <span class="grow"><span class="title" :class="{ muted: h.is_lose }">{{ h.prize_name }}</span>
              <span class="sub num"><time :datetime="h.rolled_at">{{ timeText(h.rolled_at) }}</time> · {{ h.target_name }} · {{ h.gacha_set_name }}</span></span>
            <span v-if="h.is_pity" class="badge">天井</span>
          </li>
        </ul>
        <div v-else class="empty"><Icon name="history" /><p>まだ引いていません</p></div>
        <div v-if="hist && hist.pages > 1" class="row pager">
          <button class="btn quiet" type="button" :disabled="pageNo <= 1" @click="pageNo--">前へ</button>
          <span class="small muted num">{{ pageNo }} / {{ hist.pages }}</span>
          <button class="btn quiet" type="button" :disabled="pageNo >= hist.pages" @click="pageNo++">次へ</button>
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.desc { white-space: pre-wrap; overflow-wrap: anywhere; }
.sub.desc { display: block; margin-top: 2px; }
</style>
