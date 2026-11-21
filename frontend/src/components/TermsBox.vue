<script setup lang="ts">
// 規約の小窓（150px、中でスクロール）と同意のチェック 1 つ（D6）。読み切りは求めない。
import { TERMS, TERMS_UPDATED } from '../domain/terms.ts'
const agreed = defineModel<boolean>({ default: false })
defineProps<{ invalid?: boolean }>()
</script>

<template>
  <div class="terms">
    <div class="box" tabindex="0" role="region" aria-labelledby="terms-h">
      <p id="terms-h" class="h">利用規約とプライバシーポリシー<span class="small muted date">{{ TERMS_UPDATED }}</span></p>
      <template v-for="s in TERMS" :key="s.h"><p class="sh">{{ s.h }}</p><p v-for="(t, i) in s.p" :key="i">{{ t }}</p></template>
    </div>
    <div class="row between">
      <label class="check"><input v-model="agreed" type="checkbox" :aria-invalid="invalid" />同意する</label>
      <RouterLink class="small" to="/terms" target="_blank">全文を開く</RouterLink>
    </div>
  </div>
</template>

<style scoped>
.terms { display: grid; gap: var(--space-2); }
.box { height: 150px; overflow-y: auto; padding: var(--space-3); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-md); font-size: var(--text-sm); line-height: 1.7; }
.box:focus-visible { outline: 3px solid var(--color-ring); outline-offset: 1px; }
.box p { margin: 0 0 var(--space-1); }
.h { font-weight: 700; }
.date { margin-left: var(--space-2); font-weight: 400; }
.sh { font-weight: 600; margin-top: var(--space-2) !important; }
.between { justify-content: space-between; align-items: center; }
.check { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; font-weight: 600; }
</style>
