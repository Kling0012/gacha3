<template>
  <Teleport to="body">
    <div class="fixed top-4 right-4 z-[9999] flex flex-col gap-2 max-w-sm w-full pointer-events-none">
      <TransitionGroup name="toast">
        <div
          v-for="toast in toasts"
          :key="toast.id"
          class="pointer-events-auto rounded-lg shadow-lg px-4 py-3 flex items-start gap-3 text-sm font-medium"
          :class="toastClass(toast.type)"
          @mouseenter="pauseToast(toast.id)"
          @mouseleave="resumeToast(toast.id)"
        >
          <span class="text-lg leading-none mt-0.5">{{ icon(toast.type) }}</span>
          <span class="flex-1 break-words">{{ toast.message }}</span>
          <button class="opacity-60 hover:opacity-100 text-lg leading-none" @click.stop="removeToast(toast.id)">&times;</button>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { useToast } from '@/composables/useToast'
import type { Toast } from '@/composables/useToast'

const { toasts, removeToast, pauseToast, resumeToast } = useToast()

function toastClass(type: Toast['type']): string {
  switch (type) {
    case 'success': return 'bg-green-50 text-green-800 border border-green-200'
    case 'error': return 'bg-red-50 text-red-800 border border-red-200'
    case 'warning': return 'bg-yellow-50 text-yellow-800 border border-yellow-200'
    default: return 'bg-blue-50 text-blue-800 border border-blue-200'
  }
}

function icon(type: Toast['type']): string {
  switch (type) {
    case 'success': return '✓'
    case 'error': return '✕'
    case 'warning': return '⚠'
    default: return 'ℹ'
  }
}
</script>

<style scoped>
.toast-enter-active {
  transition: all 0.3s ease-out;
}
.toast-leave-active {
  transition: all 0.2s ease-in;
}
.toast-enter-from {
  opacity: 0;
  transform: translateX(100%);
}
.toast-leave-to {
  opacity: 0;
  transform: translateX(100%);
}
.toast-move {
  transition: transform 0.3s ease;
}
</style>
