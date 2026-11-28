<script setup lang="ts">
// ガチャ一覧（docs/design/mock の viewGachas、2026-11-28）: 上に検索・並べ替え・状態の札、下にガチャのカード。
// 道具は 1 個目のガチャから同じ形で出す（数で出し分けない）。PC もスマホも同じカード
import { computed, onMounted, ref } from 'vue'
import Icon from '../Icon.vue'
import Rarity from '../Rarity.vue'
import CreateSheet from './CreateSheet.vue'
import { api, type GachaSet, type PrizeTag } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { byRank, errText, modeLabel, num, statusLabel } from './util.ts'

const props = defineProps<{ pid: number }>()
const sets = ref<GachaSet[] | null>(null)
const tags = ref<PrizeTag[]>([])
const q = ref('')
type St = '' | GachaSet['status']
const st = ref<St>('')
const mode = ref<'' | GachaSet['draw_mode']>('')
const sort = ref<'new' | 'name' | 'rolls'>('new')
const STS: { k: St; label: string }[] = [{ k: '', label: 'すべて' }, { k: 'active', label: '有効' }, { k: 'draft', label: '下書き' }, { k: 'distributed', label: '終了' }]
const count = (x: St) => (sets.value ?? []).filter((s) => !x || s.status === x).length
const rolls = computed(() => (sets.value ?? []).reduce((a, s) => a + s.roll_count, 0))
const hit = (s: GachaSet) => (!q.value.trim() || s.name.toLowerCase().includes(q.value.trim().toLowerCase())) && (!mode.value || s.draw_mode === mode.value)
const sorter = (a: GachaSet, b: GachaSet) => (sort.value === 'name' ? a.name.localeCompare(b.name, 'ja') : sort.value === 'rolls' ? b.roll_count - a.roll_count : b.created_at.localeCompare(a.created_at))
// 「すべて」は終了したガチャを下の畳んだ所へ。状態の札で選んだ時はその状態だけ
const shown = computed(() => (sets.value ?? []).filter((s) => hit(s) && (st.value ? s.status === st.value : s.status !== 'distributed')).sort(sorter))
const ended = computed(() => (st.value ? [] : (sets.value ?? []).filter((s) => s.status === 'distributed' && hit(s)).sort(sorter)))
const narrowed = computed(() => !!q.value.trim() || !!st.value || !!mode.value)
function clear() { q.value = ''; st.value = ''; mode.value = '' }

// 景品の中身: 当たりを等級の高い順に 6 個まで
const rank = computed(() => new Map(byRank(tags.value).map((t, i) => [t.id, i])))
const tagOf = computed(() => new Map(tags.value.map((t) => [t.id, t])))
const SHOW = 6
const wins = (s: GachaSet) => s.prizes.filter((p) => !p.is_lose)
const topPrizes = (s: GachaSet) => [...wins(s)].sort((a, b) => (rank.value.get(a.tag_id ?? -1) ?? 1e9) - (rank.value.get(b.tag_id ?? -1) ?? 1e9)).slice(0, SHOW)

onMounted(async () => {
  try { [sets.value, tags.value] = await Promise.all([api.listSets(props.pid), api.listTags(props.pid)]) } catch (e) { sets.value = []; toast(errText(e, 'ガチャを読めませんでした')) }
})
// 作るシート（新しく作る／プリセット／コピーする）
const sheet = ref<InstanceType<typeof CreateSheet>>()
</script>

<template>
  <section class="section g-list" aria-labelledby="sets-h">
    <h2 id="sets-h" class="sr-only">ガチャ</h2>
    <Teleport v-if="sets" defer to="#bar-acts">
      <button class="btn g-copy" type="button" aria-label="既存のガチャをコピー" @click="sheet?.open('copy')"><Icon name="copy" size="sm" /><span class="g-copy-t">既存のガチャをコピー</span></button>
      <button class="btn primary" type="button" @click="sheet?.open()"><Icon name="plus" size="sm" />新しいガチャ</button>
    </Teleport>
    <p class="ph-lead">景品と排出率をガチャごとに設定します。<span v-if="sets?.length" class="num">{{ num(sets.length) }} 個 · 有効 {{ num(count('active')) }} · 累計 {{ num(rolls) }} 回</span></p>

    <ul v-if="sets == null" class="g-cards" aria-busy="true" aria-label="読み込み中"><li v-for="i in 2" :key="i" class="card gcard"><span class="sk" /></li></ul>
    <div v-else-if="!sets.length" class="card empty">
      <Icon name="gift" /><p class="g-empty-t">ガチャがまだありません</p>
      <p class="small muted">「新しいガチャ」から作成するか、他のイベントのガチャをコピーします。</p>
      <button class="btn" type="button" @click="sheet?.open('copy')"><Icon name="copy" size="sm" />既存のガチャをコピー</button>
    </div>
    <template v-else>
      <section class="card toolbar g-tools" aria-label="ガチャを検索・並べ替える">
        <label class="field">検索<input v-model="q" type="search" autocomplete="off" placeholder="ガチャ名" /></label>
        <label class="field g-sel">並べ替え<select v-model="sort"><option value="new">作成順</option><option value="name">名前順</option><option value="rolls">抽選回数の多い順</option></select></label>
        <label class="field g-sel">引き方<select v-model="mode"><option value="">すべて</option><option value="repeatable">重複あり</option><option value="exhaustible_target">1 人ごとに引切</option><option value="exhaustible_set">全体で引切</option></select></label>
        <div class="chips" role="group" aria-label="状態">
          <button v-for="x in STS" :key="x.k" class="fchip" type="button" :aria-pressed="st === x.k" @click="st = x.k">{{ x.label }}<span class="num">{{ num(count(x.k)) }}</span></button>
        </div>
      </section>

      <ul v-if="shown.length" class="g-cards">
        <li v-for="s in shown" :key="s.id" class="card gcard">
          <div class="gc">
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
              <div><dt>抽選</dt><dd><strong class="num">{{ num(s.roll_count) }}</strong><span class="gc-u">回</span></dd></div>
              <div><dt>引き方</dt><dd><strong class="gc-mode">{{ modeLabel(s.draw_mode) }}</strong></dd></div>
            </dl>
            <RouterLink v-if="s.prizes.length && s.status !== 'distributed'" class="btn gc-run" :to="`/p/${pid}/g/${s.id}/run`" :aria-label="`${s.name} を実行`"><Icon name="play" size="sm" />実行</RouterLink>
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
          <li v-for="s in ended" :key="s.id"><RouterLink class="g-row" :to="`/p/${pid}/g/${s.id}`"><span class="g-row-t">{{ s.name }}</span><span class="small muted num">景品 {{ num(wins(s).length) }} 件 · 抽選 {{ num(s.roll_count) }} 回</span></RouterLink></li>
        </ul>
      </details>
    </template>
    <CreateSheet ref="sheet" :pid="pid" />
  </section>
</template>

<style scoped>
.g-list { gap: var(--space-4); padding-top: 0; }
.g-list > .ph-lead { margin-top: calc(-1 * var(--space-2)); }
.sk { display: block; height: 96px; margin: var(--space-4); }
.g-empty-t { font-weight: 600; }
.g-sel { flex: 0 1 200px !important; }
</style>
