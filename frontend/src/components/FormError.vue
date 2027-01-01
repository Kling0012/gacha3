<script setup lang="ts">
import Icon from './Icon.vue'

defineProps<{ errorId: string; message: string }>()
</script>

<template>
  <p :id="errorId" class="err" role="alert"><template v-if="message"><Icon name="alert" size="sm" />{{ message }}</template></p>
</template>
