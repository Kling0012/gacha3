<script setup lang="ts">
// 積むトースト（8918 の skill 版、#135）: 左右 16px の間・最大 356px。同じ下の辺から出入りし、重ねて置く。
// マウスが乗る・フォーカスが入ると広げて時間を止める。下へ払うと消える（短くても速ければ）。裏のタブでは止まる（toast.ts）
import { computed, nextTick, ref, watch } from 'vue'
import { toasts, toastState, pauseAll, resumeAll, dismiss, runToastAction } from '../toast.ts'
import { dismissBySwipe, resist, stackLayout } from '../domain/toasts.ts'

defineProps<{ lift?: boolean }>()
const toaster = ref<HTMLElement>()
const els = ref<Record<number, HTMLElement>>({})
const heights = ref<Record<number, number>>({})
const drag = ref<{ id: number; dy: number; y0: number; t0: number; pid: number } | null>(null)
let topKey = ''
function syncPopover() {
  const el = toaster.value
  if (!el || typeof el.showPopover !== 'function' || typeof el.hidePopover !== 'function') return
  if (toasts.length === 0) {
    topKey = ''
    try { if (el.matches(':popover-open')) el.hidePopover() } catch { /* unsupported */ }
    return
  }
  const nextKey = `${toasts[0].id}:${toasts[0].text}`
  const open = el.matches(':popover-open')
  if (!open || nextKey !== topKey) {
    topKey = nextKey
    try {
      if (open) el.hidePopover()
      el.showPopover()
    } catch { /* disconnected or unsupported */ }
  }
}
watch(() => toasts.map((t) => t.id + t.text).join(), async () => { await nextTick(); syncPopover(); for (const t of toasts) { const e = els.value[t.id]; if (e) heights.value[t.id] = e.offsetHeight } }, { immediate: true })
const places = computed(() => stackLayout(toasts.map((t) => heights.value[t.id] ?? 44), toastState.paused))
function style(i: number, id: number) {
  const p = places.value[i]; const d = drag.value?.id === id ? drag.value.dy : 0
  return { transform: `translateY(${p.y + d}px) scale(${p.scale})`, opacity: p.opacity, zIndex: 100 - i, transition: drag.value?.id === id ? 'none' : undefined }
}
function enter() { toastState.paused = true; pauseAll() }
function leave() { toastState.paused = false; resumeAll() }
function down(e: PointerEvent, id: number) {
  if ((e.target as HTMLElement).closest('button') || drag.value) return
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  drag.value = { id, dy: 0, y0: e.clientY, t0: Date.now(), pid: e.pointerId }; pauseAll()
}
function move(e: PointerEvent) { if (drag.value && e.pointerId === drag.value.pid) drag.value.dy = resist(e.clientY - drag.value.y0) }
function up(e: PointerEvent) {
  const d = drag.value; if (!d || e.pointerId !== d.pid) return
  drag.value = null
  if (dismissBySwipe(d.dy, Date.now() - d.t0)) dismiss(d.id)
  if (!toastState.paused) resumeAll()
}
</script>

<template>
  <section ref="toaster" class="toaster" :class="{ lift }" popover="manual" aria-label="お知らせ" @pointerenter="enter" @pointerleave="leave" @focusin="enter" @focusout="leave">
    <div class="sr-only" role="status" aria-live="polite">{{ toastState.announce }}</div>
    <TransitionGroup name="toast">
      <div v-for="(t, i) in toasts" :key="t.id" :ref="(e) => { if (e) els[t.id] = e as HTMLElement }" class="toast" :style="style(i, t.id)"
        @pointerdown="down($event, t.id)" @pointermove="move" @pointerup="up" @pointercancel="up">
        <span :id="`toast-tx-${t.id}`" class="tx">{{ t.text }}</span>
        <button v-if="t.action" class="toast-btn" type="button" :aria-describedby="`toast-tx-${t.id}`" @click="runToastAction(t.id)">{{ t.action.label }}</button>
      </div>
    </TransitionGroup>
  </section>
</template>
