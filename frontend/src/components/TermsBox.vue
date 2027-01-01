<script setup lang="ts">
// 規約の小窓（150px、中でスクロール）と同意のチェック 1 つ（D6）。読み切りは求めない。
import { computed, onMounted, ref } from 'vue'
import Icon from './Icon.vue'
import { TERMS, TERMS_UPDATED } from '../domain/terms.ts'
import { moreSides } from '../domain/sheet.ts'
// 続きがある側だけ薄く消す（説明文でなくレイアウトで「まだ続く」を見せる、skill 版）
const box = ref<HTMLElement>()
const more = ref({ top: false, bottom: true })
function onScroll() { const b = box.value; if (b) more.value = moreSides(b.scrollTop, b.scrollHeight, b.clientHeight) }
onMounted(onScroll)
const agreed = defineModel<boolean>({ default: false })
const props = defineProps<{ invalid?: boolean; error?: string; errorId?: string }>()
const resolvedErrorId = computed(() => props.errorId ?? 'terms-err')
const isInvalid = computed(() => Boolean(props.invalid || props.error))
</script>

<template>
  <div class="terms">
    <div class="boxw" :data-more-top="more.top || undefined" :data-more-bot="more.bottom || undefined"><div ref="box" class="box" tabindex="0" role="region" aria-labelledby="terms-h" @scroll.passive="onScroll">
      <p id="terms-h" class="h">利用規約とプライバシーポリシー<span class="small muted date">{{ TERMS_UPDATED }}</span></p>
      <template v-for="s in TERMS" :key="s.h"><p class="sh">{{ s.h }}</p><p v-for="(t, i) in s.p" :key="i">{{ t }}</p></template>
    </div></div>
    <div class="row between">
      <label class="check ck"><input v-model="agreed" type="checkbox" :aria-invalid="isInvalid" :aria-describedby="error ? resolvedErrorId : undefined" /><svg viewBox="0 0 22 22" aria-hidden="true"><rect class="bx" x="1" y="1" width="20" height="20" rx="5" /><path class="mk" d="M6 11.5l3.2 3.2L16 8" /></svg>同意する</label>
      <RouterLink class="small" to="/terms" target="_blank">全文を開く</RouterLink>
    </div>
    <p v-if="error" :id="resolvedErrorId" class="err" role="alert"><Icon name="alert" size="sm" /><span>{{ error }}</span></p>
  </div>
</template>

<style scoped>
.terms { display: grid; gap: var(--space-2); }
.boxw { position: relative; }
.boxw::before, .boxw::after { content: ""; position: absolute; left: 1px; right: 1px; height: 28px; pointer-events: none; opacity: 0; transition: opacity 150ms ease; border-radius: var(--radius-md); z-index: 1; }
.boxw::before { top: 1px; background: linear-gradient(var(--color-card), color-mix(in srgb, var(--color-card) 74%, transparent) 35%, color-mix(in srgb, var(--color-card) 30%, transparent) 70%, transparent); }
.boxw::after { bottom: 1px; background: linear-gradient(to top, var(--color-card), color-mix(in srgb, var(--color-card) 74%, transparent) 35%, color-mix(in srgb, var(--color-card) 30%, transparent) 70%, transparent); }
.boxw[data-more-top]::before, .boxw[data-more-bot]::after { opacity: 1; }
.box { height: 150px; overflow-y: auto; overscroll-behavior: contain; padding: var(--space-3); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-md); font-size: var(--text-sm); line-height: 1.7; }
.box:focus-visible { outline: 3px solid var(--color-ring); outline-offset: 1px; }
.box p { margin: 0 0 var(--space-1); }
.h { font-weight: 700; }
.date { margin-left: var(--space-2); font-weight: 400; }
.sh { font-weight: 600; margin-top: var(--space-2) !important; }
.between { justify-content: space-between; align-items: center; }
.check { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; font-weight: 600; }
/* 四角が塗られてからチェックが描かれる（120ms → 160ms、少し重ねる）。登録で 1 回だけ見る物なので動かしてよい */
.ck { position: relative; }
.ck input { position: absolute; left: 0; top: 50%; width: 22px; height: 22px; margin: -11px 0 0; opacity: 0; cursor: pointer; }
.ck svg { flex: none; width: 22px; height: 22px; }
.ck .bx { fill: var(--color-card); stroke: var(--color-input); stroke-width: 1.5; transition: fill 120ms var(--ease-out), stroke 120ms var(--ease-out); }
.ck .mk { fill: none; stroke: var(--color-on-primary); stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round; stroke-dasharray: 16; stroke-dashoffset: 16; transition: stroke-dashoffset 160ms var(--ease-out) 80ms; }
.ck input:checked + svg .bx { fill: var(--color-primary); stroke: var(--color-primary); }
.ck input:checked + svg .mk { stroke-dashoffset: 0; }
.ck input:not(:checked) + svg .mk { transition-delay: 0s; transition-duration: 80ms; }
.ck input:focus-visible + svg { outline: 3px solid var(--color-ring); outline-offset: 2px; border-radius: 6px; }
.ck input[aria-invalid="true"] + svg .bx { stroke: var(--color-destructive); }
</style>
