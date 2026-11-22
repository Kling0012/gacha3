<script setup lang="ts">
// レアリティ（タグ）の表: 色・名前・並び・消す・足す（設計案 6 章のレアリティのページ）。
import { computed, onMounted, ref } from 'vue'
import Icon from '../Icon.vue'
import { api, type PrizeTag } from '../../api/index.ts'
import { RARITY_PRESETS } from '../../domain/tags.ts'
import { byRank, errText } from './util.ts'

const props = defineProps<{ pid: number }>()
const tags = ref<PrizeTag[] | null>(null)
const sorted = computed(() => byRank(tags.value ?? []))
const presetLeft = computed(() => RARITY_PRESETS.filter((r) => !(tags.value ?? []).some((t) => t.name === r.name)))
const newRarity = ref('')
const customName = ref('')
const customColor = ref('#64748b')
const err = ref('')
const val = (e: Event) => (e.target as HTMLInputElement).value
async function load() { tags.value = await api.listTags(props.pid) }
onMounted(() => load().catch((e) => (err.value = errText(e, 'レアリティを読めませんでした'))))
async function call<T>(f: () => Promise<T>) {
  err.value = ''
  try { await f(); await load() } catch (e) { err.value = errText(e, 'レアリティを変えられませんでした') }
}
const topOrder = () => Math.max(-1, ...(tags.value ?? []).map((t) => t.sort_order)) + 1
function add() {
  const preset = RARITY_PRESETS.find((r) => r.name === newRarity.value)
  const name = preset ? preset.name : customName.value.trim()
  if (!name) { err.value = '名前を入れてください'; return }
  void call(async () => { await api.createTag(props.pid, { name, color: preset?.color ?? customColor.value, sort_order: topOrder() }); newRarity.value = ''; customName.value = '' })
}
function move(i: number, d: -1 | 1) {
  const a = sorted.value[i], b = sorted.value[i + d]
  if (!a || !b) return
  const [up, down] = d === -1 ? [a, b] : [b, a]
  const hi = Math.max(a.sort_order, b.sort_order), lo = Math.min(a.sort_order, b.sort_order)
  void call(() => Promise.all([api.updateTag(props.pid, up.id, { sort_order: hi === lo ? hi + 1 : hi }), api.updateTag(props.pid, down.id, { sort_order: lo })]))
}
function del(t: PrizeTag) {
  if (!confirm(`レアリティ「${t.name}」を消します。この等級の景品は等級なしになります`)) return
  void call(() => api.deleteTag(props.pid, t.id))
}
</script>

<template>
  <div class="stack">
    <ul v-if="tags == null" class="list" aria-busy="true" aria-label="読み込み中"><li class="item"><span class="sk" style="height: 20px; width: 50%" /></li></ul>
    <ul v-else-if="sorted.length" class="list">
      <li v-for="(t, i) in sorted" :key="t.id" class="tagrow">
        <input type="color" class="color" :value="t.color ?? '#64748b'" :aria-label="`${t.name} の色`" @change="call(() => api.updateTag(pid, t.id, { color: val($event) }))" />
        <input :value="t.name" class="inline grow" maxlength="20" :aria-label="`レアリティの名前（${t.name}）`" @change="val($event).trim() && call(() => api.updateTag(pid, t.id, { name: val($event).trim() }))" />
        <button class="btn icon quiet" type="button" :disabled="i === 0" :aria-label="`${t.name} を上へ`" @click="move(i, -1)"><Icon name="arrowUp" /></button>
        <button class="btn icon quiet" type="button" :disabled="i === sorted.length - 1" :aria-label="`${t.name} を下へ`" @click="move(i, 1)"><Icon name="arrowDown" /></button>
        <button class="btn icon quiet" type="button" :aria-label="`${t.name} を消す`" @click="del(t)"><Icon name="trash" /></button>
      </li>
    </ul>
    <div v-else class="empty"><Icon name="tag" /><p>レアリティがありません</p></div>
    <form class="stack" novalidate @submit.prevent="add">
      <label class="field">追加するレアリティ
        <select v-model="newRarity">
          <option v-for="r in presetLeft" :key="r.name" :value="r.name">{{ r.name }}</option>
          <option value="">自分で決める</option>
        </select>
      </label>
      <div v-if="!newRarity" class="row">
        <label class="field grow">名前<input v-model="customName" maxlength="20" autocomplete="off" /></label>
        <label class="field">色<input v-model="customColor" type="color" class="color" /></label>
      </div>
      <button class="btn start" type="submit"><Icon name="plus" size="sm" />レアリティを追加</button>
    </form>
    <p class="err" role="alert"><template v-if="err"><Icon name="alert" size="sm" />{{ err }}</template></p>
  </div>
</template>

<style scoped>
.tagrow { display: flex; align-items: center; gap: var(--space-1); padding: 4px 4px 4px 8px; }
.tagrow .grow { flex: 1; min-width: 0; }
.color { width: 44px; min-height: 44px; padding: 2px; flex: none; }
.start { justify-self: start; }
</style>
