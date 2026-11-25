<script setup lang="ts">
// 人ごとの受け取りリンク（D2）: その人の全部のプロジェクトの景品を 1 つの一覧に（各プロジェクトのリンクは別に生きている）。
import { ref, watch } from 'vue'
import Icon from '../components/Icon.vue'
import MergedPrizes from '../components/MergedPrizes.vue'
import AdSlot from '../components/AdSlot.vue'
import { themeStyle, type PageTheme } from '../domain/theme.ts'
import { api, ApiError, type MyLink } from '../api/index.ts'
import { errorAdOff } from '../domain/ads.ts'

const props = defineProps<{ token: string }>()
const data = ref<{ name: string; streamer_name: string | null; links: MyLink[]; ads?: boolean; theme?: PageTheme } | null>(null)
const error = ref('')
const errStatus = ref<number | null>(null)
watch(() => props.token, async (t) => {
  data.value = null; error.value = ''; errStatus.value = null
  try { data.value = await api.personLinks(t) } catch (e) { error.value = e instanceof ApiError ? e.message : '読み込めませんでした'; errStatus.value = e instanceof ApiError ? e.status : null }
}, { immediate: true })
</script>

<template>
  <div class="themed" :style="themeStyle(data?.theme)">
  <main id="main" class="page recv" tabindex="-1">
    <div v-if="error" class="empty"><Icon name="alert" /><h1>{{ error }}</h1><p class="muted small">配信者さんに新しいリンクをもらってください</p><AdSlot name="empty" :off="errorAdOff(null, errStatus)" /></div>
    <template v-else-if="data">
      <header class="head">
        <p v-if="data.streamer_name" class="muted small">{{ data.streamer_name }}</p>
        <h1>{{ data.name }} さんの景品</h1>
        <p class="muted small num">{{ data.links.length }} プロジェクト</p>
      </header>
      <MergedPrizes v-if="data.links.length" :links="data.links" />
      <div v-else class="empty"><Icon name="inbox" /><p class="muted">まだ景品がありません</p><AdSlot name="empty" :off="data.ads === false" /></div>
      <AdSlot v-if="data.links.length" name="end" :off="data.ads === false" />
    </template>
    <div v-else class="sk" style="height: 120px" aria-busy="true"><span class="sr-only">読み込み中</span></div>
    <footer class="foot small"><RouterLink to="/">ガチャボックスで作られています</RouterLink></footer>
  </main>
  </div>
</template>

<style scoped>
.recv { display: grid; gap: var(--space-4); align-content: start; }
.head { display: grid; gap: 2px; padding-top: var(--space-6); }
.foot { text-align: center; padding: var(--space-6) 0; }
</style>
