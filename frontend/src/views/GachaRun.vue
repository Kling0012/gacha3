<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import Icon from '../components/Icon.vue'
import LiveStatus from '../components/LiveStatus.vue'
import Rarity from '../components/Rarity.vue'
import { api, ApiError } from '../api/index.ts'
import { costForRolls } from '../domain/pt.ts'
import ListenerPicker from '../components/ListenerPicker.vue'
import { exhaustibleLeft, listenerState, nextPities, roll, RollError, shareText, shortLine, toDraw, type RollOutcome, type RollRequest } from '../domain/draw.ts'
import { ownedBefore } from '../domain/tally.ts'
import { uid } from '../domain/templates.ts'
import { rank } from '../domain/tags.ts'
import { useReveal } from '../composables/reveal.ts'
import { revealTier, revealVars, topSort } from '../domain/reveal.ts'
import type { Draw } from '../domain/types.ts'
import { addDraw, addListener, findGacha, ready, snapshot, ws } from '../store/workspace.ts'
import { user } from '../store/session.ts'
import { guestNote, rememberGuest } from '../domain/guestLinks.ts'
import { copyText, toast } from '../toast.ts'
import { drawCards, shareCard } from '../domain/card.ts'
import { openPreview } from '../composables/adsHint.ts'
import { cardOptions } from '../store/cardPrefs.ts'

const props = defineProps<{ id: string }>()
const g = computed(() => findGacha(props.id))
const tagMap = computed(() => new Map(ws.tags.map((t) => [t.local_id, t])))

// 引き方: 連数を打つ（pt は連数から記録する、2026-11-21）・コンプ
type Mode = 'count' | 'comp'
const name = ref('')
const listenerId = ref<string | null>(null)
const mode = ref<Mode>('count')
const count = ref<number | null>(null)
const haipos = ref(false)
const trial = ref(false)
const error = ref('')
const nameError = ref('')
const resultEl = ref<HTMLElement>()

// 選んだリスナー（名前ではなく ID で持つ）。作るのは「新しく作る」を押したときだけ
const listener = computed(() => ws.listeners.find((l) => l.local_id === listenerId.value))
function createListener(n: string) {
  nameError.value = ''
  const { listener: l, existed } = addListener(n)
  listenerId.value = l.local_id; name.value = l.name
  toast(existed ? `${l.name} さんを選びました` : `${l.name} さんを参加者に追加しました`)
}
const pickItems = computed(() => [...ws.listeners].reverse().map((l) => ({ id: l.local_id, name: l.name })))
const state = computed(() => (g.value && listener.value ? listenerState(ws, g.value.local_id, listener.value.local_id) : null))
const left = computed(() => {
  if (!g.value) return ''
  const id = listener.value?.local_id ?? null
  const ex = exhaustibleLeft(ws, g.value, id)
  const next = id ? nextPities(ws, g.value, id)[0] : undefined
  return [ex != null ? `残り ${ex.toLocaleString('ja-JP')} 回` : '', next ? `${next.label} まであと ${next.left.toLocaleString('ja-JP')} ${next.unit}` : ''].filter(Boolean).join(' · ')
})
const haiposUsed = computed(() => state.value?.haiposUsed ?? false)
watch(haiposUsed, (u) => { if (u) haipos.value = false })

const quick = computed(() => [...new Set([1, 10, 11, ...(g.value?.pt.bundles ?? []).map((b) => b.rolls)])].sort((a, b) => a - b).slice(0, 6))
const cost = computed(() => (g.value && count.value ? costForRolls(count.value, g.value.pt.pt_per_roll, g.value.pt.bundles) : 0))
const canDraw = computed(() => {
  if (!g.value || !listener.value || !g.value.prizes.length) return false
  if (mode.value === 'comp') return true
  return (count.value ?? 0) >= 1 || haipos.value
})

