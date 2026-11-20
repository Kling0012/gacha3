<script setup lang="ts">
import { RouterView } from 'vue-router'
import ToastContainer from '@/components/common/ToastContainer.vue'
import { useCtrlEnterConfirm } from '@/composables/useCtrlEnterConfirm'

useCtrlEnterConfirm()
</script>

<template>
  <div class="min-h-screen bg-gray-100">
    <RouterView />
    <ToastContainer />
  </div>
</template>
