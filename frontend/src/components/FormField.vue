<script setup lang="ts">
import { computed } from 'vue'
import Icon from './Icon.vue'

const props = defineProps<{
  id: string
  label?: string
  required?: boolean
  error?: string
  hint?: string
  hintId?: string
  errorId?: string
}>()

const resolvedErrorId = computed(() => props.errorId ?? `${props.id}-err`)
const resolvedHintId = computed(() => props.hintId ?? (props.hint ? `${props.id}-hint` : undefined))
const describedBy = computed(() => {
  const ids: string[] = []
  if (resolvedHintId.value) ids.push(resolvedHintId.value)
  if (props.error) ids.push(resolvedErrorId.value)
  return ids.length ? ids.join(' ') : undefined
})
</script>

<template>
  <div class="field">
    <label v-if="label" :for="id">{{ label }}<span v-if="required" class="req">必須</span></label>
    <slot :id="id" :described-by="describedBy" :invalid="!!error" :error-id="resolvedErrorId" />
    <p v-if="error" :id="resolvedErrorId" class="err" role="alert"><Icon name="alert" size="sm" /><span>{{ error }}</span></p>
    <span v-if="hint" :id="resolvedHintId" class="hint">{{ hint }}</span>
  </div>
</template>

<style scoped>
.field > label { display: flex; align-items: center; gap: var(--space-2); }
.req { font-size: var(--text-xs); font-weight: 600; color: var(--color-primary-text); }
</style>
