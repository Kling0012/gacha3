<script setup lang="ts">
import Modal from './Modal.vue'

withDefaults(defineProps<{
  show: boolean
  title?: string
  message: string
  confirmLabel?: string
  cancelLabel?: string
  variant?: 'danger' | 'warning' | 'primary'
}>(), {
  title: '確認',
  confirmLabel: '実行',
  cancelLabel: 'キャンセル',
  variant: 'danger',
})

const emit = defineEmits<{
  confirm: []
  cancel: []
}>()

function handleConfirm() {
  emit('confirm')
}

function handleCancel() {
  emit('cancel')
}
</script>

<template>
  <Modal :show="show" :title="title" size="sm" @update:show="$emit('cancel')">
    <div class="space-y-4">
      <!-- Icon -->
      <div class="flex items-start gap-3">
        <div
          class="flex-shrink-0 w-10 h-10 rounded-full flex items-center justify-center"
          :class="{
            'bg-red-100 dark:bg-red-900/30': variant === 'danger',
            'bg-amber-100 dark:bg-amber-900/30': variant === 'warning',
            'bg-primary-100 dark:bg-primary-900/30': variant === 'primary',
          }"
        >
          <svg
            v-if="variant === 'danger'"
            class="w-5 h-5 text-red-600 dark:text-red-400"
            fill="none" stroke="currentColor" viewBox="0 0 24 24"
          >
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L4.082 16.5c-.77.833.192 2.5 1.732 2.5z" />
          </svg>
          <svg
            v-else-if="variant === 'warning'"
            class="w-5 h-5 text-amber-600 dark:text-amber-400"
            fill="none" stroke="currentColor" viewBox="0 0 24 24"
          >
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <svg
            v-else
            class="w-5 h-5 text-primary-600 dark:text-primary-400"
            fill="none" stroke="currentColor" viewBox="0 0 24 24"
          >
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8.228 9c.549-1.165 2.03-2 3.772-2 2.21 0 4 1.343 4 3 0 1.4-1.278 2.575-3.006 2.907-.542.104-.994.54-.994 1.093m0 3h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
        </div>
        <p class="text-sm text-gray-700 dark:text-slate-300 pt-2">
          {{ message }}
        </p>
      </div>

      <!-- Actions -->
      <div class="flex justify-end gap-3 pt-2">
        <button @click="handleCancel" class="btn btn-secondary">
          {{ cancelLabel }}
        </button>
        <button
          @click="handleConfirm"
          :class="{
            'btn btn-danger': variant === 'danger',
            'btn btn-accent': variant === 'warning',
            'btn btn-primary': variant === 'primary',
          }"
        >
          {{ confirmLabel }}
        </button>
      </div>
    </div>
  </Modal>
</template>
