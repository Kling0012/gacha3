<script setup lang="ts">
// プランの案内の 1 行（#380）。出すかと文は domain/planHint.ts が決め、ここは表示と閉じる操作だけ。操作は止めない。
import { ref } from 'vue'
import Icon from './Icon.vue'
import { closeHint, hintClosed, type HintKind } from '../domain/planHint.ts'

const props = defineProps<{ kind: HintKind; text: string | null }>()
const closed = ref(hintClosed(props.kind, localStorage))
function close() { closeHint(props.kind, localStorage); closed.value = true }
</script>

<template>
  <div v-if="text && !closed" class="card plan-hint">
    <p class="small">{{ text }}</p>
    <RouterLink class="linkish" to="/plan">プランを見る</RouterLink>
    <button class="btn icon quiet" type="button" aria-label="案内を閉じる" @click="close"><Icon name="x" size="sm" /></button>
  </div>
</template>

<style scoped>
/* 1 行に並べる。狭い所では文だけが折り返し、リンクと閉じるは同じ行に残る */
.plan-hint { display: flex; align-items: center; gap: var(--space-2); padding: var(--space-1) var(--space-1) var(--space-1) var(--space-3); }
.plan-hint > p { flex: 1; min-width: 0; word-break: auto-phrase; overflow-wrap: anywhere; }
.plan-hint > a, .plan-hint > button { flex: none; white-space: nowrap; }
</style>