interface Shown { outcome: RollOutcome; listenerName: string; listenerId: string; trial: boolean; at: string; drawId: string | null }
const shown = ref<Shown | null>(null)
const link = ref<string | null>(null)
let dlUrl: string | null = null // link は短いリンクを優先するので、プレビューの印に使う長いリンクを別に持つ
// ログインなしで出したリンクの期限と、出せなかった理由（上限・回数・受け付けの停止、#389）
const guestUntil = ref<string | null>(null)
const linkErr = ref('')

function draw() {
  error.value = ''
  nameError.value = ''
  if (!g.value) return
  const l = listener.value
  if (!l) { nameError.value = name.value.trim() ? '参加者を選ぶか、追加してください' : '参加者の名前を入力してください'; return }
  if (!canDraw.value) { error.value = '連数を入力してください'; return }
  let req: RollRequest
  if (mode.value === 'comp') req = { mode: 'comp' }
  else req = count.value ? { mode: 'count', count: count.value, haipos: haipos.value } : { mode: 'haipos' }
  try {
    const o = roll(ws, g.value, l.local_id, req)
    const at = new Date().toISOString()
    // 結果が 0 個の引き（渡す物が無いコンプ）は記録しない（サーバーと同じ、#612）
    const drawId = trial.value || o.results.length === 0 ? null : uid('d')
    if (drawId) addDraw(toDraw(o, g.value.local_id, l.local_id, drawId))
    still.value = viaKey.value
    shown.value = { outcome: o, listenerName: l.name, listenerId: l.local_id, trial: trial.value, at, drawId }
    link.value = null
    guestUntil.value = null
    linkErr.value = ''
    haipos.value = false
    void nextTick(() => resultEl.value?.focus())
  } catch (e) {
    error.value = e instanceof RollError ? e.message : '抽選できませんでした'
  }
}

const grouped = computed(() => {
  if (!shown.value || !g.value) return []
  // 記録から消えた古い分も「持っていた」に入れる（#124-4）。今の回は入れない（#513）
  const owned = ownedBefore(ws, g.value.local_id, shown.value.listenerId, shown.value.drawId, shown.value.at)
  const m = new Map<string, { key: string; name: string; tag?: { name: string; color: string }; n: number; pity: boolean; isNew: boolean; sort: number; lose: boolean; msg: string | null }>()
  for (const r of shown.value.outcome.results) {
    const p = g.value.prizes.find((x) => x.local_id === r.prize_local_id)
    const key = p ? p.local_id : 'choice'
    const t = p?.tag_local_id ? tagMap.value.get(p.tag_local_id) : undefined
    const cur = m.get(key) ?? { key, name: p ? p.name : '好きな物と交換', tag: t, n: 0, pity: false, isNew: !!p && !p.is_lose && !owned.has(p.local_id), sort: p ? (p.is_lose ? 99 : -rank(t)) : -99, lose: !!p?.is_lose, msg: p?.is_lose ? p.lose_message : null }
    cur.n++
    cur.pity ||= r.is_pity
    m.set(key, cur)
  }
  return [...m.values()].sort((a, b) => a.sort - b.sort)
})

// 引切などで頼んだ分を引けなかったときの 1 行（#124-3）
const shortNote = computed(() => (shown.value ? shortLine(shown.value.outcome) : ''))
const winSorts = computed(() => (g.value ? g.value.prizes.filter((p) => !p.is_lose && p.tag_local_id).map((p) => -rank(tagMap.value.get(p.tag_local_id!))) : []))
const top = computed(() => topSort(winSorts.value))
const viaKey = ref(false)
const still = ref(false)
const reveal = useReveal()
function keyed(e: KeyboardEvent) { if (e.key === 'Enter' || e.key === ' ') viaKey.value = true }
const rollsOf = (o: RollOutcome) => (o.kind === 'comp' ? o.results.length : o.paid_rolls + o.haipos_rolls)
const winNames = computed(() => grouped.value.filter((x) => !x.lose).flatMap((x) => Array(x.n).fill(x.name) as string[]))

