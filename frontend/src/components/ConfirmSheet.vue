<script setup lang="ts">
import { nextTick, ref, useId } from 'vue'
import Icon from './Icon.vue'
import { useSheet } from '../composables/sheet.ts'

export interface ConfirmOptions {
  title: string
  message: string
  confirmLabel?: string
  cancelLabel?: string
  danger?: boolean
}

const dlg = ref<HTMLDialogElement>()
const cancelBtn = ref<HTMLButtonElement>()
const sh = useSheet(dlg)
const titleId = useId()
const bodyId = useId()

const opts = ref<ConfirmOptions>({ title: '確認', message: '' })
let resolver: ((ok: boolean) => void) | null = null
let prevFocus: HTMLElement | null = null

function settle(ok: boolean) {
  const r = resolver
  resolver = null
  r?.(ok)
}

function ask(next: ConfirmOptions): Promise<boolean> {
  if (resolver) settle(false)
  opts.value = next
  prevFocus = typeof document !== 'undefined' && document.activeElement instanceof HTMLElement ? document.activeElement : null
  sh.open()
  void nextTick(() => cancelBtn.value?.focus())
  return new Promise<boolean>((resolve) => {
    resolver = resolve
  })
}

function choose(ok: boolean) {
  settle(ok)
  sh.close()
}

function onCancel(e: Event) {
  settle(false)
  sh.onCancel(e)
}

function onClose() {
  settle(false)
  if (prevFocus && prevFocus.isConnected) prevFocus.focus()
  prevFocus = null
}

function onBackdrop(e: MouseEvent) {
  if (e.target === dlg.value) choose(false)
}

defineExpose({ ask })
</script>

<template>
  <dialog ref="dlg" class="sheet confirm-sheet" :aria-labelledby="titleId" :aria-describedby="bodyId" @cancel="onCancel" @close="onClose" @click="onBackdrop">
    <div class="sheet-grab" v-on="sh.grab">
      <span class="sheet-grip" aria-hidden="true" />
      <div class="sheet-head">
        <h2 :id="titleId">{{ opts.title }}</h2>
        <button class="btn icon quiet" type="button" aria-label="閉じる" @click="choose(false)"><Icon name="x" /></button>
      </div>
    </div>
    <p :id="bodyId" class="confirm-msg">{{ opts.message }}</p>
    <div class="confirm-acts">
      <button ref="cancelBtn" class="btn" type="button" @click="choose(false)">{{ opts.cancelLabel ?? 'キャンセル' }}</button>
      <button class="btn" :class="opts.danger ? 'danger' : 'primary'" type="button" @click="choose(true)">{{ opts.confirmLabel ?? '実行' }}</button>
    </div>
  </dialog>
</template>
