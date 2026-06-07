<script setup lang="ts">
import Modal from './Modal.vue'

defineProps<{
  show: boolean
  title: string
  message: string
  confirmLabel?: string
  cancelLabel?: string
  variant?: 'danger' | 'primary' | 'warning'
}>()

const emit = defineEmits<{
  (e: 'confirm'): void
  (e: 'cancel'): void
}>()

const variantClasses = {
  danger: 'btn-danger',
  primary: 'btn-primary',
  warning: 'btn-accent',
}
</script>

<template>
  <Modal :show="show" :title="title" size="sm" @close="emit('cancel')">
    <div class="space-y-4">
      <p class="text-sm text-slate-600 dark:text-slate-300">{{ message }}</p>
      <div class="flex gap-3 justify-end">
        <button
          @click="emit('cancel')"
          class="btn btn-secondary"
        >
          {{ cancelLabel || 'キャンセル' }}
        </button>
        <button
          @click="emit('confirm')"
          :class="variantClasses[variant || 'primary']"
          class="btn"
        >
          {{ confirmLabel || '確認' }}
        </button>
      </div>
    </div>
  </Modal>
</template>
