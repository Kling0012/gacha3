<script setup lang="ts">
// 人ごとの受け取りリンク（D2）: その人の全部のイベントの景品を 1 つの一覧に（各イベントのリンクは別に生きている）。
// 見た目は mock の viewReceiveAll: PC は左に概要・広告、右にイベントごとのカード
import { computed, ref, watch } from 'vue'
import Icon from '../components/Icon.vue'
import MergedPrizes from '../components/MergedPrizes.vue'
import AdSlot from '../components/AdSlot.vue'
import PlanHint from '../components/PlanHint.vue'
import { useAdsHint } from '../composables/adsHint.ts'
import RcvTop from '../components/RcvTop.vue'
import { themeStyle, type PageTheme } from '../domain/theme.ts'
import { api, ApiError, type MyLink } from '../api/index.ts'
import { errorAdOff } from '../domain/ads.ts'
import { isPermanentLinkError } from '../domain/receive.ts'

const props = defineProps<{ token: string }>()
const data = ref<{ name: string; streamer_name: string | null; links: MyLink[]; ads?: boolean; theme?: PageTheme } | null>(null)
const error = ref('')
const errStatus = ref<number | null>(null)
const count = ref<number | null>(null)
let loadSeq = 0
async function load(t = props.token) {
  const my = ++loadSeq
  data.value = null; error.value = ''; errStatus.value = null; count.value = null
  try {
    const next = await api.personLinks(t)
    if (my === loadSeq) data.value = next
  } catch (e) {
    if (my !== loadSeq) return
    error.value = e instanceof ApiError ? e.message : '読み込めませんでした'
    errStatus.value = e instanceof ApiError ? e.status : null
  }
}
watch(() => props.token, (t) => { void load(t) }, { immediate: true })
const permanentError = computed(() => isPermanentLinkError(errStatus.value))
const adsOff = computed(() => data.value?.ads === false)
const hint = useAdsHint(() => `/dl/all/${props.token}`, () => !!data.value && !adsOff.value)
</script>

<template>
  <div class="pub rcv themed" :style="themeStyle(data?.theme)">
  <RcvTop />
  <main id="main" class="rcv-main" :class="{ 'rcv-2': !!data }" tabindex="-1">
    <template v-if="error">
      <div class="card empty" role="alert">
        <Icon name="alert" />
        <h1>{{ error }}</h1>
        <p class="muted small">{{ permanentError ? '配信者に新しいリンクの発行を依頼してください。' : '通信状況を確認して、もう一度お試しください。' }}</p>
        <button v-if="!permanentError" class="btn primary" type="button" @click="load()"><Icon name="refresh" size="sm" />もう一度読み込む</button>
      </div>
      <AdSlot name="empty" variant="banner" :off="errorAdOff(null, errStatus)" />
    </template>
    <template v-else-if="data">
      <div class="rcv-side" :class="{ 'has-ad': !adsOff }">
        <PlanHint kind="ads" :text="hint" />
        <header class="card rcv-head">
          <p class="small muted od-truncate">{{ data.streamer_name ? `${data.streamer_name} · すべてのイベント` : 'すべてのイベント' }}</p>
          <h1>{{ data.name }} さんの景品</h1>
          <div class="rcv-sum">
            <div class="od-stat"><span class="small muted">イベント</span><strong class="num">{{ data.links.length.toLocaleString('ja-JP') }} 件</strong></div>
            <div class="od-stat"><span class="small muted">景品</span><strong class="num">{{ count != null ? `${count.toLocaleString('ja-JP')} 件` : '…' }}</strong></div>
          </div>
          <p class="hint">このリンクに期限はありません。新しいイベントで当たると、ここにも追加されます。</p>
        </header>
        <AdSlot name="rect" variant="rect" :off="adsOff" />
      </div>
      <div class="rcv-content">
        <MergedPrizes v-if="data.links.length" :links="data.links" @count="count = $event" />
        <div v-else class="card empty"><Icon name="inbox" /><p class="row-title">まだ景品がありません</p></div>
        <AdSlot :name="data.links.length ? 'end' : 'empty'" variant="banner" :off="adsOff" />
      </div>
    </template>
    <div v-else class="rcv-side" aria-busy="true">
      <header class="card rcv-head"><span class="sk sk-pre" /><h1 class="sk sk-title"><span class="sr-only">読み込み中</span></h1></header>
    </div>
    <p class="foot small"><RouterLink to="/">ガチャボックスで作成</RouterLink></p>
  </main>
  </div>
</template>

<style scoped>
.sk-pre { display: block; width: 30%; height: 16px; }
.sk-title { display: block; width: 55%; height: 32px; margin: 4px 0; }
.foot { margin: 0; text-align: center; }
.foot a { color: var(--color-muted-foreground); display: inline-flex; align-items: center; min-height: 44px; }
</style>
