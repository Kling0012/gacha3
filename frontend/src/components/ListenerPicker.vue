<script setup lang="ts">
// リスナーを選ぶ（2026-11-21 利用者決定）。名前を打つと全員からキーワードで探す（空白・全角半角・大文字小文字は無視）。
// 比べて同じ名前の人がいればその人を選ぶ。当たらなければ「新しく作る」を押したときだけ作る（自動では作らない）。
import { computed, watch } from 'vue'
import Icon from './Icon.vue'
import { nameKey, sameName, searchNames } from '../domain/names.ts'
import { discordCandidates } from '../domain/discordNames.ts'

type Item = { id: string | number; name: string; sub?: string }
// inline: 作るボタンを出さず「新しいリスナー」と示すだけ（主ボタンが「作って引く」になる、D16）
// names: 名前だけの候補（Discord のメンバー、A-2）。選ぶと名前が入るだけ。namesNote: 候補を出せない理由の 1 行
const props = defineProps<{ items: Item[]; busy?: boolean; error?: string; hint?: string; inline?: boolean; names?: string[]; namesNote?: string }>()
const query = defineModel<string>('query', { default: '' })
const selected = defineModel<string | number | null>('selected', { default: null })
const emit = defineEmits<{ create: [name: string] }>()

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
const canCreate = computed(() => !!nameKey(query.value) && !exact.value)
const named = computed(() => (current.value ? [] : discordCandidates(props.names ?? [], props.items, query.value)))
function pick(x: Item) { selected.value = x.id; query.value = x.name }
// Enter では引かない（#122）。当たりが 1 人ならその人を選ぶだけ
function onEnter() { if (!current.value && matches.value.length === 1) pick(matches.value[0]) }
</script>

<template>
  <div class="lpick">
    <label class="field">メンバー
      <input v-model="query" name="listener" type="search" autocomplete="off" maxlength="40" enterkeyhint="search"
        :aria-invalid="!!error" aria-describedby="lp-err" @keydown.enter.prevent="onEnter" />
    </label>
    <span v-if="current" class="lp-cur small"><Icon name="check" size="sm" />{{ current.name }}</span>
    <span v-if="hint" class="hint num">{{ hint }}</span>
    <span id="lp-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></span>
    <ul v-if="matches.length || named.length" class="lp-list" aria-label="見つかったメンバー">
      <li v-for="x in matches" :key="x.id"><button class="lp-item" type="button" @click="pick(x)">{{ x.name }}<span v-if="x.sub" class="lp-sub">{{ x.sub }}</span></button></li>
      <li v-for="n in named" :key="`d:${n}`"><button class="lp-item" type="button" @click="query = n">{{ n }}<span class="lp-sub">Discord</span></button></li>
    </ul>
    <span v-if="namesNote && !current && nameKey(query)" class="hint">{{ namesNote }}</span>
    <div v-if="canCreate" class="lp-new">
      <span v-if="inline" class="lp-newtag small"><Icon name="plus" size="sm" />新しいメンバー</span>
      <button v-else class="btn" type="button" :disabled="busy" @click="emit('create', query)"><Icon name="plus" size="sm" />「{{ query }}」を新しく作る</button>
      <slot name="create" />
    </div>
  </div>
</template>

<style scoped>
.lpick { display: grid; gap: var(--space-1); min-width: 0; }
.lp-list { list-style: none; margin: 0; padding: var(--space-1) 0; max-height: 240px; overflow-y: auto; border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-card); }
.lp-item { display: block; width: 100%; min-height: 44px; padding: 0 var(--space-4); text-align: left; background: none; border: 0; font: inherit; font-weight: 600; color: var(--color-foreground); cursor: pointer; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lp-item:focus-visible { background: var(--color-muted); }
@media (hover: hover) and (pointer: fine) { .lp-item:hover { background: var(--color-muted); } }
.lp-sub { margin-left: var(--space-2); font-size: var(--text-sm); font-weight: 400; color: var(--color-muted-foreground); }
.lp-cur { display: inline-flex; align-items: center; gap: 4px; font-weight: 600; color: var(--color-foreground); }
.lp-new { display: grid; gap: var(--space-2); margin-top: var(--space-1); }
.lp-new > .btn { justify-self: start; }
.lp-newtag { display: inline-flex; align-items: center; gap: 4px; font-weight: 600; color: var(--color-muted-foreground); }
</style>
