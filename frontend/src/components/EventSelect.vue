<script setup lang="ts">
// イベントの切り替え（上のバーと「その他」のシートで同じ物）。並びは ピン留め → 最近使った 5 件 → ほか 40 件まで（#352）。
// 矢印キーだけで画面遷移しないよう、select ではなく開閉ボタンとリンクの一覧にする（WCAG 3.2.2）
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
import type { PickGroups } from '../domain/projectPick.ts'

const props = defineProps<{ pid: number; groups: PickGroups<{ id: number; name: string }>; id?: string; label?: string }>()
const route = useRoute()
const open = ref(false)
const popId = useId()
const root = ref<HTMLElement>()
const btn = ref<HTMLButtonElement>()

const currentName = computed(() => {
  const all = [...props.groups.pinned, ...props.groups.recent, ...props.groups.others]
  return all.find((p) => p.id === props.pid)?.name || 'イベントを選ぶ'
})
const hasItems = computed(() => props.groups.pinned.length > 0 || props.groups.recent.length > 0 || props.groups.others.length > 0)

function onDoc(e: MouseEvent) { if (open.value && root.value && !root.value.contains(e.target as Node)) open.value = false }
document.addEventListener('click', onDoc)
onBeforeUnmount(() => document.removeEventListener('click', onDoc))
function onFocusOut(e: FocusEvent) { if (open.value && root.value && !root.value.contains(e.relatedTarget as Node | null)) open.value = false }
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && open.value) {
    e.preventDefault()
    e.stopPropagation()
    open.value = false
    btn.value?.focus()
  }
}
watch(() => route.fullPath, () => { open.value = false })
</script>

<template>
  <div ref="root" class="evsw-wrap" @keydown="onKey" @focusout="onFocusOut">
    <button ref="btn" :id="id" class="evsw-btn" type="button" :aria-expanded="open" :aria-controls="popId" @click.stop="open = !open">
      <span class="sr-only">{{ label ?? 'イベントを切り替える' }}: </span>
      <span class="evsw-t">{{ currentName }}</span>
      <Icon name="chevronDown" size="sm" />
    </button>
    <div v-if="open" :id="popId" class="menu evsw-pop">
      <template v-if="groups.pinned.length">
        <p class="menu-lbl">ピン留め</p>
        <RouterLink v-for="p in groups.pinned" :key="p.id" class="menu-i" :to="`/p/${p.id}`" :aria-current="p.id === pid ? 'page' : undefined" @click="open = false"><span class="evsw-opt">{{ p.name }}</span><Icon v-if="p.id === pid" name="check" size="sm" /></RouterLink>
      </template>
      <template v-if="groups.recent.length">
        <p class="menu-lbl">最近使った</p>
        <RouterLink v-for="p in groups.recent" :key="p.id" class="menu-i" :to="`/p/${p.id}`" :aria-current="p.id === pid ? 'page' : undefined" @click="open = false"><span class="evsw-opt">{{ p.name }}</span><Icon v-if="p.id === pid" name="check" size="sm" /></RouterLink>
      </template>
      <template v-if="groups.others.length">
        <p v-if="groups.pinned.length || groups.recent.length" class="menu-lbl">ほか</p>
        <RouterLink v-for="p in groups.others" :key="p.id" class="menu-i" :to="`/p/${p.id}`" :aria-current="p.id === pid ? 'page' : undefined" @click="open = false"><span class="evsw-opt">{{ p.name }}</span><Icon v-if="p.id === pid" name="check" size="sm" /></RouterLink>
      </template>
      <hr v-if="hasItems" />
      <RouterLink class="menu-i" to="/p" @click="open = false">{{ groups.hidden ? `ほか ${groups.hidden} 件を一覧で表示` : 'すべてのイベント' }}</RouterLink>
    </div>
  </div>
</template>
