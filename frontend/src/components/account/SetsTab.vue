<script setup lang="ts">
import SortTh from '../SortTh.vue'
import { sortBy } from '../../domain/sort.ts'
import { computed, onMounted, ref } from 'vue'
import { useWide } from '../../composables/wide.ts'
import { useRouter } from 'vue-router'
import Icon from '../Icon.vue'
import { api, type GachaSet } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText, modeLabel, num, price, statusLabel } from './util.ts'

const props = defineProps<{ pid: number }>()
const router = useRouter()
const sets = ref<GachaSet[] | null>(null)
const busy = ref(false)
const wide = useWide()
const q = ref('')
const st = ref<'' | GachaSet['status']>('')
const mode = ref<'' | GachaSet['draw_mode']>('')
const live = computed(() => (sets.value ?? []).filter((s) => s.status !== 'distributed'))
const ended = computed(() => (sets.value ?? []).filter((s) => s.status === 'distributed'))
const sort = ref('created_at:desc') // 表の見出しで並べ替え（D15）
const ORDER = { active: 0, draft: 1, distributed: 2 } as const
const filtered = computed(() => (st.value === 'distributed' ? ended.value : live.value).filter((s) => (!q.value.trim() || s.name.toLowerCase().includes(q.value.trim().toLowerCase())) && (!st.value || s.status === st.value) && (!mode.value || s.draw_mode === mode.value)))
const shown = computed(() => sortBy(filtered.value, sort.value, (s, k) => (k === 'name' ? s.name : k === 'status' ? ORDER[s.status] : k === 'mode' ? s.draw_mode : k === 'prizes' ? s.prizes.length : k === 'pt' ? s.pt_per_roll : k === 'rolls' ? s.roll_count : s.created_at)))
const count = (x: GachaSet['status']) => (sets.value ?? []).filter((s) => s.status === x).length
const rolls = computed(() => (sets.value ?? []).reduce((a, s) => a + s.roll_count, 0))

onMounted(async () => {
  try { sets.value = await api.listSets(props.pid) } catch (e) { sets.value = []; toast(errText(e, 'ガチャを読めませんでした')) }
})
async function create() {
  busy.value = true
  try { const s = await api.createSet(props.pid, { name: '新しいガチャ' }); router.push(`/p/${props.pid}/g/${s.id}`) } catch (e) { toast(errText(e, '作れませんでした')) } finally { busy.value = false }
}
</script>

<template>
  <section class="section" aria-labelledby="sets-h">
    <h2 id="sets-h" class="sr-only">ガチャ</h2>
    <div v-if="wide && sets?.length" class="tools sets-tools">
      <label class="field q">ガチャを探す<input v-model="q" type="search" autocomplete="off" /></label>
      <div class="row sorts">
        <label class="field">状態<select v-model="st"><option value="">全部</option><option value="active">有効</option><option value="draft">下書き</option><option value="distributed">終了</option></select></label>
        <label class="field">引き方<select v-model="mode"><option value="">全部</option><option value="repeatable">重複あり</option><option value="exhaustible_target">引切（1 人ごと）</option><option value="exhaustible_set">引切（全体）</option></select></label>
      </div>
    </div>
    <ul v-if="sets == null" class="list" aria-busy="true" aria-label="読み込み中"><li v-for="i in 2" :key="i" class="item"><span class="sk" /></li></ul>
    <div v-else-if="wide && shown.length" class="tablewrap">
      <table class="tbl">
        <caption class="sr-only">ガチャ</caption>
        <thead><tr><SortTh v-model="sort" k="name" label="ガチャ" /><SortTh v-model="sort" k="status" label="状態" /><SortTh v-model="sort" k="mode" label="引き方" /><SortTh v-model="sort" k="prizes" label="景品" first="desc" right /><SortTh v-model="sort" k="pt" label="値段" first="desc" /><SortTh v-model="sort" k="rolls" label="回数" first="desc" right /><th scope="col"><span class="sr-only">操作</span></th></tr></thead>
        <tbody>
          <tr v-for="s in shown" :key="s.id">
            <td class="nm"><RouterLink :to="`/p/${pid}/g/${s.id}`">{{ s.name }}</RouterLink></td>
            <td><span class="badge" :class="{ accent: s.status === 'active' }">{{ statusLabel(s.status) }}</span></td>
            <td>{{ modeLabel(s.draw_mode) }}</td>
            <td class="r num">{{ num(s.prizes.length) }}</td>
            <td class="num">{{ price(s) }}</td>
            <td class="r num">{{ num(s.roll_count) }}</td>
            <td class="r"><RouterLink class="btn quiet" :to="`/p/${pid}/g/${s.id}/run`" :aria-label="`${s.name} を回す`"><Icon name="play" size="sm" />回す</RouterLink></td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-else-if="wide && (live.length || st)" class="small muted">見つかりません</p>
    <ul v-else-if="!wide && live.length" class="list">
      <li v-for="s in live" :key="s.id" class="gacha">
        <RouterLink class="item grow" :to="`/p/${pid}/g/${s.id}`">
          <span class="grow">
            <span class="title">{{ s.name }}</span>
            <span class="sub num">{{ price(s) }} · 景品 {{ s.prizes.length }}<template v-if="s.roll_count"> · {{ num(s.roll_count) }}回</template></span>
          </span>
        </RouterLink>
        <RouterLink class="btn primary run" :to="`/p/${pid}/g/${s.id}/run`" :aria-label="`${s.name} を回す`"><Icon name="play" size="sm" />回す</RouterLink>
      </li>
    </ul>
    <div v-else class="empty"><Icon name="box" /><p>{{ sets.length ? '回せるガチャがありません' : 'ガチャがありません' }}</p></div>
    <button v-if="sets" class="btn block" :class="{ primary: !sets.length }" type="button" :disabled="busy" @click="create"><Icon name="plus" size="sm" />新しく作る</button>
    <details v-if="ended.length && st !== 'distributed'" class="fold ended">
      <summary>終えたガチャ<span class="val num">{{ ended.length }}</span></summary>
      <ul class="list body-list">
        <li v-for="s in ended" :key="s.id"><RouterLink class="item" :to="`/p/${pid}/g/${s.id}`"><span class="grow"><span class="title">{{ s.name }}</span><span class="sub num">景品 {{ s.prizes.length }}<template v-if="s.roll_count"> · {{ num(s.roll_count) }}回</template></span></span></RouterLink></li>
      </ul>
    </details>
    <footer v-if="wide && sets?.length" class="statusbar num" aria-label="ガチャの状態">
      <span>有効 {{ count('active') }}</span><span>下書き {{ count('draft') }}</span><span>終了 {{ count('distributed') }}</span><span>全部で {{ num(rolls) }} 回</span>
    </footer>
  </section>
</template>

<style scoped>
.ended { border-radius: var(--radius-lg); margin-top: var(--space-2); }
.body-list { border-radius: 0; border-left: 0; border-right: 0; border-bottom: 0; }
.gacha { display: flex; align-items: center; gap: var(--space-2); padding-right: var(--space-3); }
.gacha .item { flex: 1; min-width: 0; }
.run { flex: none; padding: 0 var(--space-4); }
.sk { display: block; height: 16px; width: 60%; }
</style>
