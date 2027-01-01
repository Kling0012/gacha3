<script setup lang="ts">
// 浮かぶメニューの共通ラッパー: ネイティブ button（aria-expanded・aria-controls）とラベル付きパネル（role="group"）。
// リンク・検索欄・チェックボックスが混ざるため aria-haspopup="true" は付けない（WCAG 2.2 SC 4.1.2）。
import { ref } from 'vue'
import { useDisclosure } from '../composables/disclosure.ts'

defineProps<{
  label: string
  triggerClass?: string
  panelClass?: string
}>()

const root = ref<HTMLElement>()
const trigger = ref<HTMLButtonElement>()
const { open, panelId, toggle, close, onFocusOut } = useDisclosure({ root, trigger })

defineExpose({ open, close, toggle, trigger })
</script>

<template>
  <div ref="root" @focusout="onFocusOut">
    <button ref="trigger" type="button" :class="triggerClass" :aria-expanded="open" :aria-controls="panelId" @click="toggle">
      <slot name="trigger" :open="open" />
    </button>
    <div v-if="open" :id="panelId" :class="panelClass" role="group" :aria-label="label">
      <slot :open="open" :close="close" />
    </div>
  </div>
</template>
