<script setup lang="ts">
// ウォッチパーティーの見る人のページ（2026-11-22 C-9、ログイン不要）。配信者が回すたびに SSE で届く。
// 繋ぎ直しは EventSource に任せる（Last-Event-ID で続きから）。止めたら end が届くか、繋ぎ直しが 404 になる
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

function close() { es?.close(); es = null }

async function check() {
  try {
    if ((await api.publicWatch(props.code)).on) return true
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 404)) { state.value = 'error'; return false }
  }
  close(); state.value = 'ended'
  return false
}

watch(() => props.code, async () => {
  close(); draws.value = []; state.value = 'loading'
  if (!(await check())) return
  state.value = 'live'
  es = new EventSource(`/api/public/watch/${encodeURIComponent(props.code)}/events`)
  es.onmessage = (m) => {
    const ev = JSON.parse(m.data) as WatchDraw & { type: string }
    if (ev.type === 'end') { close(); state.value = 'ended' } else draws.value = addDraw(draws.value, ev)
  }
  // 閉じられた（繋ぎ直しが 404 など）時だけ確かめる。途切れただけならブラウザが繋ぎ直す
  es.onerror = () => { if (es?.readyState === EventSource.CLOSED) void check() }
}, { immediate: true })
onBeforeUnmount(close)
</script>

<template>
  <main id="main" class="page watch" tabindex="-1">
    <div v-if="state === 'ended' || state === 'error'" class="empty">
      <Icon name="alert" />
      <h1>{{ state === 'ended' ? '終わりました' : '読み込めませんでした' }}</h1>
    </div>
    <div v-else-if="state === 'loading'" aria-busy="true"><h1 class="sr-only">読み込み中</h1></div>
    <template v-else>
      <h1 class="sr-only">ガチャの結果</h1>
      <p class="sr-only" aria-live="polite">{{ draws[0] ? `${draws[0].member} ${draws[0].gacha} ${draws[0].rolls}連` : '' }}</p>
      <div v-if="!draws.length" class="empty"><Icon name="eye" /><p>回すとここに出ます</p></div>
      <section v-for="(d, k) in draws" :key="d.id" class="draw" :class="{ latest: k === 0 }" :aria-label="`${d.member} ${d.gacha}`">
        <h2 class="head"><span class="who">{{ d.member }}</span><span class="muted num"> · {{ d.gacha }} · {{ d.rolls }}連</span></h2>
        <ul class="list">
          <li v-for="(x, i) in watchRows(d)" :key="x.key" class="item res reveal" :class="{ lose: x.lose }" :style="revealVars(i)">
            <span class="rar"><Rarity :name="x.tag?.name" :color="x.tag?.color" /></span>
            <span class="grow title">{{ x.name }}</span>
            <span v-if="x.pity" class="badge">天井</span>
            <span class="num cnt">×{{ x.n }}</span>
          </li>
        </ul>
      </section>
    </template>
  </main>
</template>

<style scoped>
.watch { display: grid; gap: var(--space-6); align-content: start; }
.draw { display: grid; gap: var(--space-2); }
.head { padding: 0 var(--space-1); font-size: var(--text-lg); }
.latest .head { font-size: var(--text-xl); }
.latest .item { min-height: 64px; font-size: var(--text-lg); }
.who { overflow-wrap: anywhere; }
.rar { width: 72px; flex: none; }
.cnt { font-weight: 700; }
.lose { color: var(--color-muted-foreground); }
</style>
