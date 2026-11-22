<script setup lang="ts">
// 短い受け取りリンク /s/:code → 長いリンク（/dl/… か /dl/all/…）へ置き換える
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AdSlot from '../components/AdSlot.vue'
import Icon from '../components/Icon.vue'
import { api, ApiError } from '../api/index.ts'

const props = defineProps<{ code: string }>()
const router = useRouter()
const error = ref('')

watch(() => props.code, async (c) => {
  error.value = ''
  try {
    await router.replace(await api.resolveShort(c))
  } catch (e) {
    error.value = e instanceof ApiError && e.status === 429 ? e.message : 'このリンクは無効化されています'
  }
}, { immediate: true })
</script>

<template>
  <main id="main" class="page recv" tabindex="-1">
    <template v-if="error">
      <div class="empty">
        <Icon name="alert" />
        <h1>{{ error }}</h1>
        <p class="muted small">配信者さんに新しいリンクをもらってください</p>
      </div>
      <AdSlot name="empty" />
    </template>
    <template v-else>
      <div class="head" aria-busy="true"><h1 class="sr-only">読み込み中</h1></div>
      <AdSlot name="wait" />
    </template>
  </main>
</template>

<style scoped>
.recv { display: grid; gap: var(--space-4); align-content: start; }
</style>
