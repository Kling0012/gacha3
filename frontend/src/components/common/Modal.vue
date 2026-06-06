<script setup lang="ts">
import { watch } from 'vue'

const props = defineProps<{
  show: boolean
  title?: string
  size?: 'sm' | 'md' | 'lg'
}>()

const emit = defineEmits<{
  close: []
  'update:show': [value: boolean]
}>()

// ESCキーでモーダルを閉じる
watch(
  () => props.show,
  (newVal) => {
    if (newVal) {
      document.body.style.overflow = 'hidden'
    } else {
      document.body.style.overflow = ''
    }
  }
)

function close() {
  emit('update:show', false)
  emit('close')
}
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div
        v-if="show"
        class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        @keydown.esc="close"
      >
        <div
          class="bg-white rounded-lg shadow-xl max-h-[90vh] overflow-auto"
          :class="{
            'w-full max-w-sm': size === 'sm',
            'w-full max-w-md': size === 'md' || !size,
            'w-full max-w-2xl': size === 'lg',
          }"
        >
          <div
            v-if="title"
            class="flex items-center justify-between px-4 py-3 border-b"
          >
            <h3 class="text-lg font-semibold">{{ title }}</h3>
            <button
              @click="close"
              class="text-gray-400 hover:text-gray-600"
            >
              <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
          <div class="p-4">
            <slot />
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.2s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}
</style>