const carding = ref(false)
async function saveCard() {
  const s = shown.value
  if (!s || !g.value || carding.value) return
  carding.value = true
  try {
    const blob = await drawCards({ gacha: g.value.name, listener: s.listenerName, rolls: rollsOf(s.outcome), pt: s.outcome.pt_spent, at: s.at,
      rows: grouped.value.map((x) => ({ name: x.name, tag: x.tag?.name, color: x.tag?.color, n: x.n, pity: x.pity, lose: x.lose })) }, await cardOptions())
    const r = await shareCard(blob, `${s.listenerName}-${g.value.name}.png`)
    if (r === 'saved') toast('画像を保存しました')
  } catch { toast('画像を作れませんでした') } finally { carding.value = false }
}
async function copyShare() {
  if (!shown.value || !g.value) return
  const t = shareText(shown.value.listenerName, g.value.name, rollsOf(shown.value.outcome), winNames.value, link.value)
  toast((await copyText(t)) ? '結果をコピーしました' : 'コピーできませんでした')
}
const openOwn = () => openPreview(dlUrl)
async function copyLink() {
  if (!shown.value || !g.value) return
  linkErr.value = ''
  try {
    if (!link.value) {
      const r = await api.publishDraw(snapshot(), g.value.local_id, shown.value.listenerId, !user.value)
      link.value = r.share_url || r.dl_url; dlUrl = r.dl_url
      guestUntil.value = r.expires_at
      if (r.expires_at) rememberGuest(r.expires_at)
    }
    toast((await copyText(link.value!)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした')
  } catch (e) {
    if (e instanceof ApiError && [413, 429, 503].includes(e.status)) linkErr.value = e.message
    else toast(e instanceof ApiError ? e.message : 'リンクを作れませんでした')
  }
}

const history = computed(() => (g.value ? ws.draws.filter((d) => d.gacha_local_id === g.value!.local_id).slice(0, 8) : []))
// 名前を打つ前の札: 最近追加した参加者から 16 人
const pickGroups = computed(() => [{ label: '参加者', items: pickItems.value.slice(0, 16) }])
const REVEAL = { normal: '標準', rich: '強め', off: 'なし' } as const
const listenerName = (id: string) => ws.listeners.find((l) => l.local_id === id)?.name ?? ''
// 端末のガチャには受け取りリンクが無いので「未開封」は出さない（アカウントの画面で出す）
const unopened = (_d: Draw) => false
const time = (iso: string) => new Date(iso).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })
</script>

