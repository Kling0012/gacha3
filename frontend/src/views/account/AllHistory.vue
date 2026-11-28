<script setup lang="ts">
// 全部のイベントの履歴。新しいデザインのモック（members.js の viewHistory、2026-11-28）の形: 見出し・抽選と pt の切り替え・抽選の記録（DrawLog）。
// pt は参加者ごとに数える。全員分をまとめて返す API は無いので、参加者を選んでその人の記録を出す
import { computed, onMounted, ref } from 'vue'
import Icon from '../../components/Icon.vue'
import DrawLog from '../../components/account/DrawLog.vue'
import PtLog from '../people/PtLog.vue'
import { api, type Person } from '../../api/index.ts'
import { errText } from '../../components/account/util.ts'
import { toast } from '../../toast.ts'

const kind = ref<'draw' | 'pt'>('draw')
const events = ref<{ id: number; name: string }[]>([])
const people = ref<Person[]>([])
const lid = ref('')
const person = computed(() => people.value.find((p) => p.id === Number(lid.value)) ?? null)
const ptLog = ref<InstanceType<typeof PtLog>>()
const loadPeople = () => api.listPeople().then((ps) => (people.value = ps)).catch((e) => toast(errText(e, '参加者を読めませんでした')))
onMounted(() => {
  // 絞り込みの選択肢だけ。読めなくても全部のイベントの履歴は出せる（終了したイベントの履歴はサーバーも返さない）
  api.myProjects().then((ps) => (events.value = ps.filter((p) => p.status === 'active').map((p) => ({ id: p.id, name: p.name })))).catch((e) => toast(errText(e, 'イベントの一覧を読めませんでした')))
  void loadPeople()
})
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="ph">
      <div class="ph-t">
        <h1>履歴</h1>
        <p class="ph-lead">{{ kind === 'pt' ? 'pt の動きは参加者ごとに記録します。参加者を選ぶと、その人の記録を表示します。' : 'すべてのイベントの抽選を一覧で表示します。取り消した抽選も残ります。テストモードの抽選は記録されません。' }}</p>
      </div>
      <div v-if="kind === 'pt'" class="ph-acts"><button class="btn primary" type="button" :disabled="!person || person.is_archived" @click="ptLog?.focus()"><Icon name="plus" size="sm" />pt を記録</button></div>
    </header>
    <div class="pe-tabs pe-kind" role="group" aria-label="見る記録を切り替える">
      <button class="fchip" type="button" :aria-pressed="kind === 'draw'" @click="kind = 'draw'"><Icon name="history" size="sm" />抽選</button>
      <button class="fchip" type="button" :aria-pressed="kind === 'pt'" @click="kind = 'pt'"><Icon name="list" size="sm" />pt</button>
    </div>
    <DrawLog v-if="kind === 'draw'" scope="all" :events="events" />
    <div v-else class="pe-stack-md">
      <section class="card pe-filter" role="search" aria-label="pt の記録を絞り込む">
        <label class="field">参加者<select v-model="lid"><option value="">参加者を選ぶ</option><option v-for="p in people" :key="p.id" :value="String(p.id)">{{ p.name }} さん</option></select></label>
        <RouterLink v-if="person" class="linkish" :to="`/listeners/${person.id}`">{{ person.name }} さんの画面へ</RouterLink>
      </section>
      <PtLog v-if="person" ref="ptLog" :lid="person.id" :balance="person.pt_balance" :disabled="person.is_archived" @changed="loadPeople" />
      <div v-else class="card pe-empty"><Icon name="users" /><p class="small muted">参加者を選ぶと、その人の pt の動きを表示します。</p></div>
    </div>
  </main>
</template>
