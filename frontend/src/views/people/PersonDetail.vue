<script setup lang="ts">
// 参加者の詳細（D1・D2）。新しいデザインのモック（members.js の viewMember、2026-11-28）の形:
// 見出し（pt を記録・この人で実行）・数字の要約 4 枚・切り替え（イベントごと・抽選の記録・pt の動き・当たった景品）・受け取りリンク・Discord の送り先・アーカイブ。
// モックに無い「名前の変更と統合」は畳んだカードに置く。削除の API は無いので、モックの「削除」の所はアーカイブ
import { computed, ref, watch } from 'vue'
import { useHorizontalScroll } from '../../composables/horizontalScroll.ts'
import { useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import Rarity from '../../components/Rarity.vue'
import LoadError from '../../components/account/LoadError.vue'
import DrawLog from '../../components/account/DrawLog.vue'
import PtLog from './PtLog.vue'
import { api, type DrawSummary, type Person, type PersonDetail } from '../../api/index.ts'
import { allPages, prizeTally } from '../../domain/historyDraws.ts'
import { nameKey, searchNames } from '../../domain/names.ts'
import { pickFallbackProjectId } from '../../domain/runHandoff.ts'
import { dateText, errText, num } from '../../components/account/util.ts'
import { copyText, toast } from '../../toast.ts'
import { openPreview } from '../../composables/adsHint.ts'

const props = defineProps<{ lid: number }>()
const router = useRouter()
const p = ref<PersonDetail | null>(null)
const loadErr = ref<unknown>(null)
const newName = ref('')
const error = ref('')
const others = ref<Person[]>([])
const mq = ref('')
const merging = ref(false)
const rotating = ref(false)
type Tab = 'events' | 'draws' | 'pt' | 'prize'
const tab = ref<Tab>('events')
const ptCount = ref<number | null>(null)
const ptLog = ref<InstanceType<typeof PtLog>>()
const personTabs = useHorizontalScroll<HTMLElement>(computed(() => tab.value))

// 要約の「抽選した回数」と「最後に抽選した日」: 取り消していない抽選だけ（全部のイベントの履歴をこの人で絞る）。「この人で実行」は最後に抽選したイベントへ
const live = ref<{ summary: DrawSummary; last: string | null; lastPid: number | null } | null>(null)
async function loadLive() {
  try { const r = await api.allHistoryDraws({ listener_id: props.lid, state: 'live', page_size: 1 }); live.value = { summary: r.summary, last: r.items[0]?.at ?? null, lastPid: r.items[0]?.project_id ?? null } } catch { live.value = null }
}
async function load() {
  try { p.value = await api.getPerson(props.lid); newName.value = p.value.name } catch (e) { loadErr.value = e }
}
// 当たった景品: 開いた時に、取り消しとハズレを除いた抽選を全部読んで数える
const prizes = ref<ReturnType<typeof prizeTally> | null>(null)
const prizeErr = ref('')
async function loadPrizes() {
  prizeErr.value = ''
  try { prizes.value = prizeTally(await allPages((page) => api.allHistoryDraws({ listener_id: props.lid, state: 'live', exclude_lose: true, page, page_size: 100 }))) } catch (e) { prizes.value = []; prizeErr.value = errText(e, '当たった景品を読めませんでした') }
}
watch(tab, (t) => { if (t === 'prize' && !prizes.value) void loadPrizes() })
watch(() => props.lid, () => {
  p.value = null; loadErr.value = null; merging.value = false; live.value = null; ptCount.value = null; prizes.value = null; tab.value = 'events'
  void load(); void loadLive()
}, { immediate: true })
function drawsChanged() { void load(); void loadLive(); prizes.value = null }

const active = computed(() => p.value?.participations.filter((x) => !x.is_archived) ?? [])
const stopped = computed(() => p.value?.participations.filter((x) => x.is_archived) ?? [])
const prizeCount = computed(() => active.value.reduce((a, x) => a + x.prize_count, 0))
const link = computed(() => p.value?.share_url ?? p.value?.dl_url ?? null)
const events = computed(() => [...new Map((p.value?.participations ?? []).map((x) => [x.project_id, x.project_name])).entries()].map(([id, name]) => ({ id, name })))
const links = computed(() => new Map((p.value?.participations ?? []).map((x) => [x.target_id, x.is_archived ? null : x.share_url ?? x.dl_url])))
const prizeGroups = computed(() => {
  const out: { tag: string; color: string | null; n: number; rows: NonNullable<typeof prizes.value> }[] = []
  for (const e of prizes.value ?? []) { const t = e.tag?.name ?? '等級なし'; const g = out[out.length - 1]; if (g?.tag === t) { g.rows.push(e); g.n += e.n } else out.push({ tag: t, color: e.tag?.color ?? null, n: e.n, rows: [e] }) }
  return out
})
const prizeTotal = computed(() => (prizes.value ?? []).reduce((a, e) => a + e.n, 0))
async function copy(url: string | null | undefined, what: string) { toast(url && (await copyText(url)) ? `${what}をコピーしました` : 'コピーできませんでした') }
async function recordPt() { tab.value = 'pt'; await ptLog.value?.focus() }
async function run() {
  let pid: number | null = live.value?.lastPid ?? active.value[0]?.project_id ?? null
  if (pid == null) {
    try {
      const last = Number(localStorage.getItem('gacha3-last-project'))
      pid = pickFallbackProjectId(await api.myProjects(), Number.isSafeInteger(last) && last > 0 ? last : null)
    } catch (e) {
      toast(errText(e, 'イベントを読み込めませんでした'))
      return
    }
  }
  if (pid == null) { toast('開催中のイベントがありません。先にイベントを作成してください'); return }
  void router.push({ path: `/p/${pid}/run`, query: { listener: String(props.lid) } })
}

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
  try { await api.mergePeople(p.value.id, o.id); merging.value = false; others.value = []; drawsChanged(); toast(`${o.name} さんをまとめました`) } catch (e) { toast(errText(e, 'まとめられませんでした')) }
}
async function archive() {
  if (!p.value || !confirm(`「${p.value.name}」をアーカイブします。名前で探しても出なくなり、人ごとの受け取りリンクも使えなくなります。各イベントのリンクはそのままです`)) return
  try { await api.archivePerson(p.value.id); toast('アーカイブしました'); router.replace('/listeners') } catch (e) { error.value = errText(e, 'アーカイブできませんでした') }
}
async function restore() {
  if (!p.value) return
  try { await api.restorePerson(p.value.id); await load(); toast('戻しました。受け取りリンクも使えるようになりました') } catch (e) { error.value = errText(e, '戻せませんでした') }
}
async function rotateLink() {
  if (!p.value || rotating.value) return
  if (!confirm(`「${p.value.name}」さんの受け取りリンクを作り直します。前のリンクと短いリンクは使えなくなります`)) return
  rotating.value = true
  try { await api.rotatePersonToken(p.value.id); await load(); toast('受け取りリンクを作り直しました。前のリンクは使えなくなりました') } catch (e) { toast(errText(e, '作り直せませんでした')) } finally { rotating.value = false }
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish pe-up" to="/listeners"><Icon name="back" size="sm" />参加者</RouterLink>
        <h1>{{ p ? `${p.name} さん` : '参加者' }}</h1>
        <p class="ph-lead small">すべてのイベントで共通の参加者です。この人の記録はすべてここにあります。</p>
      </div>
      <div v-if="p" class="ph-acts">
        <button class="btn" type="button" :disabled="p.is_archived" @click="recordPt"><Icon name="plus" size="sm" />pt を記録</button>
        <button class="btn primary" type="button" :disabled="p.is_archived" @click="run"><Icon name="play" size="sm" />この人で実行</button>
      </div>
    </header>
    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!p" class="pe-stack" aria-busy="true" aria-label="読み込み中"><span class="pe-sk pe-sk-a" /><span class="pe-sk pe-sk-b" /></div>
    <div v-else class="pe-stack">
      <p v-if="p.is_archived" class="free-note pe-note"><Icon name="archive" size="sm" /><span class="grow">アーカイブした参加者です。名前で探しても出ません。記録は変更できません。</span><button class="btn quiet" type="button" @click="restore">元に戻す</button></p>

      <section class="pe-stats" aria-label="数字の要約、すべてのイベント">
        <div class="card pe-stat"><span class="pe-stat-l">残り pt</span><span class="pe-stat-n">{{ num(p.pt_balance) }}<small>pt</small></span><span class="pe-stat-sub">すべてのイベントで共通です</span></div>
        <div class="card pe-stat"><span class="pe-stat-l">抽選した回数</span><span class="pe-stat-n">{{ live ? num(live.summary.draw_count) : '—' }}<small>回</small></span>
          <span class="pe-stat-sub num">{{ live ? (live.last ? `最後に抽選した日 ${dateText(live.last)}` : 'まだ抽選していません') : '' }}</span></div>
        <div class="card pe-stat"><span class="pe-stat-l">使った pt</span><span class="pe-stat-n">{{ num(p.total_pt_spent) }}<small>pt</small></span></div>
        <div class="card pe-stat"><span class="pe-stat-l">受け取る景品</span><span class="pe-stat-n">{{ num(prizeCount) }}<small>件</small></span><span class="pe-stat-sub num">{{ num(active.length) }} イベントの合計</span></div>
      </section>

      <div>
        <div class="pe-tabs-scroll">
        <span class="nav-scroll-edge left" :class="{ on: personTabs.s.left }" aria-hidden="true" />
        <div :ref="personTabs.setEl" class="pe-tabs pe-kind" role="group" aria-label="この人の記録を切り替える">
          <button class="fchip" type="button" :aria-pressed="tab === 'events'" @click="tab = 'events'"><Icon name="box" size="sm" />イベントごと<span class="num">{{ num(p.participations.length) }}</span></button>
          <button class="fchip" type="button" :aria-pressed="tab === 'draws'" @click="tab = 'draws'"><Icon name="history" size="sm" />抽選の記録<span v-if="live" class="num">{{ num(live.summary.draw_count) }}</span></button>
          <button class="fchip" type="button" :aria-pressed="tab === 'pt'" @click="tab = 'pt'"><Icon name="list" size="sm" />pt の動き<span v-if="ptCount != null" class="num">{{ num(ptCount) }}</span></button>
          <button class="fchip" type="button" :aria-pressed="tab === 'prize'" @click="tab = 'prize'"><Icon name="gift" size="sm" />当たった景品<span v-if="prizes" class="num">{{ num(prizes.length) }}</span></button>
        </div>
        <span class="nav-scroll-edge right" :class="{ on: personTabs.s.right }" aria-hidden="true" />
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
              <button v-if="!x.is_archived" class="btn icon quiet pe-cp" type="button" :aria-label="`${x.project_name} の受け取りリンクをコピー`" @click="copy(x.share_url ?? x.dl_url, '受け取りリンク')"><Icon name="link" /></button>
            </li>
          </ul>
          <div v-else class="pe-empty"><Icon name="box" /><p class="small muted">まだどのイベントにも参加していません。ガチャ実行画面でこの人を選ぶと、そのイベントの参加者になります。</p></div>
        </section>

        <DrawLog v-if="tab === 'draws'" scope="person" :lid="p.id" :name="p.name" :events="events" :links="links" @changed="drawsChanged" />

        <div v-show="tab === 'pt'"><PtLog ref="ptLog" :lid="p.id" :balance="p.pt_balance" :disabled="p.is_archived" @changed="load" @count="ptCount = $event" /></div>

        <section v-if="tab === 'prize'" class="card" aria-label="当たった景品" :aria-busy="prizes == null">
          <div class="card-h"><p class="small muted num grow">{{ prizes ? `${num(prizes.length)} 種類 · ${num(prizeTotal)} 件` : '' }}</p>
            <a v-if="link" class="btn" :href="link" target="_blank" rel="noopener" @click="openPreview(p.dl_url)"><Icon name="eye" size="sm" />受け取りページを表示</a></div>
          <ul v-if="prizes == null" class="pe-rows" aria-hidden="true"><li v-for="i in 3" :key="i"><span class="pe-sk pe-w60" /></li></ul>
          <p v-else-if="prizeErr" class="card-b err" role="alert"><Icon name="alert" size="sm" />{{ prizeErr }}</p>
          <div v-else-if="!prizes.length" class="pe-empty"><Icon name="gift" /><p class="small muted">まだ当たった景品はありません。</p></div>
          <ul v-else class="pe-rows">
            <template v-for="g in prizeGroups" :key="g.tag">
              <li class="pe-grp"><span class="grow"><Rarity box :name="g.tag === '等級なし' ? null : g.tag" :color="g.color" /></span><span class="small muted num">{{ num(g.n) }} 件</span></li>
              <li v-for="e in g.rows" :key="e.key">
                <span class="pe-main"><span class="pe-title">{{ e.name }}</span><span class="pe-sub">{{ e.event }} · {{ e.gacha }}</span></span>
                <span class="pe-cnt num">×{{ num(e.n) }}</span>
              </li>
            </template>
          </ul>
        </section>
      </div>

      <section class="card" aria-labelledby="lk-h">
        <div class="card-h"><h2 id="lk-h">受け取りリンク</h2><span class="pe-tag" :class="link ? 'ok' : 'bad'">{{ link ? '使える' : '使えない' }}</span></div>
        <div class="card-b pe-stack-md">
          <template v-if="link">
            <p class="small pe-url">{{ link }}</p>
            <div class="pe-act">
              <button class="btn primary" type="button" @click="copy(link, '受け取りリンク')"><Icon name="link" size="sm" />リンクをコピー</button>
              <a class="btn" :href="link" target="_blank" rel="noopener" @click="openPreview(p.dl_url)"><Icon name="eye" size="sm" />参加者向けの表示を確認</a>
            </div>
            <p class="hint">リンクは 1 人に 1 つで、すべてのイベントの景品がまとめて並びます。期限はありません。イベントごとのリンクは「イベントごと」の行からコピーできます。</p>
            <div class="pe-act">
              <button class="btn" type="button" :disabled="rotating" @click="rotateLink"><Icon name="refresh" size="sm" />{{ rotating ? '作り直しています…' : 'リンクを作り直す' }}</button>
              <p class="grow small muted">間違った人に送ったときなどに前のリンクを使えなくします。短いリンクも新しくなります。</p>
            </div>
          </template>
          <p v-else class="small muted">アーカイブした参加者の受け取りリンクは使えません。元に戻すと再び使えるようになります。</p>
        </div>
      </section>

      <section class="card" aria-labelledby="md-h">
        <div class="card-h"><h2 id="md-h">Discord の送り先</h2><span class="pe-tag" :class="{ ok: p.discord_channel_id }">{{ p.discord_channel_id ? '自動で送る' : '未設定' }}</span></div>
        <div class="card-b pe-act">
          <p class="grow small" :class="{ muted: !p.discord_channel_id }">{{ p.discord_channel_id ? '抽選のたびに、この人のチャンネルへ結果と受け取りリンクを送ります。' : 'Discord 連携をすると、抽選のたびに結果と受け取りリンクを自動で送れます。' }}</p>
          <RouterLink class="btn" to="/discord"><Icon name="mail" size="sm" />{{ p.discord_channel_id ? 'Discord の設定へ' : 'Discord 連携へ' }}</RouterLink>
        </div>
      </section>

      <details class="card pe-fold">
        <summary class="card-h"><h2>名前の変更と統合</h2><Icon name="chevron" size="sm" class="pe-chev" /></summary>
        <div class="card-b pe-stack-md">
          <form class="pe-act pe-end" novalidate @submit.prevent="rename">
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
            <ul v-if="candidates.length" class="pe-rows pe-box">
              <li v-for="o in candidates" :key="o.id">
                <span class="pe-main"><span class="pe-title">{{ o.name }} さん</span><span class="pe-sub num">{{ num(o.project_ids.length) }} イベント · 使った {{ num(o.total_pt_spent) }}pt</span></span>
                <button class="btn" type="button" :aria-label="`${o.name} さんをまとめる`" @click="merge(o)">まとめる</button>
              </li>
            </ul>
            <p v-else class="small muted">当てはまる参加者はいません。</p>
          </div>
        </div>
      </details>

      <section v-if="!p.is_archived" class="card" aria-labelledby="mx-h">
        <div class="card-h"><h2 id="mx-h">参加者をアーカイブ</h2></div>
        <div class="card-b pe-act">
          <p class="grow small muted">アーカイブすると、すべてのイベントで名前で探しても出なくなり、人ごとの受け取りリンクも使えなくなります。各イベントのリンクと記録はそのまま残ります。</p>
          <button class="btn danger" type="button" @click="archive"><Icon name="archive" size="sm" />{{ p.name }} さんをアーカイブ</button>
        </div>
      </section>
    </div>
  </main>
</template>
