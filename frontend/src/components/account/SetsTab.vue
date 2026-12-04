<script setup lang="ts">
// ガチャ一覧（docs/design/mock の viewGachas、2026-11-28）: 上に検索・並べ替え・状態の札、下にガチャのカード。
// 道具は 1 個目のガチャから同じ形で出す（数で出し分けない）。PC もスマホも同じカード
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '../Icon.vue'
import Rarity from '../Rarity.vue'
import CreateSheet from './CreateSheet.vue'
import ImportSheet from './ImportSheet.vue'
import { api, type GachaSet, type PrizeTag } from '../../api/index.ts'
import { dragTo, fullOrder, moveTo, sortSets, type SetSort } from '../../domain/setOrder.ts'
import { toast } from '../../toast.ts'
import { byRank, errText, modeLabel, num, statusLabel } from './util.ts'

const props = defineProps<{ pid: number }>()
const sets = ref<GachaSet[] | null>(null)
const tags = ref<PrizeTag[]>([])
const q = ref('')
type St = '' | GachaSet['status']
const st = ref<St>('')
const mode = ref<'' | GachaSet['draw_mode']>('')
// 既定は手動（配信者が決めた順 = サーバーの順。回す画面・公開ページも同じ順、#356）
const sort = ref<SetSort>('own')
const SORTS: { k: SetSort; label: string }[] = [{ k: 'own', label: '手動' }, { k: 'last', label: '最近実行した順' }, { k: 'new', label: '作成順' }, { k: 'name', label: '名前順' }]
const STS: { k: St; label: string }[] = [{ k: '', label: 'すべて' }, { k: 'active', label: '有効' }, { k: 'draft', label: '下書き' }, { k: 'distributed', label: '終了' }]
const count = (x: St) => (sets.value ?? []).filter((s) => !x || s.status === x).length
const rolls = computed(() => (sets.value ?? []).reduce((a, s) => a + s.roll_count, 0))
const hit = (s: GachaSet) => (!q.value.trim() || s.name.toLowerCase().includes(q.value.trim().toLowerCase())) && (!mode.value || s.draw_mode === mode.value)
// 並べ替える: 動かしている途中の順（終了したガチャは含めない）。null は並べ替えていない
const draft = ref<GachaSet[] | null>(null)
const base = computed(() => (draft.value ? [...draft.value, ...(sets.value ?? []).filter((s) => s.status === 'distributed')] : sets.value ?? []))
// 「すべて」は終了したガチャを下の畳んだ所へ。状態の札で選んだ時はその状態だけ
const shown = computed(() => sortSets(base.value.filter((s) => hit(s) && (st.value ? s.status === st.value : s.status !== 'distributed')), sort.value))
const ended = computed(() => (st.value ? [] : sortSets(base.value.filter((s) => s.status === 'distributed' && hit(s)), sort.value)))
const narrowed = computed(() => !!q.value.trim() || !!st.value || !!mode.value)
// 動かせるのは検索・絞り込みが無い時だけ（並べ替えの間、並びは手動に固定。見えている順 = draft の順）
const movable = computed(() => !!draft.value && !narrowed.value)
// 押したボタンは消えるので、フォーカスを検索の欄へ
const qEl = ref<HTMLInputElement>()
function clear() { q.value = ''; st.value = ''; mode.value = ''; qEl.value?.focus() }
const ordBtn = ref<HTMLButtonElement>()
function toggleOrd() {
  if (draft.value) return endOrd()
  q.value = ''; st.value = ''; mode.value = ''; sort.value = 'own'
  draft.value = (sets.value ?? []).filter((s) => s.status !== 'distributed')
}
// 並べ替えを終える。保存・キャンセルのボタンは消えるのでフォーカスを「並べ替える」へ。
// 一覧も読み直す: 別の画面でガチャが増えると古い一覧の並びは保存で 422 になり続けるため
async function endOrd() { draft.value = null; ordBtn.value?.focus(); await load() }
async function move(i: number, to: number) {
  const id = draft.value![i].id
  draft.value = moveTo(draft.value!, i, to)
  // 押したボタンに戻す。端に着いて押せなくなったら反対のボタンへ
  await nextTick()
  const [a, b] = to < i ? ['u', 'd'] : ['d', 'u']
  const el = document.getElementById(`mv-${id}-${a}`) as HTMLButtonElement | null
  ;(el && !el.disabled ? el : document.getElementById(`mv-${id}-${b}`))?.focus()
  toast(`${num(to + 1)} 番目にしました`)
}
// 取っ手を指・マウスでつかんで動かす。キーボードは上へ・下へ
// shortcut: 画面の端での自動スクロールは無い。長い一覧は上へ・下へで動かす
const dragId = ref<number | null>(null)
let dragFrom = -1
const at = () => draft.value!.findIndex((s) => s.id === dragId.value)
// 動かすとカードの要素が付け直されて pointer capture が外れるので、動きは window で受ける
function grab(e: PointerEvent, id: number) {
  if (!movable.value) return
  e.preventDefault()
  dragId.value = id; dragFrom = at()
  addEventListener('pointermove', drag); addEventListener('pointerup', drop); addEventListener('pointercancel', drop)
}
function drag(e: PointerEvent) {
  if (dragId.value == null || !draft.value) return
  const li = document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>('[data-ord]')
  if (!li) return
  const from = at(), r = li.getBoundingClientRect()
  const to = dragTo(from, Number(li.dataset.ord), e.clientY, r.top, r.height)
  if (to !== from) draft.value = moveTo(draft.value, from, to)
}
function drop() {
  removeEventListener('pointermove', drag); removeEventListener('pointerup', drop); removeEventListener('pointercancel', drop)
  const to = draft.value && dragId.value != null ? at() : -1
  dragId.value = null
  if (to >= 0 && to !== dragFrom) toast(`${num(to + 1)} 番目にしました`)
}
onBeforeUnmount(drop)
const saving = ref(false)
async function saveOrd() {
  saving.value = true
  try {
    await api.reorderSets(props.pid, fullOrder(draft.value!.map((s) => s.id), (sets.value ?? []).map((s) => s.id)))
    // 先に読み直す（draft も消える）。先に draft を消すと、届くまで古い順が見える
    toast('並びを保存しました'); await load(); ordBtn.value?.focus()
  } catch (e) { toast(errText(e, '並びを保存できませんでした')) } finally { saving.value = false }
}

