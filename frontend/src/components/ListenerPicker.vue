<script setup lang="ts">
// 参加者を選ぶ（2026-11-21 利用者決定、見た目は 2026-11-28 のモックの札）。名前を打つと全員からキーワードで探す（空白・全角半角・大文字小文字は無視）。
// 比べて同じ名前の人がいればその人を選ぶ。当たらなければ「参加者に追加」を押したときだけ作る（自動では作らない）。
import { computed, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { useFocusReturn } from '../composables/focusReturn.ts'
import { nameKey, sameName, searchNames } from '../domain/names.ts'
import { discordCandidates } from '../domain/discordNames.ts'

type Item = { id: string | number; name: string; sub?: string }
// names: 名前だけの候補（Discord のメンバー、A-2）。選ぶと名前が入るだけ。namesNote: 候補を出せない理由の 1 行
// groups: 名前を打つ前に出す札（今日抽選した人など）
const props = defineProps<{ items: Item[]; busy?: boolean; error?: string; hint?: string; names?: string[]; namesNote?: string; groups?: { label: string; items: Item[] }[] }>()
const query = defineModel<string>('query', { default: '' })
const selected = defineModel<string | number | null>('selected', { default: null })
const emit = defineEmits<{ create: [name: string] }>()
const MAX = 24

const current = computed(() => props.items.find((x) => x.id === selected.value) ?? null)
const exact = computed(() => sameName(props.items, query.value))
watch([query, () => props.items], () => {
  const k = nameKey(query.value)
  if (current.value && nameKey(current.value.name) === k) return
  selected.value = exact.value?.id ?? null
}, { immediate: true })
// 選ぶ前は当たった全員。選んだ後は、比べて同じ名前の別の人がいるときだけ（前からいる同名の人を選び分ける）
const matches = computed(() => {
  const hit = searchNames(props.items, query.value)
  return current.value ? hit.filter((x) => x.id !== current.value!.id && nameKey(x.name) === nameKey(current.value!.name)) : hit
})
// 名前を打つ前と、選んだ人の名前が入っているだけのときは、札の一覧を出す
const browsing = computed(() => !nameKey(query.value) || (!!current.value && !matches.value.length))
const shownGroups = computed(() => {
  const gs = (props.groups ?? []).filter((g) => g.items.length)
  const c = current.value
  return c && !gs.some((g) => g.items.some((x) => x.id === c.id)) ? [{ label: '選んでいる人', items: [c] }, ...gs] : gs
})
const rest = computed(() => props.items.length - new Set(shownGroups.value.flatMap((g) => g.items.map((x) => x.id))).size)
const canCreate = computed(() => !!nameKey(query.value) && !exact.value)
const named = computed(() => (current.value ? [] : discordCandidates(props.names ?? [], props.items, query.value)))
const searchEl = ref<HTMLInputElement>()
const matchesEl = ref<HTMLDivElement>()
const namedEl = ref<HTMLDivElement>()
const { restoreFocus } = useFocusReturn(searchEl)
function pick(x: Item) {
  const fromMatches = !browsing.value
  selected.value = x.id
  query.value = x.name
  if (fromMatches) void restoreFocus(matchesEl)
}
function pickDiscord(n: string) {
  query.value = n
  void restoreFocus(namedEl)
}
// Enter では引かない（#122）。当たりが 1 人ならその人を選ぶだけ
function onEnter() { if (!current.value && matches.value.length === 1) pick(matches.value[0]) }
</script>

<template>
  <div class="lpick">
    <label class="field">名前で検索・新規追加
      <input ref="searchEl" v-model="query" name="listener" type="search" autocomplete="off" maxlength="40" enterkeyhint="search"
        :aria-invalid="!!error" aria-describedby="lp-h lp-err" @keydown.enter.prevent="onEnter" />
    </label>
    <span id="lp-h" class="hint">Enter で、候補が 1 人ならその人を選びます。</span>
    <span v-if="hint" class="hint num lp-line">{{ hint }}</span>
    <span id="lp-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></span>

    <template v-if="browsing">
      <template v-for="g in shownGroups" :key="g.label">
        <p class="small muted lp-lbl">{{ g.label }}</p>
        <div class="pchips" role="group" :aria-label="g.label">
          <button v-for="x in g.items" :key="x.id" class="pchip" type="button" :aria-pressed="selected === x.id" @click="pick(x)"><Icon v-if="selected === x.id" name="check" size="sm" /><span class="pchip-t">{{ x.name }}</span></button>
        </div>
      </template>
      <p v-if="groups && items.length" class="small muted lp-lbl">{{ rest > 0 ? `他の ${rest} 人は、上の欄に名前を入力すると表示されます。全 ${items.length} 人です。` : `全 ${items.length} 人です。上の欄に名前を入力すると検索できます。` }}</p>
      <p v-else-if="groups" class="small muted lp-lbl">参加者がまだいません。名前を入力すると追加できます。</p>
    </template>
    <template v-else>
      <template v-if="matches.length">
        <p class="small muted lp-lbl">{{ current ? '同じ名前の参加者' : `${matches.length} 人が見つかりました` }}</p>
        <div ref="matchesEl" class="pchips" role="group" aria-label="見つかった参加者">
          <button v-for="x in matches.slice(0, MAX)" :key="x.id" class="pchip" type="button" :aria-pressed="selected === x.id" @click="pick(x)"><span class="pchip-t">{{ x.name }}</span><span v-if="x.sub" class="pchip-s">{{ x.sub }}</span></button>
        </div>
        <p v-if="matches.length > MAX" class="small muted lp-lbl">他に {{ matches.length - MAX }} 人います。もう少し入力してください。</p>
      </template>
      <p v-else-if="!named.length" class="small muted lp-lbl">「{{ query.trim() }}」に当てはまる参加者はいません。</p>
      <template v-if="named.length">
        <p class="small muted lp-lbl">Discord のメンバー</p>
        <div ref="namedEl" class="pchips" role="group" aria-label="Discord のメンバー">
          <button v-for="n in named" :key="`d:${n}`" class="pchip" type="button" @click="pickDiscord(n)"><span class="pchip-t">{{ n }}</span></button>
        </div>
      </template>
    </template>
    <span v-if="namesNote && !current && nameKey(query)" class="hint">{{ namesNote }}</span>
    <div v-if="canCreate" class="lp-new">
      <button class="btn" type="button" :disabled="busy" @click="emit('create', query.trim())"><Icon name="plus" size="sm" /><span class="pchip-t">「{{ query.trim() }}」を参加者に追加</span></button>
      <slot name="create" />
    </div>
  </div>
</template>
