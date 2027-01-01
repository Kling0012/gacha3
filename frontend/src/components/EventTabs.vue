<script setup lang="ts">
// イベントの中の下のタブ（狭い画面だけ、1024px 以上は左の列）: ホーム・ガチャ・ガチャ実行＋「その他」。
// 「その他」は下から出るシートで、イベントの切り替えと残りのページ（参加者・履歴・設定）。
// タブはイベントの上の階層のページだけ（show）。深い画面は戻るで上がり、回す画面は「引く」の帯を優先する。
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
import EventSelect from './EventSelect.vue'
import { useSheet } from '../composables/sheet.ts'
import { eventMore, eventTabs, navCurrent } from '../domain/sharedNav.ts'
import type { PickGroups } from '../domain/projectPick.ts'

const props = defineProps<{ pid: number; name: string; groups: PickGroups<{ id: number; name: string }>; show: boolean }>()
const route = useRoute()
const tabs = computed(() => eventTabs(props.pid))
const more = computed(() => eventMore(props.pid))
const cur = (i: Parameters<typeof navCurrent>[0]) => navCurrent(i, route.path)
const moreOn = computed(() => more.value.some((i) => i.match(route.path)))

const sheet = ref<HTMLDialogElement>()
const s = useSheet(sheet)
watch(() => route.fullPath, () => s.close({ immediate: true }))
</script>

<template>
  <nav v-if="show" class="tabbar ev" aria-label="イベントのメニュー">
    <RouterLink v-for="i in tabs" :key="i.to" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" size="lg" /><span>{{ i.tab ?? i.label }}</span></RouterLink>
    <button type="button" :aria-current="moreOn ? 'true' : undefined" aria-haspopup="dialog" @click="s.open()"><Icon name="more" size="lg" /><span>その他</span></button>
  </nav>

  <dialog ref="sheet" class="sheet" aria-labelledby="more-h" @cancel="s.onCancel">
    <div class="sheet-grab" v-on="s.grab"><span class="sheet-grip" aria-hidden="true" /><div class="sheet-head"><h2 id="more-h">{{ name || 'メニュー' }}</h2><button class="btn icon quiet" type="button" aria-label="閉じる" @click="s.close()"><Icon name="x" /></button></div></div>
    <div class="field">
      <span aria-hidden="true">イベント</span>
      <EventSelect :pid="pid" :groups="groups" label="イベント" />
    </div>
    <div class="list">
      <RouterLink v-for="i in more" :key="i.to" class="item" :to="i.to" :aria-current="cur(i)"><Icon :name="i.icon" /><span class="grow">{{ i.label }}</span><Icon name="chevron" /></RouterLink>
    </div>
    <div class="list">
      <RouterLink class="item" to="/p"><Icon name="back" /><span class="grow">イベント一覧</span></RouterLink>
    </div>
  </dialog>
</template>

<style scoped>
.item[aria-current] { font-weight: 700; color: var(--color-primary-text); }
</style>
