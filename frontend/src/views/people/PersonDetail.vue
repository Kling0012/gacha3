<script setup lang="ts">
// 参加者の詳細（D1・D2）。新しいデザインのモック（docs/design/mock の member、2026-11-28）の形:
// 見出し・数字の要約・切り替え（イベントごと・抽選の記録・pt の記録）・受け取りリンク・Discord の送り先・名前とまとめる・アーカイブ。
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import PtLog from './PtLog.vue'
import { api, type DrawSummary, type GlobalDrawRow, type Person, type PersonDetail } from '../../api/index.ts'
import { rollsText } from '../../domain/historyDraws.ts'
import { nameKey, searchNames } from '../../domain/names.ts'
import { dateText, errText, num, timeText } from '../../components/account/util.ts'
import { copyText, toast } from '../../toast.ts'

const props = defineProps<{ lid: number }>()
const router = useRouter()
const p = ref<PersonDetail | null>(null)
const loadErr = ref<unknown>(null)
const newName = ref('')
const error = ref('')
const others = ref<Person[]>([])
const mq = ref('')
const merging = ref(false)
type Tab = 'events' | 'draws' | 'pt'
const tab = ref<Tab>('events')
const ptCount = ref<number | null>(null)
const ptLog = ref<InstanceType<typeof PtLog>>()

// 要約の「抽選した回数」と「最後に抽選した日」: 取り消していない抽選だけ（全部のイベントの履歴をこの人で絞る）
const live = ref<{ summary: DrawSummary; last: string | null } | null>(null)
async function loadLive() {
  try { const r = await api.allHistoryDraws({ listener_id: props.lid, state: 'live', page_size: 1 }); live.value = { summary: r.summary, last: r.items[0]?.at ?? null } } catch { live.value = null }
}
async function load() {
  try { p.value = await api.getPerson(props.lid); newName.value = p.value.name } catch (e) { loadErr.value = e }
}

const active = computed(() => p.value?.participations.filter((x) => !x.is_archived) ?? [])
const stopped = computed(() => p.value?.participations.filter((x) => x.is_archived) ?? [])
const prizes = computed(() => active.value.reduce((a, x) => a + x.prize_count, 0))
const link = computed(() => p.value?.share_url ?? p.value?.dl_url ?? null)
async function copy(url: string | null | undefined, what: string) { toast(url && (await copyText(url)) ? `${what}をコピーしました` : 'コピーできませんでした') }
async function recordPt() { tab.value = 'pt'; await ptLog.value?.focus() }

// ---- 抽選の記録（全部のイベントの履歴をこの人で。検索・イベント・状態で絞る）
const draws = ref<GlobalDrawRow[] | null>(null)
const dSummary = ref<DrawSummary | null>(null)
const dTotal = ref(0)
const dPage = ref(1)
const dPages = ref(0)
const dBusy = ref(false)
const dErr = ref('')
const dq = ref('')
const dev = ref('')
const dst = ref<'all' | 'live' | 'voided'>('all')
let seq = 0
async function loadDraws(more = false) {
  const my = ++seq
  dBusy.value = true
  try {
    const r = await api.allHistoryDraws({ listener_id: props.lid, state: dst.value, q: dq.value.trim() || undefined, project_id: dev.value ? Number(dev.value) : undefined, page: more ? dPage.value + 1 : 1, page_size: 50 })
    if (my !== seq) return
    draws.value = more ? [...(draws.value ?? []), ...r.items] : r.items
    dSummary.value = r.summary; dTotal.value = r.total; dPage.value = r.page; dPages.value = r.pages; dErr.value = ''
  } catch (e) { if (my === seq) { draws.value ??= []; dErr.value = errText(e, '抽選の記録を読めませんでした') } } finally { if (my === seq) dBusy.value = false }
}
let timer: ReturnType<typeof setTimeout> | undefined
watch(dq, () => { clearTimeout(timer); timer = setTimeout(() => void loadDraws(), 300) })
watch([dev, dst], () => void loadDraws())
const dFiltered = computed(() => !!dq.value.trim() || !!dev.value || dst.value !== 'all')
function dClear() { dq.value = ''; dev.value = ''; dst.value = 'all' }
// immediate の watch は、中で触る ref（draws など）の宣言より後に置く（前に置くと TDZ で setup が落ちて画面が真っ白になる）
watch(() => props.lid, () => {
  p.value = null; loadErr.value = null; merging.value = false; live.value = null; ptCount.value = null; tab.value = 'events'
  draws.value = null; dq.value = ''; dev.value = ''; dst.value = 'all'
  void load(); void loadLive(); void loadDraws()
}, { immediate: true })
const wins = (d: GlobalDrawRow) => d.items.filter((x) => !x.is_lose).reduce((a, x) => a + x.count, 0)
// 抽選の記録の「イベント」の選択肢: この人が参加したイベント（アーカイブしていないイベントだけ履歴が出る）
const evOptions = computed(() => [...new Map((p.value?.participations ?? []).map((x) => [x.project_id, x.project_name])).entries()])