<template>
  <main id="main" class="page run has-action" tabindex="-1">
    <LiveStatus class="trial-bar" role="status">
      <template v-if="trial && g">
        <strong>テストモード</strong><span class="small grow">抽選しても記録されません。</span>
        <button class="btn" type="button" @click="trial = false">テストモードを終了</button>
      </template>
    </LiveStatus>
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish up" :to="`/local/g/${id}`"><Icon name="back" size="sm" />ガチャの中身</RouterLink>
        <h1>ガチャ実行</h1>
        <p v-if="g" class="ph-lead">{{ g.name }}</p>
      </div>
    </header>

    <div v-if="ready && !g" class="card empty"><Icon name="box" /><p>このガチャはありません</p><RouterLink class="btn" to="/local">一覧へ</RouterLink></div>
    <div v-else-if="g && !g.prizes.length" class="card empty"><Icon name="gift" /><p>景品がありません</p><RouterLink class="btn primary" :to="`/local/g/${id}`">景品を追加</RouterLink></div>

    <div class="run-cols">
    <div class="run-in">
    <form v-if="g && g.prizes.length" id="draw-form" class="run-stack" novalidate @keydown.capture="keyed" @pointerdown.capture="viaKey = false" @submit.prevent="draw">
      <section class="card" aria-labelledby="who-h">
        <div class="card-h"><h2 id="who-h">抽選する参加者</h2><span v-if="listener" class="small muted run-now">{{ listener.name }} さんを選択中</span></div>
        <div class="card-b run-b">
          <ListenerPicker v-model:query="name" v-model:selected="listenerId" :items="pickItems" :groups="pickGroups" :error="nameError" :hint="left" @create="createListener" />
        </div>
      </section>

      <section class="card" aria-labelledby="cnt-h">
        <div class="card-h"><h2 id="cnt-h">何連</h2></div>
        <div class="card-b run-b">
          <fieldset v-if="g.pt.comp_pt != null" class="seg" aria-label="抽選の方法">
            <label><input v-model="mode" type="radio" value="count" />連数</label>
            <label><input v-model="mode" type="radio" value="comp" />コンプ</label>
          </fieldset>
          <template v-if="mode === 'count'">
            <span class="unit run-count"><input v-model.number="count" class="pt big-in" type="number" inputmode="numeric" min="1" step="1" aria-label="連数" /><span>連</span></span>
            <div class="quick" role="group" aria-label="よく使う連数">
              <button v-for="n in quick" :key="n" class="btn" type="button" :aria-pressed="count === n" @click="count = n">{{ n }}連</button>
            </div>
          </template>
          <label v-if="g.pt.haipos_free_rolls && mode !== 'comp'" class="check" :class="{ muted: haiposUsed }">
            <input v-model="haipos" type="checkbox" :disabled="haiposUsed" />
            <span class="grow">配ポス特典 +{{ g.pt.haipos_free_rolls }}回</span><span v-if="haiposUsed" class="gtag">使用済み</span>
          </label>
        </div>
      </section>

      <details class="card fold" :open="trial">
        <summary><span class="grow">配信中の設定</span><span class="val">{{ trial ? 'テストモード' : '記録する' }} · 演出 {{ REVEAL[reveal] }}</span></summary>
        <div class="body">
          <div class="run-switch"><input id="trial-sw" v-model="trial" type="checkbox" role="switch" aria-describedby="trial-h" /><label class="run-switch-t" for="trial-sw">テストモード</label><span id="trial-h" class="hint">オンの間は、抽選しても記録されません。配信前の確認に使います。</span></div>
          <label class="field">結果の演出<select v-model="reveal"><option value="normal">標準</option><option value="rich">強め</option><option value="off">なし</option></select></label>
        </div>
      </details>
    </form>
    </div>

    <div class="run-out">
    <section v-if="g && g.prizes.length" class="card run-res" aria-labelledby="res-h">
      <div class="card-h">
        <h2 id="res-h" ref="resultEl" tabindex="-1">結果</h2>
        <template v-if="shown">
          <span v-if="shown.trial" class="gtag">テスト・記録なし</span>
          <time v-else class="small muted num" :datetime="shown.at">{{ time(shown.at) }}</time>
        </template>
      </div>
      <div v-if="!shown" class="empty"><Icon name="gift" /><p class="small muted">参加者と連数を選んで抽選すると、ここに結果が表示されます。</p></div>
      <div v-else class="card-b run-b">
        <!-- 渡す物が無かったコンプ（結果 0 個・pt 0・記録なし、#612）は、その旨だけを出す。一覧と共有の操作は出さない（#709） -->
        <template v-if="!shown.outcome.results.length">
          <p class="run-who"><strong>{{ shown.listenerName }} さん</strong></p>
          <p class="small">渡せる景品がなかったため、何も渡していません。pt は使っていません。</p>
          <p v-if="shown.outcome.stock_out_prize_names.length" class="small muted">在庫切れ: {{ shown.outcome.stock_out_prize_names.join('、') }}</p>
        </template>
        <template v-else>
        <p class="run-who"><strong>{{ shown.listenerName }} さん</strong><span class="small muted num">{{ rollsOf(shown.outcome) }}{{ shown.outcome.kind === 'comp' ? '個' : '連' }}<template v-if="shown.outcome.pt_spent"> · {{ shown.outcome.pt_spent.toLocaleString('ja-JP') }}pt</template> · 当たり {{ winNames.length }} 件</span></p>
        <ul :key="shown.at" class="list run-list" :class="{ still: still || reveal === 'off', rich: reveal === 'rich' }">
          <li v-for="(x, i) in grouped" :key="x.key" class="item res reveal" :class="[{ lose: x.lose, shine: !x.lose && x.sort === top }, reveal === 'rich' ? `t${revealTier(i, x.sort, x.lose, winSorts)}` : '']" :style="{ ...revealVars(i), '--c': x.tag?.color ?? undefined }">
            <span class="rar-w"><Rarity :name="x.tag?.name" :color="x.tag?.color" /></span>
            <span class="grow"><span class="title" :title="x.name">{{ x.name }}</span><span v-if="x.msg" class="sub">{{ x.msg }}</span></span>
            <span v-if="x.pity" class="gtag hot">天井</span>
            <span v-if="x.isNew && !shown.trial" class="gtag info">NEW</span>
            <span class="num cnt">×{{ x.n }}</span>
          </li>
        </ul>
        <p v-if="shortNote" class="small muted">{{ shortNote }}</p>
        <p v-if="shown.outcome.stock_out_prize_names.length" class="small muted">在庫切れ: {{ shown.outcome.stock_out_prize_names.join('、') }}</p>
        <p v-if="shown.trial" class="small muted">テスト抽選の結果は記録されません。</p>
        <template v-else>
          <div class="run-acts">
            <button class="btn primary" type="button" @click="copyLink"><Icon name="link" size="sm" />受け取りリンクをコピー</button>
            <a v-if="link" class="btn" :href="link" target="_blank" rel="noopener" @click="openOwn"><Icon name="eye" size="sm" />受け取りページを表示</a>
          </div>
          <p v-if="guestUntil" class="small muted">{{ guestNote(guestUntil) }}</p>
          <p v-if="linkErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ linkErr }}</p>
          <div class="run-acts">
            <button class="btn quiet" type="button" @click="copyShare"><Icon name="copy" size="sm" />X 用にコピー</button>
            <button class="btn quiet" type="button" :disabled="carding" @click="saveCard"><Icon name="image" size="sm" />画像で共有</button>
          </div>
        </template>
        </template>
      </div>
    </section>

    <section v-if="g && g.prizes.length" class="card" aria-labelledby="hist-h">
      <div class="card-h"><h2 id="hist-h">直前に抽選した</h2></div>
      <ul v-if="history.length" class="list">
        <li v-for="d in history" :key="d.local_id" class="item">
          <span class="grow"><span class="title">{{ listenerName(d.listener_local_id) }} さん</span>
            <span class="sub num">{{ d.kind === 'comp' ? 'コンプ' : `${d.paid_rolls + d.haipos_rolls}連` }}<template v-if="d.pt_spent"> · {{ d.pt_spent.toLocaleString('ja-JP') }}pt</template> · {{ time(d.at) }}</span></span>
          <span v-if="unopened(d)" class="gtag">未開封</span>
        </li>
      </ul>
      <div v-else class="empty"><Icon name="history" /><p class="small muted">このガチャはまだ抽選されていません。</p></div>
    </section>
    </div>
    </div>

    <div v-if="g && g.prizes.length" class="actionbar" @keydown.capture="keyed" @pointerdown.capture="viaKey = false">
      <div class="inner">
        <p id="conv" class="conv num" aria-live="polite">
          <strong>{{ listener ? `${listener.name} さん` : '抽選する参加者を選択' }}</strong>
          <span class="muted">
            <template v-if="mode === 'comp'">コンプ · 当たり {{ g.prizes.filter((p) => !p.is_lose).length }} 個 · {{ g.pt.comp_pt?.toLocaleString('ja-JP') }}pt</template>
            <template v-else-if="count">{{ count.toLocaleString('ja-JP') }}連<template v-if="cost"> · {{ cost.toLocaleString('ja-JP') }}pt</template></template>
            <template v-else>連数を入力する</template>
            <template v-if="haipos && mode !== 'comp'"> + 配ポス {{ g.pt.haipos_free_rolls }}回</template>
          </span>
        </p>
        <button class="btn big" :class="trial ? 'trial' : 'primary'" type="submit" form="draw-form" :disabled="!listener"><span class="lbl"><Icon name="play" size="sm" />{{ trial ? 'テスト抽選' : '抽選する' }}</span></button>
        <p v-if="error" class="err run-err" role="alert"><Icon name="alert" size="sm" />{{ error }}</p>
      </div>
    </div>
  </main>
</template>
