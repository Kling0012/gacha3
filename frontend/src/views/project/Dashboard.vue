<script setup lang="ts">
// ダッシュボード（設計案 6 章、新しいデザインのモック 2026-11-28 の viewDash）:
// 数の要約・次の手順・進め方・最近の抽選・ガチャ。今までの「対応が必要」・くわしい数・pt の円換算も残す
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type Dashboard, type DrawRow, type GachaSet, type Project } from '../../api/index.ts'
import { errText, fmtBytes, num, statusLabel, timeText } from '../../components/account/util.ts'
import { dashTodos } from '../../domain/dashTodos.ts'
import { dashSteps, nextStep } from '../../domain/dashNext.ts'
import { user } from '../../store/session.ts'
import { copyText, toast } from '../../toast.ts'
import { usePageTitle } from '../../composables/pageTitle.ts'

const props = defineProps<{ pid: number }>()
const project = ref<Project | null>(null)
const d = ref<Dashboard | null>(null)
const loadErr = ref<unknown>(null)
// ガチャの一覧と最近の抽選は別に読む（読めなければその欄に理由を出す）
const sets = ref<GachaSet[] | null>(null)
const setsErr = ref('')
const recent = ref<DrawRow[] | null>(null)
const recentErr = ref('')
// 最近の抽選の行から受け取りリンクをコピーする（参加者の id → リンク。読めなければボタンを出さない）
const links = ref(new Map<number, string>())
let seq = 0
watch(() => props.pid, async (pid) => {
  const my = ++seq
  project.value = null; d.value = null; loadErr.value = null
  sets.value = null; setsErr.value = ''; recent.value = null; recentErr.value = ''; links.value = new Map()
  void api.listTargets(pid).then((ts) => { if (my === seq) links.value = new Map(ts.flatMap((t) => { const u = t.share_url ?? t.dl_url; return u ? [[t.id, u] as [number, string]] : [] })) }, () => {})
  void api.listSets(pid).then((v) => { if (my === seq) sets.value = v }, (e) => { if (my === seq) setsErr.value = errText(e, 'ガチャを読み込めませんでした') })
  void api.historyDraws(pid, { page: 1, page_size: 4 }).then((v) => { if (my === seq) recent.value = v.items }, (e) => { if (my === seq) recentErr.value = errText(e, '抽選を読み込めませんでした') })
  try {
    const [p, v] = await Promise.all([api.getProject(pid), api.dashboard(pid)])
    if (my === seq) { project.value = p; d.value = v }
  } catch (e) { if (my === seq) loadErr.value = e }
}, { immediate: true })
onBeforeUnmount(() => { seq++ })
usePageTitle(computed(() => (project.value ? `ダッシュボード – ${project.value.name}` : 'ダッシュボード')))