// ---- 名前・まとめる・アーカイブ
async function rename() {
  error.value = ''
  if (!p.value) return
  try { await api.renamePerson(p.value.id, newName.value); await load(); toast('名前を変更しました') } catch (e) { error.value = errText(e, '変更できませんでした') }
}
async function openMerge() {
  merging.value = !merging.value
  if (merging.value && !others.value.length) others.value = (await api.listPeople()).filter((x) => x.id !== props.lid)
}
const candidates = computed(() => (nameKey(mq.value) ? searchNames(others.value, mq.value) : others.value).slice(0, 30))
async function merge(o: Person) {
  if (!p.value || !confirm(`「${o.name}」を「${p.value.name}」にまとめます。参加したイベントと受け取りリンクはそのまま残ります`)) return
  try { await api.mergePeople(p.value.id, o.id); merging.value = false; others.value = []; await load(); void loadLive(); void loadDraws(); toast(`${o.name} さんをまとめました`) } catch (e) { toast(errText(e, 'まとめられませんでした')) }
}
async function archive() {
  if (!p.value || !confirm(`「${p.value.name}」をアーカイブします。名前で探しても出なくなります。各イベントの受け取りリンクはそのままです`)) return
  try { await api.archivePerson(p.value.id); toast('アーカイブしました'); router.replace('/listeners') } catch (e) { error.value = errText(e, 'アーカイブできませんでした') }
}
async function restore() {
  if (!p.value) return
  try { await api.restorePerson(p.value.id); await load(); toast('戻しました') } catch (e) { error.value = errText(e, '戻せませんでした') }
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish up" to="/listeners"><Icon name="back" size="sm" />参加者</RouterLink>
        <h1>{{ p ? `${p.name} さん` : '参加者' }}</h1>
        <p class="ph-lead">すべてのイベントで共通の参加者です。この人の記録はすべてここにあります。</p>
      </div>
      <div v-if="p" class="ph-acts">
        <button class="btn" type="button" :disabled="p.is_archived" @click="recordPt"><Icon name="plus" size="sm" />pt を記録</button>
      </div>
    </header>
    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!p" class="pe-stack" aria-busy="true" aria-label="読み込み中"><span class="pe-sk sk-a" /><span class="pe-sk sk-b" /></div>
    <div v-else class="pe-stack">
      <p v-if="p.is_archived" class="free-note"><Icon name="archive" size="sm" /><span class="grow">アーカイブした参加者です。名前で探しても出ません。記録は変更できません。</span><button class="btn quiet" type="button" @click="restore">元に戻す</button></p>

      <section class="pe-stats" aria-label="数字の要約、すべてのイベント">
        <div class="card pe-stat"><span class="pe-stat-l">残り pt</span><span class="pe-stat-n">{{ num(p.pt_balance) }}<small>pt</small></span><span class="pe-stat-sub">すべてのイベントで共通です</span></div>
        <div class="card pe-stat"><span class="pe-stat-l">抽選した回数</span><span class="pe-stat-n">{{ live ? num(live.summary.draw_count) : '—' }}<small>回</small></span>
          <span class="pe-stat-sub num">{{ live ? (live.last ? `最後に抽選した日 ${dateText(live.last)}` : 'まだ抽選していません') : '' }}</span></div>
        <div class="card pe-stat"><span class="pe-stat-l">使った pt</span><span class="pe-stat-n">{{ num(p.total_pt_spent) }}<small>pt</small></span></div>
        <div class="card pe-stat"><span class="pe-stat-l">受け取る景品</span><span class="pe-stat-n">{{ num(prizes) }}<small>件</small></span><span class="pe-stat-sub num">{{ num(active.length) }} イベントの合計</span></div>
      </section>

      <div>
        <div class="pe-tabs tabs" role="group" aria-label="この人の記録を切り替える">
          <button class="fchip" type="button" :aria-pressed="tab === 'events'" @click="tab = 'events'"><Icon name="box" size="sm" />イベントごと<span class="num">{{ num(p.participations.length) }}</span></button>
          <button class="fchip" type="button" :aria-pressed="tab === 'draws'" @click="tab = 'draws'"><Icon name="history" size="sm" />抽選の記録<span v-if="live" class="num">{{ num(live.summary.draw_count) }}</span></button>
          <button class="fchip" type="button" :aria-pressed="tab === 'pt'" @click="tab = 'pt'"><Icon name="list" size="sm" />pt の記録<span v-if="ptCount != null" class="num">{{ num(ptCount) }}</span></button>
        </div>

        <section v-show="tab === 'events'" class="card" aria-labelledby="pp-h">
          <div class="card-h"><h2 id="pp-h">イベントごと</h2><span class="pe-count">{{ num(p.participations.length) }} 件</span></div>
          <ul v-if="p.participations.length" class="pe-rows">
            <li v-for="x in [...active, ...stopped]" :key="x.target_id" class="pe-rowbtn">
              <RouterLink class="pe-link" :to="`/p/${x.project_id}/t/${x.target_id}`">
                <span class="pe-main"><span class="pe-title">{{ x.project_name }}</span>
                  <span class="pe-sub num">景品 {{ num(x.prize_count) }} 件 · 使った {{ num(x.total_pt_spent) }}pt · 参加した日 {{ dateText(x.created_at) }}</span></span>
                <span v-if="x.is_archived" class="pe-tag bad">リンク停止中</span>
                <Icon name="chevron" size="sm" />
              </RouterLink>
              <button v-if="!x.is_archived" class="btn icon quiet cp" type="button" :aria-label="`${x.project_name} の受け取りリンクをコピー`" @click="copy(x.share_url ?? x.dl_url, '受け取りリンク')"><Icon name="link" /></button>
            </li>
          </ul>
          <div v-else class="pe-empty"><Icon name="box" /><p class="small muted">まだどのイベントにも参加していません。ガチャ実行画面でこの人を選ぶと、そのイベントの参加者になります。</p></div>
        </section>

        <div v-show="tab === 'draws'" class="pe-stack-md">
          <section class="card pe-filter" role="search" aria-label="抽選の記録を絞り込む">
            <label class="field pe-q">検索<input v-model="dq" type="search" autocomplete="off" placeholder="景品・ガチャの名前" /></label>
            <label class="field">イベント<select v-model="dev"><option value="">すべてのイベント</option><option v-for="[id, name] in evOptions" :key="id" :value="String(id)">{{ name }}</option></select></label>
            <fieldset class="pe-fit"><legend>状態</legend>
              <div class="pe-tabs">
                <button v-for="[v, l] in ([['all', 'すべて'], ['live', '有効だけ'], ['voided', '取り消しだけ']] as const)" :key="v" class="fchip" type="button" :aria-pressed="dst === v" @click="dst = v">{{ l }}</button>
              </div>
            </fieldset>
          </section>
          <section class="card" aria-label="抽選の記録" :aria-busy="dBusy">
            <div v-if="dFiltered" class="card-h pe-act"><span class="pe-on grow">絞り込み中 · {{ num(dTotal) }} 回</span><button class="btn quiet" type="button" @click="dClear"><Icon name="x" size="sm" />絞り込みを外す</button></div>
            <div v-if="dSummary && draws?.length" class="card-h"><p class="small muted num">{{ dst === 'all' ? '取り消しを含めて ' : '' }}{{ num(dSummary.draw_count) }} 回の抽選 · {{ num(dSummary.roll_count) }} 連<template v-if="dSummary.pt_total"> · {{ num(dSummary.pt_total) }}pt</template></p></div>
            <ul v-if="draws == null" class="pe-rows" aria-hidden="true"><li v-for="i in 3" :key="i"><span class="pe-sk w60" /></li></ul>
            <p v-else-if="dErr" class="card-b err" role="alert"><Icon name="alert" size="sm" />{{ dErr }}</p>
            <ul v-else-if="draws.length" class="pe-rows">
              <li v-for="d in draws" :key="`${d.project_id}-${d.key}`" class="pe-rowbtn" :class="{ 'pe-void': d.voided }">
                <component :is="d.project_id != null ? 'RouterLink' : 'div'" class="pe-link" :to="d.project_id != null ? `/p/${d.project_id}/history` : undefined">
                  <span class="pe-main"><span class="pe-title">{{ d.gacha_set_name }}</span>
                    <span class="pe-sub num">{{ d.project_name }} · {{ rollsText(d) }} · 当たり {{ num(wins(d)) }} · <time :datetime="d.at">{{ timeText(d.at) }}</time></span></span>
                  <span v-if="d.voided" class="pe-tag bad">取り消し</span>
                  <span v-else-if="d.pt" class="pe-end small num">{{ num(d.pt) }}pt</span>
                  <Icon v-if="d.project_id != null" name="chevron" size="sm" />
                </component>
              </li>
            </ul>
            <div v-else class="pe-empty"><Icon name="history" /><p class="small muted">{{ dFiltered ? 'この絞り込みに当てはまる抽選はありません。' : 'まだ抽選していません。' }}</p>
              <button v-if="dFiltered" class="btn" type="button" @click="dClear">絞り込みを外す</button></div>
            <div v-if="draws && dPage < dPages" class="pe-more"><span class="small muted num" role="status">{{ num(draws.length) }} / {{ num(dTotal) }} 回</span><button class="btn" type="button" :disabled="dBusy" @click="loadDraws(true)">さらに表示</button></div>
          </section>
          <p class="hint">抽選の取り消しや直しは、行を押して開くイベントの履歴で行います。</p>
        </div>

        <div v-show="tab === 'pt'"><PtLog ref="ptLog" :lid="p.id" :balance="p.pt_balance" :disabled="p.is_archived" @changed="load" @count="ptCount = $event" /></div>
      </div>

      <section class="card" aria-labelledby="lk-h">
        <div class="card-h"><h2 id="lk-h">受け取りリンク</h2><span class="pe-tag ok">使える</span></div>
        <div class="card-b pe-stack-md">
          <p class="small pe-url">{{ link }}</p>
          <div class="pe-act">
            <button class="btn primary" type="button" @click="copy(link, '受け取りリンク')"><Icon name="link" size="sm" />リンクをコピー</button>
            <a class="btn" :href="link ?? undefined" target="_blank" rel="noopener"><Icon name="eye" size="sm" />参加者向けの表示を確認</a>
          </div>
          <p class="hint">リンクは 1 人に 1 つで、すべてのイベントの景品がまとめて並びます。イベントごとのリンクは「イベントごと」の行からコピーできます。</p>
        </div>
      </section>

      <section class="card" aria-labelledby="md-h">
        <div class="card-h"><h2 id="md-h">Discord の送り先</h2><span class="pe-tag" :class="{ ok: p.discord_channel_id }">{{ p.discord_channel_id ? '設定済み' : '未設定' }}</span></div>
        <div class="card-b pe-act">
          <p class="grow small" :class="{ muted: !p.discord_channel_id }">{{ p.discord_channel_id ? 'この人のチャンネルに、抽選の結果と受け取りリンクを送ります。' : 'Discord 連携をすると、抽選のたびに結果と受け取りリンクを自動で送れます。' }}</p>
          <RouterLink class="btn" to="/discord"><Icon name="mail" size="sm" />{{ p.discord_channel_id ? 'Discord の設定へ' : 'Discord 連携へ' }}</RouterLink>
        </div>
      </section>

      <section class="card" aria-labelledby="nm-h">
        <div class="card-h"><h2 id="nm-h">名前とまとめる</h2></div>
        <div class="card-b pe-stack-md">
          <form class="pe-act end" novalidate @submit.prevent="rename">
            <label class="field grow">名前<input v-model="newName" maxlength="40" autocomplete="off" :disabled="p.is_archived" :aria-invalid="!!error" aria-describedby="ps-err" /></label>
            <button class="btn" type="submit" :disabled="!newName.trim() || newName === p.name || p.is_archived">変更</button>
          </form>
          <p id="ps-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
          <div class="pe-act">
            <p class="grow small muted">同じ人が別の名前で入っているときは、1 人にまとめられます。</p>
            <button class="btn" type="button" :aria-expanded="merging" aria-controls="merge-box" :disabled="p.is_archived" @click="openMerge"><Icon name="users" size="sm" />別の参加者とまとめる</button>
          </div>
          <div v-if="merging" id="merge-box" class="pe-stack-md">
            <label class="field">まとめる人を検索<input v-model="mq" type="search" autocomplete="off" /></label>
            <ul v-if="candidates.length" class="pe-rows box">
              <li v-for="o in candidates" :key="o.id">
                <span class="pe-main"><span class="pe-title">{{ o.name }} さん</span><span class="pe-sub num">{{ num(o.project_ids.length) }} イベント · 使った {{ num(o.total_pt_spent) }}pt</span></span>
                <button class="btn" type="button" :aria-label="`${o.name} さんをまとめる`" @click="merge(o)">まとめる</button>
              </li>
            </ul>
            <p v-else class="small muted">当てはまる参加者はいません。</p>
          </div>
        </div>
      </section>

      <section v-if="!p.is_archived" class="card" aria-labelledby="mx-h">
        <div class="card-h"><h2 id="mx-h">参加者をアーカイブ</h2></div>
        <div class="card-b pe-act">
          <p class="grow small muted">アーカイブすると、名前で探しても出なくなります。各イベントの受け取りリンクと記録はそのまま残ります。</p>
          <button class="btn danger" type="button" @click="archive"><Icon name="archive" size="sm" />{{ p.name }} さんをアーカイブ</button>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.up { margin-bottom: var(--space-1); text-decoration: none; color: var(--color-muted-foreground); font-size: var(--text-sm); }
.sk-a { height: 120px; }
.sk-b { height: 240px; }
.w60 { width: 60%; }
.tabs { margin-bottom: var(--space-4); }
.free-note { align-items: center; flex-wrap: wrap; }
.free-note .grow { flex: 1 1 200px; }
.cp { margin-right: var(--space-2); }
.end { align-items: flex-end; }
.box { border: 1px solid var(--color-border); border-radius: var(--radius-md); }
</style>
