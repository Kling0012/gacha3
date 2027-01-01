<script setup lang="ts">
import Icon from './Icon.vue'
import type { SaveState } from '../composables/saveStatus.ts'

defineProps<{
  status: SaveState
  errorText?: string
}>()
</script>

<template>
  <span class="save-st-wrap">
    <span class="save-st small muted" :class="{ saved: status === 'saved' }" aria-live="polite" aria-atomic="true">
      {{ status === 'saving' ? '保存中…' : status === 'saved' ? '保存しました' : '' }}
    </span>
    <span class="save-st err" role="alert">
      <template v-if="status === 'error'"><Icon name="alert" size="sm" />{{ errorText || '保存できませんでした' }}</template>
    </span>
  </span>
</template>
