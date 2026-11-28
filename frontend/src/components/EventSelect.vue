<script setup lang="ts">
// イベントの切り替え（上のバーと「その他」のシートで同じ物）。並びは ピン留め → 最近使った 5 件 → ほか 40 件まで（#352）。
// 「ほか N 件を一覧で表示」を選ぶとイベント一覧へ（選んだ値は今のイベントに戻す）
import { useRouter } from 'vue-router'
import type { PickGroups } from '../domain/projectPick.ts'

const props = defineProps<{ pid: number; groups: PickGroups<{ id: number; name: string }> }>()
const router = useRouter()
function pick(e: Event) {
  const el = e.target as HTMLSelectElement
  if (el.value === 'all') { el.value = String(props.pid); router.push('/p'); return }
  router.push(`/p/${el.value}`)
}
</script>

<template>
  <select :value="String(pid)" @change="pick">
    <optgroup v-if="groups.pinned.length" label="ピン留め"><option v-for="p in groups.pinned" :key="p.id" :value="String(p.id)">{{ p.name }}</option></optgroup>
    <optgroup v-if="groups.recent.length" label="最近使った"><option v-for="p in groups.recent" :key="p.id" :value="String(p.id)">{{ p.name }}</option></optgroup>
    <optgroup v-if="groups.others.length && (groups.pinned.length || groups.recent.length)" label="ほか"><option v-for="p in groups.others" :key="p.id" :value="String(p.id)">{{ p.name }}</option></optgroup>
    <template v-else><option v-for="p in groups.others" :key="p.id" :value="String(p.id)">{{ p.name }}</option></template>
    <option v-if="groups.hidden" value="all">ほか {{ groups.hidden }} 件を一覧で表示</option>
  </select>
</template>
