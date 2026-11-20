<script setup lang="ts">
import { computed, ref } from 'vue'
import BackLink from '../components/BackLink.vue'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import { rank } from '../domain/tags.ts'
import { downloadText, historyCsv, summarize, toCsv, type Row } from '../domain/summary.ts'
import { ready, ws } from '../store/workspace.ts'

const gacha = ref('')
const listener = ref('')
const view = ref<'rows' | 'sum'>('rows')
const limit = ref(200)

// 引いた記録を 1 結果 1 行に（新しい順。ws.draws は新しい物が先頭）
const all = computed(() => {
  const gs = new Map(ws.gachas.map((g) => [g.local_id, g]))
  const ls = new Map(ws.listeners.map((l) => [l.local_id, l.name]))
  const ts = new Map(ws.tags.map((t) => [t.local_id, t.name]))
  const out: (Row & { gid: string; lid: string; key: string })[] = []
  for (const d of ws.draws) {
    const g = gs.get(d.gacha_local_id)
    d.results.forEach((r, i) => {
      const p = g?.prizes.find((x) => x.local_id === r.prize_local_id)
      out.push({
        key: `${d.local_id}:${i}`, gid: d.gacha_local_id, lid: d.listener_local_id, at: d.at,
        listener: ls.get(d.listener_local_id) ?? '', gacha: g?.name ?? '', prize: p ? p.name : '好きな物と交換',
        tag: p && !p.is_lose && p.tag_local_id ? ts.get(p.tag_local_id) ?? null : null, is_lose: !!p?.is_lose, is_pity: r.is_pity,
      })
    })
  }
  return out
})
const rows = computed(() => all.value.filter((r) => (!gacha.value || r.gid === gacha.value) && (!listener.value || r.lid === listener.value)))
const tagRank = (name: string | null) => rank(ws.tags.find((t) => t.name === name))
const color = (name: string | null) => ws.tags.find((t) => t.name === name)?.color
const sum = computed(() => summarize(rows.value, tagRank))
const usedListeners = computed(() => ws.listeners.filter((l) => ws.draws.some((d) => d.listener_local_id === l.local_id)))
const time = (iso: string) => new Date(iso).toLocaleString('ja-JP', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })
const day = () => new Date().toISOString().slice(0, 10)
const n = (v: number) => v.toLocaleString('ja-JP')
</script>

<template>
  <main id="main" class="page has-nav" tabindex="-1">
    <header class="bar">
      <BackLink to="/local" label="ガチャ一覧へ" />
      <h1>履歴</h1>
    </header>

    <div v-if="!ready" class="stack" aria-busy="true"><span class="sr-only" role="status">読み込み中</span><div v-for="i in 3" :key="i" class="sk sk-row" /></div>

    <div v-else-if="!all.length" class="empty"><Icon name="history" /><p>まだ引いていません</p><RouterLink class="btn" to="/local">ガチャ一覧へ</RouterLink></div>

    <div v-else class="stack">
      <div class="grid2">
        <label class="field">ガチャ
          <select v-model="gacha"><option value="">全部</option><option v-for="g in ws.gachas" :key="g.local_id" :value="g.local_id">{{ g.name }}</option></select>
        </label>
        <label class="field">リスナー
          <select v-model="listener"><option value="">全員</option><option v-for="l in usedListeners" :key="l.local_id" :value="l.local_id">{{ l.name }}</option></select>
        </label>
      </div>

      <fieldset class="seg">
        <legend class="sr-only">表示</legend>
        <label><input v-model="view" type="radio" name="view" value="rows" />履歴</label>
        <label><input v-model="view" type="radio" name="view" value="sum" />集計</label>
      </fieldset>

      <p class="muted small num">{{ n(sum.rolls) }} 回 · 当たり {{ n(sum.wins) }} · ハズレ {{ n(sum.loses) }}</p>

      <template v-if="view === 'rows'">
        <ul v-if="rows.length" class="list">
          <li v-for="r in rows.slice(0, limit)" :key="r.key" class="item">
            <Rarity class="rar" :name="r.tag" :color="color(r.tag)" />
            <span class="grow">
              <span class="title" :class="{ muted: r.is_lose }">{{ r.prize }}</span>
              <span class="sub num"><time :datetime="r.at">{{ time(r.at) }}</time> · {{ r.listener }} · {{ r.gacha }}</span>
            </span>
            <span v-if="r.is_lose" class="badge">ハズレ</span>
            <span v-if="r.is_pity" class="badge accent">天井</span>
          </li>
        </ul>
        <p v-else class="muted small">ありません</p>
        <button v-if="rows.length > limit" class="btn block" type="button" @click="limit += 200">もっと見る</button>
      </template>

      <template v-else>
        <section class="section" aria-labelledby="by-prize">
          <h2 id="by-prize">景品別</h2>
          <ul v-if="sum.prizes.length" class="list">
            <li v-for="p in sum.prizes" :key="`${p.tag}:${p.prize}`" class="item">
              <Rarity class="rar" :name="p.tag" :color="color(p.tag)" />
              <span class="grow title">{{ p.prize }}</span>
              <span class="num">{{ n(p.total) }} 個</span><span class="muted small num">{{ n(p.winners) }} 人</span>
            </li>
          </ul>
          <p v-else class="muted small">当たりはありません</p>
        </section>
        <section class="section" aria-labelledby="by-listener">
          <h2 id="by-listener">リスナー別</h2>
          <ul v-if="sum.listeners.length" class="list">
            <li v-for="l in sum.listeners" :key="l.listener" class="item">
              <span class="grow"><span class="title">{{ l.listener }}</span>
                <span class="sub">{{ l.items.map((x) => `${x.prize} ×${x.n}`).join('、') }}</span></span>
              <span class="num">{{ n(l.total) }} 個</span>
            </li>
          </ul>
        </section>
      </template>

      <div class="grid2">
        <button class="btn" type="button" @click="downloadText(`gachabox-summary-${day()}.csv`, toCsv(rows, tagRank))"><Icon name="download" size="sm" />集計の CSV</button>
        <button class="btn" type="button" @click="downloadText(`gachabox-history-${day()}.csv`, historyCsv(rows))"><Icon name="download" size="sm" />履歴の CSV</button>
      </div>
    </div>
  </main>
</template>

<style scoped>
.rar { width: 52px; flex: none; }
.sk-row { height: 60px; }
</style>
