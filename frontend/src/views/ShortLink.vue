<script setup lang="ts">
// 短い受け取りリンク /s/:code → 長いリンク（/dl/… か /dl/all/…）へ置き換える
// 見た目は mock の viewShort: 真ん中のカードに読み込み中の印と開いているアドレス
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AdSlot from '../components/AdSlot.vue'
import Icon from '../components/Icon.vue'
import { api, ApiError } from '../api/index.ts'
import { errorAdOff } from '../domain/ads.ts'

const props = defineProps<{ code: string }>()
const router = useRouter()
const error = ref('')
const errStatus = ref<number | null>(null)
const url = computed(() => `${location.origin}/s/${props.code}`)

watch(() => props.code, async (c) => {
  error.value = ''
  errStatus.value = null
  try {
    await router.replace(await api.resolveShort(c))
  } catch (e) {
    error.value = e instanceof ApiError && e.status === 429 ? e.message : e instanceof ApiError && e.status === 410 ? '受け取りの期限が切れました' : 'このリンクは無効化されています'
    errStatus.value = e instanceof ApiError ? e.status : null
  }
}, { immediate: true })
</script>

<template>
  <div class="pub">
    <main id="main" class="auth" tabindex="-1">
      <template v-if="error">
        <div class="card empty">
          <Icon name="alert" />
          <h1 class="sl-h">{{ error }}</h1>
          <p class="muted small">配信者に新しいリンクの発行を依頼してください。</p>
        </div>
        <AdSlot name="empty" variant="banner" :off="errorAdOff(null, errStatus)" />
      </template>
      <div v-else class="card">
        <div class="card-b sl" role="status">
          <span class="spin" aria-hidden="true" />
          <h1 class="sl-h">受け取りページを読み込み中</h1>
          <p class="small muted num sl-url">{{ url }}</p>
        </div>
      </div>
    </main>
  </div>
</template>

<style scoped>
.sl { display: grid; gap: var(--space-4); justify-items: center; text-align: center; }
.sl-h { font-size: var(--text-xl); line-height: 1.4; }
.sl-url { overflow-wrap: anywhere; }
.spin { width: 32px; height: 32px; border: 3px solid var(--color-border); border-top-color: var(--color-primary); border-radius: 50%; animation: sl-spin 1s linear infinite; }
@keyframes sl-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .spin { animation: none; } }
</style>
