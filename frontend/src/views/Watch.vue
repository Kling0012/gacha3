<script setup lang="ts">
// ウォッチパーティーの見る人のページ（2026-11-22 C-9、ログイン不要）。配信者が回すたびに SSE で届く。
// 繋ぎ直しは EventSource に任せる（Last-Event-ID で続きから）。止めたら end が届くか、繋ぎ直しが 404 になる
// 見た目は mock の viewWatch: 見出しのカード、最新の結果のカード、これまでの結果（開くと中身）
import { onBeforeUnmount, ref, watch } from 'vue'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import { api, ApiError, type WatchDraw } from '../api/index.ts'
import { revealVars } from '../domain/reveal.ts'
import { addDraw, watchRows } from '../domain/watch.ts'

const props = defineProps<{ code: string }>()
const state = ref<'loading' | 'live' | 'ended' | 'error'>('loading')
const draws = ref<WatchDraw[]>([])
let es: EventSource | null = null
// 画面を離れた・code が変わったら進める。待っている間に進んでいたら繋がない（古い check も state を変えない）
let gen = 0

function close() { es?.close(); es = null }

async function check(my: number) {
  try {
    if ((await api.publicWatch(props.code)).on) return true
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 404)) { if (my === gen) state.value = 'error'; return false }
  }
  if (my !== gen) return false
  close(); state.value = 'ended'
  return false
}

watch(() => props.code, async () => {
  const my = ++gen
  const code = props.code
  close(); draws.value = []; state.value = 'loading'
  if (!(await check(my))) return
  if (my !== gen) return
  state.value = 'live'
  es = new EventSource(`/api/public/watch/${encodeURIComponent(code)}/events`)
  es.onmessage = (m) => {
    const ev = JSON.parse(m.data) as WatchDraw & { type: string }
    if (ev.type === 'end') { close(); state.value = 'ended' } else draws.value = addDraw(draws.value, ev)
  }
  // 閉じられた（繋ぎ直しが 404 など）時だけ確かめる。途切れただけならブラウザが繋ぎ直す
  es.onerror = () => { if (es?.readyState === EventSource.CLOSED) void check(my) }
}, { immediate: true })
onBeforeUnmount(() => { gen++; close() })
const top = (d: WatchDraw) => watchRows(d).find((x) => !x.lose)
</script>

<template>
  <div class="pub rcv">
  <main id="main" class="rcv-main watch-main" tabindex="-1">
    <div v-if="state === 'ended' || state === 'error'" class="card empty">
      <Icon name="alert" />
      <h1 class="w-h1">{{ state === 'ended' ? 'ウォッチパーティーは終了しました' : '読み込めませんでした' }}</h1>
    </div>
    <div v-else-if="state === 'loading'" class="card rcv-head" aria-busy="true"><h1 class="sk w-sk"><span class="sr-only">読み込み中</span></h1></div>
    <template v-else>
      <header class="card rcv-head">
        <div class="od-row"><h1 class="od-fill w-h1">ガチャの結果</h1><span class="tag hot"><span class="dot" aria-hidden="true" />配信中</span></div>
        <p class="hint">新しく実行すると、自動で最上部に表示されます。</p>
      </header>
      <p class="sr-only" aria-live="polite">{{ draws[0] ? `${draws[0].member} ${draws[0].gacha} ${draws[0].rolls}連` : '' }}</p>
      <div v-if="!draws.length" class="card empty"><Icon name="eye" /><p class="row-title">実行するとここに表示されます</p></div>
      <template v-else>
        <section :key="draws[0].id" class="card watch-now" aria-labelledby="wn-h">
          <div class="card-h"><h2 id="wn-h" class="od-truncate">{{ draws[0].member }} さん</h2><span class="small muted num od-nowrap">{{ draws[0].gacha }} · {{ draws[0].rolls }}連</span></div>
          <ul class="rows res-list">
            <li v-for="(x, i) in watchRows(draws[0])" :key="x.key" class="reveal" :class="{ lose: x.lose }" :style="revealVars(i)">
              <Rarity box :name="x.tag?.name" :color="x.tag?.color" />
              <span class="row-main"><span class="row-title">{{ x.name }}</span></span>
              <span v-if="x.pity" class="tag hot">天井</span>
              <span class="cnt num">×{{ x.n }}</span>
            </li>
          </ul>
        </section>
        <section v-if="draws.length > 1" class="card" aria-labelledby="wb-h">
          <div class="card-h"><h2 id="wb-h">これまでの結果</h2><span class="small muted num">{{ draws.length - 1 }} 回</span></div>
          <details v-for="d in draws.slice(1)" :key="d.id" class="rcv-fold w-old">
            <summary>
              <Icon name="chevron" class="chev" />
              <span class="row-main"><span class="row-title od-truncate">{{ d.member }} さん</span><span class="row-sub num">{{ d.gacha }} · {{ d.rolls }}連</span></span>
              <template v-if="top(d)"><Rarity box :name="top(d)!.tag?.name" :color="top(d)!.tag?.color" /><span class="small od-truncate w-top">{{ top(d)!.name }}</span></template>
              <span v-else class="small muted">当たりなし</span>
            </summary>
            <ul class="rows res-list">
              <li v-for="x in watchRows(d)" :key="x.key" :class="{ lose: x.lose }">
                <Rarity box :name="x.tag?.name" :color="x.tag?.color" />
                <span class="row-main"><span class="row-title">{{ x.name }}</span></span>
                <span v-if="x.pity" class="tag hot">天井</span>
                <span class="cnt num">×{{ x.n }}</span>
              </li>
            </ul>
          </details>
        </section>
      </template>
    </template>
  </main>
  </div>
</template>

<style scoped>
.watch-main { max-width: 640px; }
.w-h1 { font-size: var(--text-xl); line-height: 1.35; }
.w-sk { display: block; width: 45%; height: 32px; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: currentColor; }
.watch-now .rows > li { min-height: 64px; font-size: var(--text-lg); }
.res-list > li.lose { color: var(--color-muted-foreground); }
.cnt { font-weight: 700; white-space: nowrap; }
.w-old { border-top: 1px solid var(--color-border); }
.w-old > summary { min-height: 64px; gap: var(--space-3); }
.w-old > summary > .row-main { flex: 1 1 0; }
.w-top { max-width: 9em; }
.w-old .rows { border-top: 1px solid var(--color-border); }
</style>
