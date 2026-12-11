<script setup lang="ts">
import { onMounted, ref } from 'vue'
import PubShell from '../components/PubShell.vue'
import Icon from '../components/Icon.vue'
import LoadError from '../components/account/LoadError.vue'
import { api, type PublicProject } from '../api/index.ts'
import { num } from '../components/account/util.ts'

const items = ref<PublicProject[] | null>(null)
const loadErr = ref<unknown>(null)
const q = ref('')
let timer = 0
let seq = 0
async function load() {
  loadErr.value = null
  const my = ++seq
  try { const v = await api.publicProjects(q.value.trim() || undefined); if (my === seq) items.value = v } catch (e) { if (my === seq) loadErr.value = e }
}
onMounted(load)
function onInput() { clearTimeout(timer); timer = window.setTimeout(load, 300) }
</script>

<template>
  <PubShell>
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish up" to="/"><Icon name="back" size="sm" />トップへ</RouterLink>
        <h1>公開中のイベント</h1>
        <p class="ph-lead">配信者が公開しているガチャと抽選の記録を確認できます。</p>
      </div>
    </header>
    <div class="stack">
      <label class="field pub-q">イベントを検索
        <input v-model="q" type="search" placeholder="名前で検索" autocomplete="off" enterkeyhint="search" @input="onInput" />
      </label>
      <LoadError v-if="loadErr" :error="loadErr" />
      <ul v-else-if="items?.length" class="grid-cards">
        <li v-for="p in items" :key="p.id">
          <component :is="p.is_public ? 'RouterLink' : 'div'" class="card pcard" :to="p.is_public ? `/pp/${p.id}` : undefined">
            <span class="pcard-name">{{ p.name }}</span>
            <span class="small num">ガチャ {{ num(p.gacha_set_count) }} · 参加者 {{ num(p.target_count) }}</span>
            <span v-if="p.description" class="small muted desc">{{ p.description }}</span>
          </component>
        </li>
      </ul>
      <div v-else-if="items" class="card empty"><Icon name="search" /><p class="small muted">{{ q.trim() ? `「${q.trim()}」に当てはまるイベントはありません。` : '公開中のイベントはありません。' }}</p></div>
    </div>
  </PubShell>
</template>
