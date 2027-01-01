<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { confirmState, resolveConfirm, type ConfirmRequest } from '../composables/confirm.ts'
import { useSheet } from '../composables/sheet.ts'

const route = useRoute()
const dlg = ref<HTMLDialogElement>()
const sh = useSheet(dlg)
const display = ref<ConfirmRequest | null>(null)
let triggerEl: HTMLElement | null = null
let restoreFocus = false

watch(() => confirmState.current, async (req) => {
  if (!req) return
  triggerEl = document.activeElement instanceof HTMLElement ? document.activeElement : null
  restoreFocus = true
  display.value = req
  await nextTick()
  sh.open()
})

watch(() => route.fullPath, () => {
  if (!confirmState.current && !dlg.value?.open) return
  restoreFocus = false
  resolveConfirm(false)
  const d = dlg.value
  if (d) {
    d.classList.remove('closing')
    d.style.transform = ''
    d.style.transition = ''
    d.style.removeProperty('--bd')
    if (d.open) d.close()
  }
  display.value = null
})

function accept() {
  restoreFocus = false
  resolveConfirm(true)
  sh.close()
}

function dismiss() {
  restoreFocus = true
  resolveConfirm(false)
  sh.close()
}

function onCancel(e: Event) {
  e.preventDefault()
  dismiss()
}

function onBackdropClick(e: MouseEvent) {
  if (e.target === dlg.value) dismiss()
}

function onDialogClose() {
  if (confirmState.current) resolveConfirm(false)
  if (!confirmState.current) display.value = null
  if (restoreFocus && triggerEl?.isConnected) {
    triggerEl.focus({ preventScroll: true })
  }
  triggerEl = null
  restoreFocus = false
}
</script>

<template>
  <dialog
    ref="dlg"
    class="confirm-dialog"
    :role="display?.tone === 'danger' ? 'alertdialog' : undefined"
    aria-labelledby="confirm-dialog-title"
    :aria-describedby="display?.message ? 'confirm-dialog-desc' : undefined"
    @cancel="onCancel"
    @click="onBackdropClick"
    @close="onDialogClose"
  >
    <div v-if="display" class="confirm-panel">
      <div class="confirm-grab" v-on="sh.grab">
        <span class="confirm-grip" aria-hidden="true" />
        <div class="confirm-copy">
          <h2 id="confirm-dialog-title">{{ display.title }}</h2>
          <p v-if="display.message" id="confirm-dialog-desc" class="confirm-msg">{{ display.message }}</p>
        </div>
      </div>
      <div class="confirm-actions">
        <button
          class="btn block"
          :class="display.tone === 'danger' ? 'confirm-danger' : 'primary'"
          type="button"
          @click="accept"
        >
          {{ display.confirmLabel }}
        </button>
        <button
          class="btn block confirm-cancel"
          type="button"
          @click="dismiss"
        >
          {{ display.cancelLabel }}
        </button>
      </div>
    </div>
  </dialog>
</template>

<style scoped>
.confirm-dialog {
  width: min(100vw, 480px);
  max-width: 100vw;
  max-height: 90dvh;
  margin: auto auto 0;
  padding: 0;
  border: 0;
  border-radius: calc(var(--radius-lg) + var(--space-2)) calc(var(--radius-lg) + var(--space-2)) 0 0;
  background: var(--color-card);
  color: var(--color-foreground);
  box-shadow: 0 0 0 1px var(--color-border), 0 -8px 32px var(--color-scrim);
  overflow: hidden;
  transition: transform 500ms var(--ease-drawer), opacity 500ms var(--ease-drawer);
}
.confirm-dialog[open] {
  display: block;
  transform: none;
}
.confirm-dialog.closing {
  transform: translateY(100%);
  transition-duration: 300ms;
}
.confirm-dialog::backdrop {
  background: var(--color-scrim);
  opacity: var(--bd, 1);
  transition: opacity 500ms var(--ease-drawer);
}
.confirm-dialog.closing::backdrop {
  opacity: 0;
  transition-duration: 300ms;
}
@starting-style {
  .confirm-dialog[open] {
    transform: translateY(100%);
  }
  .confirm-dialog[open]::backdrop {
    opacity: 0;
  }
}

.confirm-panel {
  display: grid;
  gap: var(--space-6);
  padding: var(--space-3) var(--space-4) calc(var(--space-6) + env(safe-area-inset-bottom));
}
.confirm-grab {
  display: grid;
  gap: var(--space-4);
  touch-action: none;
}
.confirm-grip {
  justify-self: center;
  width: 36px;
  height: 4px;
  border-radius: 999px;
  background: var(--color-border);
}
.confirm-copy {
  display: grid;
  gap: var(--space-2);
}
.confirm-copy h2 {
  font-size: var(--text-lg);
  font-weight: 700;
  line-height: 1.35;
  color: var(--color-foreground);
  overflow-wrap: anywhere;
}
.confirm-msg {
  font-size: var(--text-sm);
  line-height: 1.6;
  color: var(--color-muted-foreground);
  overflow-wrap: anywhere;
}

.confirm-actions {
  display: grid;
  gap: var(--space-3);
}
.confirm-actions .btn {
  min-height: var(--tap);
}
.confirm-danger {
  background: var(--color-destructive);
  border-color: var(--color-destructive);
  color: var(--color-on-primary);
}
.confirm-danger:active {
  background: color-mix(in srgb, var(--color-destructive) 76%, black);
}
.confirm-cancel {
  border-color: var(--color-border);
}

@media (hover: hover) and (pointer: fine) {
  .confirm-danger:hover {
    background: color-mix(in srgb, var(--color-destructive) 88%, black);
  }
}

@media (min-width: 1024px) {
  .confirm-dialog {
    width: min(440px, calc(100vw - var(--space-8)));
    margin: auto;
    border: 1px solid var(--color-border);
    border-radius: var(--radius-lg);
    box-shadow: 0 12px 32px var(--color-scrim);
    transition: transform var(--dur-enter) var(--ease-out), opacity var(--dur-enter) var(--ease-out);
  }
  .confirm-dialog.closing {
    transform: scale(.96);
    opacity: 0;
    transition-duration: var(--dur-exit);
  }
  @starting-style {
    .confirm-dialog[open] {
      transform: scale(.96);
      opacity: 0;
    }
  }
  .confirm-panel {
    padding: var(--space-6);
  }
  .confirm-grab {
    touch-action: auto;
  }
  .confirm-grip {
    display: none;
  }
  .confirm-actions {
    display: flex;
    flex-direction: row-reverse;
    justify-content: flex-start;
    gap: var(--space-2);
  }
  .confirm-actions .btn.block {
    width: auto;
  }
}

@media (prefers-reduced-motion: reduce) {
  .confirm-dialog,
  .confirm-dialog::backdrop {
    transition: opacity 150ms ease !important;
  }
  .confirm-dialog.closing {
    transform: none;
    opacity: 0;
  }
  @starting-style {
    .confirm-dialog[open] {
      transform: none;
      opacity: 0;
    }
  }
}
</style>