// 対応が必要な物（数字から作る。0 件なら欄ごと出さない）
const todos = computed(() => (d.value ? dashTodos(props.pid, d.value) : []))
const setCount = computed(() => (d.value ? Object.values(d.value.sets).reduce((a, n) => a + n, 0) : 0))
// 当たりの景品の数（ハズレは数えない）
const prizeCount = computed(() => sets.value?.reduce((a, s) => a + s.prizes.filter((z) => !z.is_lose).length, 0) ?? null)
const next = computed(() => (d.value && sets.value && recent.value ? nextStep(props.pid, sets.value, d.value, recent.value[0] ?? null, timeText) : null))
const steps = computed(() => (d.value && sets.value ? dashSteps(sets.value, d.value) : null))
const firstTodo = computed(() => steps.value?.findIndex((s) => !s.done) ?? -1)
// 1 回の引きの当たりの数（ハズレは数えない）
const wins = (r: DrawRow) => r.items.reduce((a, z) => a + (z.is_lose ? 0 : z.count), 0)
const DASH_SETS = 6
const shownSets = computed(() => sets.value?.slice(0, DASH_SETS) ?? [])
async function copyLink(r: DrawRow) {
  const u = links.value.get(r.target_id)
  toast(u && (await copyText(u)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした')
}

// 発注原価と利益（B-6）。1pt の円は配信者ごとに 1 つ、原価の所に畳んで置く
const yen = (v: number) => `${num(v)}円`
const rate = ref('')
const rateErr = ref('')
watch(d, (v) => { rate.value = v?.cost?.pt_yen_rate == null ? '' : String(v.cost.pt_yen_rate) })
async function saveRate() {
  rateErr.value = ''
  const v = rate.value.trim() === '' ? null : Number(rate.value)
  if (v != null && !(v > 0)) { rateErr.value = '0 より大きい数を入れてください'; return }
  try { await api.setPtYenRate(v); d.value = await api.dashboard(props.pid); toast(v == null ? '円換算を解除しました' : `1pt を ${v} 円に設定しました`) } catch (e) { rateErr.value = errText(e, '保存できませんでした') }
}
</script>

<template>
  <main id="main" class="page has-nav" tabindex="-1">
    <div class="ph">
      <div class="ph-t">
        <p class="ev-kicker">ダッシュボード</p>
        <h1>{{ project?.name ?? 'ダッシュボード' }}</h1>
        <p v-if="user?.username" class="muted">配信者: {{ user.username }}</p>
      </div>
      <div class="ph-acts"><RouterLink class="btn primary" :to="`/p/${pid}/run`"><Icon name="play" size="sm" />ガチャを回す</RouterLink></div>
    </div>
    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!d" class="sk" style="height: 160px" aria-busy="true"><span class="sr-only">読み込み中</span></div>
    <div v-else class="ev-dash">
      <section class="ev-stats" aria-label="数字の要約">
        <RouterLink class="card ev-stat" :to="`/p/${pid}/targets`"><span class="ev-stat-top"><span class="ev-stat-l">参加者</span><span class="ev-stat-ic"><Icon name="users" /></span></span><span class="ev-stat-n num">{{ num(d.listeners) }}<small>人</small></span></RouterLink>
        <RouterLink class="card ev-stat" :to="`/p/${pid}/sets`"><span class="ev-stat-top"><span class="ev-stat-l">景品</span><span class="ev-stat-ic"><Icon name="gift" /></span></span><span class="ev-stat-n num"><template v-if="prizeCount != null">{{ num(prizeCount) }}<small>件</small></template><span v-else class="sk ev-stat-sk" aria-label="読み込み中" /></span></RouterLink>
        <RouterLink class="card ev-stat" :to="`/p/${pid}/sets`"><span class="ev-stat-top"><span class="ev-stat-l">ガチャ</span><span class="ev-stat-ic"><Icon name="box" /></span></span><span class="ev-stat-n num">{{ num(setCount) }}<small>個</small></span></RouterLink>
        <RouterLink class="card ev-stat" :to="`/p/${pid}/history`"><span class="ev-stat-top"><span class="ev-stat-l">抽選回数</span><span class="ev-stat-ic"><Icon name="play" /></span></span><span class="ev-stat-n num">{{ num(d.rolls_total) }}<small>回</small></span></RouterLink>
      </section>

      <section v-if="next" class="card ev-next" aria-labelledby="next-h">
        <div class="card-b ev-next-in">
          <span class="ev-next-ic"><Icon :name="next.icon" size="lg" /></span>
          <div class="ev-next-body"><p class="ev-kicker">次の手順</p><h2 id="next-h">{{ next.title }}</h2><p class="muted">{{ next.text }}</p></div>
          <RouterLink class="btn primary ev-next-btn" :to="next.to">{{ next.btn }}<Icon name="chevron" size="sm" /></RouterLink>
        </div>
      </section>

      <section v-if="todos.length" class="card" aria-labelledby="todo-h">
        <div class="card-h"><h2 id="todo-h">対応が必要</h2></div>
        <ul class="list ev-todo">
          <li v-for="t in todos" :key="t.key">
            <RouterLink class="item" :to="t.to"><Icon :name="t.icon" /><span class="grow"><span class="title">{{ t.label }}</span></span><span class="cnt num">{{ t.count }}</span><span class="go">{{ t.action }}</span><Icon name="chevron" class="chev" /></RouterLink>
          </li>
        </ul>
      </section>

      <div class="ev-cols2">
        <section class="card" aria-labelledby="steps-h">
          <div class="card-h"><h2 id="steps-h">進め方</h2><span v-if="steps" class="small muted num">{{ steps.filter((s) => s.done).length }} / {{ steps.length }} 済み</span></div>
          <p v-if="setsErr" class="err card-b" role="alert"><Icon name="alert" size="sm" />{{ setsErr }}</p>
          <ol v-else-if="steps" class="ev-steps">
            <li v-for="(s, i) in steps" :key="s.title" :class="{ done: s.done }">
              <span class="ev-step-n num" aria-hidden="true"><Icon v-if="s.done" name="check" size="sm" /><template v-else>{{ i + 1 }}</template></span>
              <span class="ev-step-main"><span class="ev-step-t">{{ s.title }}</span><span class="ev-step-sub">{{ s.text }}</span></span>
              <span v-if="s.done" class="ev-tag ok">済み</span><span v-else-if="i === firstTodo" class="ev-tag hot">ここから</span>
            </li>
          </ol>
          <div v-else class="card-b" aria-busy="true"><span class="sk ev-sk-row" /><span class="sr-only">読み込み中</span></div>
        </section>

        <section class="card" aria-labelledby="recent-h">
          <div class="card-h"><h2 id="recent-h">最近の抽選</h2><RouterLink class="btn quiet ev-h-btn" :to="`/p/${pid}/history`">履歴をすべて表示</RouterLink></div>
          <p v-if="recentErr" class="err card-b" role="alert"><Icon name="alert" size="sm" />{{ recentErr }}</p>
          <div v-else-if="recent == null" class="card-b" aria-busy="true"><span class="sk ev-sk-row" /><span class="sr-only">読み込み中</span></div>
          <ul v-else-if="recent.length" class="list">
            <li v-for="r in recent" :key="r.key" class="item ev-draw">
              <span class="grow">
                <span class="title"><RouterLink v-if="r.target_name" class="ev-who" :to="`/p/${pid}/t/${r.target_id}`">{{ r.target_name }} さん</RouterLink></span>
                <span class="sub num">{{ r.gacha_set_name }} · {{ r.rolls }}連 · 当たり {{ wins(r) }} · {{ timeText(r.at) }}</span>
              </span>
              <span v-if="r.voided" class="ev-tag">取り消し</span><span v-else class="num small ev-nowrap">{{ num(r.pt) }}pt</span>
              <button v-if="!r.voided && links.get(r.target_id)" type="button" class="btn icon quiet" :aria-label="`${r.target_name ?? '参加者'} さんの受け取りリンクをコピー`" @click="copyLink(r)"><Icon name="link" /></button>
            </li>
          </ul>
          <div v-else class="empty ev-empty"><Icon name="history" /><p class="muted small">まだ抽選していません。ガチャ実行画面で抽選すると、ここに表示されます。</p></div>
        </section>
      </div>

      <section class="card" aria-labelledby="gl-h">
        <div class="card-h"><h2 id="gl-h">ガチャ</h2><RouterLink class="btn quiet ev-h-btn" :to="`/p/${pid}/sets`">すべて表示<span v-if="sets" class="num muted">{{ num(sets.length) }}</span></RouterLink></div>
        <p v-if="setsErr" class="err card-b" role="alert"><Icon name="alert" size="sm" />{{ setsErr }}</p>
        <div v-else-if="sets == null" class="card-b" aria-busy="true"><span class="sk ev-sk-row" /><span class="sr-only">読み込み中</span></div>
        <template v-else-if="sets.length">
          <ul class="list">
            <li v-for="s in shownSets" :key="s.id">
              <RouterLink class="item" :to="`/p/${pid}/g/${s.id}`">
                <span class="grow"><span class="title">{{ s.name }}</span><span class="sub num">景品 {{ num(s.prizes.filter((z) => !z.is_lose).length) }} 件 · 抽選 {{ num(s.roll_count) }} 回</span></span>
                <span class="ev-tag" :class="{ ok: s.status === 'active' }">{{ statusLabel(s.status) }}</span><Icon name="chevron" class="chev" />
              </RouterLink>
            </li>
          </ul>
          <p v-if="sets.length > DASH_SETS" class="small muted card-f">ほかの {{ num(sets.length - DASH_SETS) }} 個は「すべて表示」から確認できます。</p>
        </template>
        <div v-else class="empty ev-empty"><Icon name="gift" /><p class="muted small">ガチャがまだありません。</p><RouterLink class="btn" :to="`/p/${pid}/sets`"><Icon name="plus" size="sm" />ガチャを作成</RouterLink></div>
      </section>

      <section class="card" aria-labelledby="nums-h">
        <div class="card-h"><h2 id="nums-h">くわしい数字</h2></div>
        <div class="card-b stack">
          <ul class="nums">
            <li><RouterLink :to="`/p/${pid}/history`"><span class="k">今日の回数</span><span class="v num">{{ num(d.rolls_today) }}</span></RouterLink></li>
            <li><RouterLink :to="`/p/${pid}/history`"><span class="k">使われた pt</span><span class="v num">{{ num(d.pt_total) }}pt</span></RouterLink></li>
            <li><RouterLink :to="`/p/${pid}/targets`"><span class="k">未開封の参加者</span><span class="v num">{{ num(d.unopened) }}</span></RouterLink></li>
            <li><RouterLink :to="`/p/${pid}/sets`"><span class="k">有効なガチャ</span><span class="v num">{{ num(d.sets.active ?? 0) }}<small v-if="d.sets.draft"> · 下書き {{ num(d.sets.draft) }}</small></span></RouterLink></li>
            <li><RouterLink to="/files"><span class="k">景品ファイル</span><span class="v num">{{ num(d.files) }}<small v-if="d.file_bytes"> · {{ fmtBytes(d.file_bytes) }}</small></span></RouterLink></li>
            <li><RouterLink to="/files"><span class="k">在庫切れ</span><span class="v num">{{ num(d.out_of_stock) }}</span></RouterLink></li>
            <li v-if="d.cost"><RouterLink to="/files"><span class="k">発注原価</span><span class="v num">{{ yen(d.cost.cost_yen) }}</span></RouterLink></li>
            <template v-if="d.cost?.sales_yen != null">
              <li><RouterLink :to="`/p/${pid}/history`"><span class="k">売上</span><span class="v num">{{ yen(d.cost.sales_yen) }}</span></RouterLink></li>
              <li><RouterLink :to="`/p/${pid}/history`"><span class="k">利益</span><span class="v num">{{ yen(d.cost.profit_yen!) }}</span></RouterLink></li>
              <li v-if="d.cost.margin != null"><RouterLink :to="`/p/${pid}/history`"><span class="k">利益率</span><span class="v num">{{ Math.round(d.cost.margin * 1000) / 10 }}%</span></RouterLink></li>
            </template>
          </ul>
          <details v-if="d.cost" class="fold">
            <summary>pt の円換算<span class="val num">{{ d.cost.pt_yen_rate == null ? '未設定' : `1pt ${d.cost.pt_yen_rate}円` }}</span></summary>
            <div class="body">
              <form class="row end" novalidate @submit.prevent="saveRate">
                <label class="field">1pt<span class="unit"><input v-model="rate" class="pt" inputmode="decimal" autocomplete="off" :aria-invalid="!!rateErr" aria-describedby="rate-err" /><span>円</span></span></label>
                <button class="btn" type="submit">保存</button>
              </form>
              <p id="rate-err" class="err" role="alert"><template v-if="rateErr"><Icon name="alert" size="sm" />{{ rateErr }}</template></p>
            </div>
          </details>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.nums { list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: var(--space-2); margin: 0; }
.nums a { display: grid; gap: 2px; padding: var(--space-3) var(--space-4); background: var(--color-muted); border-radius: var(--radius-md); color: inherit; text-decoration: none; }
@media (hover: hover) and (pointer: fine) { .nums a:hover { background: var(--color-border); } }
.end { align-items: flex-end; }
.k { font-size: var(--text-sm); color: var(--color-muted-foreground); }
.v { font-size: var(--text-xl); font-weight: 700; }
.v small { font-size: var(--text-sm); font-weight: 400; color: var(--color-muted-foreground); }
.fold { border-radius: var(--radius-lg); }
.ev-todo .item { min-height: 52px; }
.ev-todo .cnt { font-size: var(--text-lg); font-weight: 700; }
.ev-todo .go { font-size: var(--text-sm); font-weight: 600; color: var(--color-primary-text); }
.ev-who { color: inherit; text-decoration: none; }
.ev-who:hover { text-decoration: underline; }
.ev-sk-row { display: block; height: 20px; width: 60%; }
.ev-stat-sk { display: inline-block; width: 3ch; height: 28px; vertical-align: middle; }
</style>