// 景品の中身: 当たりを等級の高い順に 6 個まで
const rank = computed(() => new Map(byRank(tags.value).map((t, i) => [t.id, i])))
const tagOf = computed(() => new Map(tags.value.map((t) => [t.id, t])))
const SHOW = 6
const wins = (s: GachaSet) => s.prizes.filter((p) => !p.is_lose)
const topPrizes = (s: GachaSet) => [...wins(s)].sort((a, b) => (rank.value.get(a.tag_id ?? -1) ?? 1e9) - (rank.value.get(b.tag_id ?? -1) ?? 1e9)).slice(0, SHOW)

// 読み直すと並べ替えの途中は捨てる（保存した後・取り込んだ後）
async function load() {
  try { [sets.value, tags.value] = await Promise.all([api.listSets(props.pid), api.listTags(props.pid)]); draft.value = null } catch (e) { sets.value ??= []; toast(errText(e, 'ガチャを読めませんでした')) }
}
onMounted(load)
// 作るシート（新しく作る／プリセット／コピーする）と、既存のガチャを取り込むシート
const sheet = ref<InstanceType<typeof CreateSheet>>()
const imp = ref<InstanceType<typeof ImportSheet>>()
// 取り込んだ後は上の帯の取り込むボタンへ（空の時のボタンは読み直すと消える）
const impBtn = ref<HTMLButtonElement>()
async function imported() { await load(); await nextTick(); impBtn.value?.focus() }
</script>

