<script setup lang="ts">
// イベントの中の履歴。全部のイベントの履歴と同じ部品（DrawLog）で、絞り込み・抽選単位／景品単位／集計・直す・取り消しを出す
import DrawLog from './DrawLog.vue'

defineProps<{ pid: number; projectName: string }>()
</script>

<template>
  <section class="section" aria-labelledby="hs-h">
    <h2 id="hs-h" class="sr-only">履歴</h2>
    <DrawLog scope="event" :pid="pid" :name="projectName" />
  </section>
</template>
