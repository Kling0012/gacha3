<script setup lang="ts">
// ダッシュボード（設計案 6 章）: 数＋今日回した数・未開封の人・在庫切れ、各ページへの近道。
import { ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type Dashboard, type Project } from '../../api/index.ts'
import { fmtBytes, num } from '../../components/account/util.ts'

const props = defineProps<{ pid: number }>()
const project = ref<Project | null>(null)
const d = ref<Dashboard | null>(null)
const loadErr = ref<unknown>(null)
watch(() => props.pid, async () => {
  project.value = null; d.value = null; loadErr.value = null
  try { [project.value, d.value] = await Promise.all([api.getProject(props.pid), api.dashboard(props.pid)]) } catch (e) { loadErr.value = e }
}, { immediate: true })
</script>

<template>
  <main id="main" class="page has-nav" tabindex="-1">
    <header class="bar"><h1>{{ project?.name ?? 'ダッシュボード' }}</h1></header>
    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!d" class="sk" style="height: 160px" aria-busy="true"><span class="sr-only">読み込み中</span></div>
    <div v-else class="stack">
      <RouterLink class="btn primary big" :to="`/p/${pid}/run`"><Icon name="play" size="sm" />ガチャを回す</RouterLink>
      <ul class="nums" aria-label="数">
        <li><RouterLink :to="`/p/${pid}/history`"><span class="k">今日回した</span><span class="v num">{{ num(d.rolls_today) }}</span></RouterLink></li>
        <li><RouterLink :to="`/p/${pid}/history`"><span class="k">全部で</span><span class="v num">{{ num(d.rolls_total) }}<small> · {{ num(d.pt_total) }}pt</small></span></RouterLink></li>
        <li><RouterLink :to="`/p/${pid}/targets`"><span class="k">リスナー</span><span class="v num">{{ num(d.listeners) }}<small v-if="d.unopened"> · 未開封 {{ num(d.unopened) }}</small></span></RouterLink></li>
        <li><RouterLink :to="`/p/${pid}/sets`"><span class="k">ガチャ</span><span class="v num">{{ num(d.sets.active ?? 0) }}<small v-if="d.sets.draft"> · 下書き {{ num(d.sets.draft) }}</small></span></RouterLink></li>
        <li><RouterLink :to="`/p/${pid}/files`"><span class="k">景品ファイル</span><span class="v num">{{ num(d.files) }}<small v-if="d.file_bytes"> · {{ fmtBytes(d.file_bytes) }}</small></span></RouterLink></li>
        <li><RouterLink :to="`/p/${pid}/files`"><span class="k">在庫切れ</span><span class="v num">{{ num(d.out_of_stock) }}</span></RouterLink></li>
      </ul>
    </div>
  </main>
</template>

<style scoped>
.nums { list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: var(--space-2); margin: 0; }
.nums a { display: grid; gap: 2px; padding: var(--space-3) var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); color: inherit; text-decoration: none; }
@media (hover: hover) and (pointer: fine) { .nums a:hover { border-color: var(--color-input); } }

.k { font-size: var(--text-sm); color: var(--color-muted-foreground); }

.v { font-size: var(--text-xl); font-weight: 700; }
.v small { font-size: var(--text-sm); font-weight: 400; color: var(--color-muted-foreground); }
</style>