<template>
  <section class="section g-list" aria-labelledby="sets-h">
    <h2 id="sets-h" class="sr-only">ガチャ</h2>
    <Teleport v-if="sets" defer to="#bar-acts">
      <button ref="impBtn" class="btn g-copy" type="button" aria-label="既存のガチャを取り込む" @click="imp?.open()"><Icon name="download" size="sm" /><span class="g-copy-t">既存のガチャを取り込む</span></button>
      <button class="btn primary" type="button" @click="sheet?.open()"><Icon name="plus" size="sm" />新しいガチャ</button>
    </Teleport>
    <Teleport defer to="#ph-t"><p class="ph-lead">景品と排出率をガチャごとに設定します。<span v-if="sets?.length" class="num">{{ num(sets.length) }} 個 · 有効 {{ num(count('active')) }} · 累計 {{ num(rolls) }} 回</span></p></Teleport>

    <ul v-if="sets == null" class="g-cards" aria-busy="true" aria-label="読み込み中"><li v-for="i in 2" :key="i" class="card gcard"><span class="sk" /></li></ul>
    <div v-else-if="!sets.length" class="card empty">
      <Icon name="gift" /><p class="g-empty-t">ガチャがまだありません</p>
      <p class="small muted">「新しいガチャ」から作成するか、単体のガチャや他のイベントのガチャを取り込みます。</p>
      <button class="btn" type="button" @click="imp?.open()"><Icon name="download" size="sm" />既存のガチャを取り込む</button>
    </div>
    <template v-else>
      <section class="card toolbar g-tools" aria-label="ガチャを検索・並べ替える">
        <label class="field">検索<input ref="qEl" v-model="q" type="search" autocomplete="off" placeholder="ガチャ名" /></label>
        <label class="field g-sel">並べ替え<select v-model="sort" :disabled="!!draft"><option v-for="x in SORTS" :key="x.k" :value="x.k">{{ x.label }}</option></select></label>
        <label class="field g-sel">引き方<select v-model="mode"><option value="">すべて</option><option value="repeatable">重複あり</option><option value="exhaustible_target">1 人ごとに引切</option><option value="exhaustible_set">全体で引切</option></select></label>
        <div class="chips" role="group" aria-label="状態">
          <button v-for="x in STS" :key="x.k" class="fchip" type="button" :aria-pressed="st === x.k" @click="st = x.k">{{ x.label }}<span class="num">{{ num(count(x.k)) }}</span></button>
        </div>
        <div class="g-ordbar">
          <button ref="ordBtn" class="fchip" type="button" :aria-pressed="!!draft" @click="toggleOrd"><Icon name="grip" size="sm" />並べ替える</button>
          <template v-if="draft">
            <button class="btn primary" type="button" :disabled="saving" @click="saveOrd">保存する</button>
            <button class="btn" type="button" @click="endOrd">キャンセル</button>
            <button v-if="!movable && shown.length" class="btn" type="button" @click="clear">絞り込みを外す</button>
          </template>
        </div>
      </section>

      <ul v-if="shown.length" class="g-cards">
        <li v-for="(s, i) in shown" :key="s.id" class="card gcard" :class="{ drag: dragId === s.id }" :data-ord="i">
          <div class="gc">
            <div v-if="draft" class="g-ordc">
              <span class="g-grip" :class="{ off: !movable }" aria-hidden="true" @pointerdown="grab($event, s.id)"><Icon name="grip" /></span>
              <span class="num small muted g-no">{{ num(i + 1) }}</span>
              <button :id="`mv-${s.id}-u`" class="btn icon quiet" type="button" :aria-label="`「${s.name}」を上へ`" :disabled="!movable || i === 0" @click="move(i, i - 1)"><Icon name="arrowUp" /></button>
              <button :id="`mv-${s.id}-d`" class="btn icon quiet" type="button" :aria-label="`「${s.name}」を下へ`" :disabled="!movable || i === shown.length - 1" @click="move(i, i + 1)"><Icon name="arrowDown" /></button>
            </div>
            <div class="gc-main">
              <div class="gc-top">
                <RouterLink class="gc-name" :to="`/p/${pid}/g/${s.id}`" :title="s.name">{{ s.name }}</RouterLink>
                <span class="gtag" :class="{ ok: s.status === 'active' }">{{ statusLabel(s.status) }}</span>
              </div>
              <ul v-if="wins(s).length" class="gc-prizes" aria-label="景品">
                <li v-for="p in topPrizes(s)" :key="p.id"><Rarity box :name="tagOf.get(p.tag_id ?? -1)?.name" :color="tagOf.get(p.tag_id ?? -1)?.color" /><span class="gc-pn">{{ p.name }}</span></li>
                <li v-if="wins(s).length > SHOW" class="gc-more num">他 {{ num(wins(s).length - SHOW) }} 件</li>
              </ul>
              <p v-else class="small muted">景品がまだありません</p>
            </div>
            <dl class="gc-stats">
              <div><dt>景品</dt><dd><strong class="num">{{ num(wins(s).length) }}</strong><span class="gc-u">件</span></dd></div>
              <div><dt>1 回</dt><dd><template v-if="s.pt_per_roll != null"><strong class="num">{{ num(s.pt_per_roll) }}</strong><span class="gc-u">pt</span></template><strong v-else class="gc-none">未設定</strong><span v-if="s.bundles[0]" class="gc-sub num">{{ s.bundles[0].rolls }}連 {{ num(s.bundles[0].pt) }}pt</span></dd></div>
              <div><dt>抽選</dt><dd><strong class="num">{{ num(s.roll_count) }}</strong><span class="gc-u">回</span><span v-if="s.duplicate_count > 0" class="gc-sub num">被り {{ num(s.duplicate_count) }}</span></dd></div>
              <div><dt>引き方</dt><dd><strong class="gc-mode">{{ modeLabel(s.draw_mode) }}</strong></dd></div>
            </dl>
            <RouterLink v-if="!draft && s.prizes.length && s.status !== 'distributed'" class="btn gc-run" :to="`/p/${pid}/g/${s.id}/run`" :aria-label="`${s.name} を実行`"><Icon name="play" size="sm" />実行</RouterLink>
          </div>
        </li>
      </ul>
      <div v-else class="card empty">
        <Icon name="search" /><p class="g-empty-t">{{ q.trim() ? `「${q.trim()}」に合うガチャはありません` : 'この絞り込みに合うガチャはありません' }}</p>
        <button v-if="narrowed" class="btn" type="button" @click="clear">絞り込みを外す</button>
      </div>

      <details v-if="ended.length" class="card g-ended">
        <summary><Icon name="chevron" size="sm" class="chev" /><span class="grow">終了したガチャ</span><span class="small muted num">{{ num(ended.length) }} 個</span></summary>
        <ul class="g-rows">
          <li v-for="s in ended" :key="s.id"><RouterLink class="g-row" :to="`/p/${pid}/g/${s.id}`"><span class="g-row-t">{{ s.name }}</span><span class="small muted num">景品 {{ num(wins(s).length) }} 件 · 抽選 {{ num(s.roll_count) }} 回<template v-if="s.duplicate_count > 0"> · 被り {{ num(s.duplicate_count) }}</template></span></RouterLink></li>
        </ul>
      </details>
    </template>
    <CreateSheet ref="sheet" :pid="pid" />
    <ImportSheet ref="imp" :pid="pid" @done="imported" />
  </section>
</template>

<style scoped>
.g-list { gap: var(--space-4); padding-top: 0; }
.sk { display: block; height: 96px; margin: var(--space-4); }
.g-empty-t { font-weight: 600; }
.g-sel { flex: 0 1 200px !important; }
</style>
