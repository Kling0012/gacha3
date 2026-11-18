<script setup lang="ts">
import { runToastAction, toastAction, toastText } from './toast.ts'
</script>

<template>
  <RouterView />
  <div class="sr-only" role="status" aria-live="polite">{{ toastText }}</div>
  <Transition name="fade">
    <div v-if="toastText" class="toast">
      <span aria-hidden="true">{{ toastText }}</span>
      <button v-if="toastAction" class="toast-btn" type="button" @click="runToastAction">{{ toastAction.label }}</button>
    </div>
  </Transition>
</template>
