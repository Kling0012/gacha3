<script setup lang="ts">
import { onMounted, ref } from 'vue'
import BackLink from '../components/BackLink.vue'
import Icon from '../components/Icon.vue'
import LoadError from '../components/account/LoadError.vue'
import { api, type PublicProject } from '../api/index.ts'
import { num } from '../components/account/util.ts'

const items = ref<PublicProject[] | null>(null)
const loadErr = ref<unknown>(null)
const q = ref('')
let timer = 0
async function load() {
  try { items.value = await api.publicProjects(q.value.trim() || undefined) } catch (e) { loadErr.value = e }
}
onMounted(load)
function onInput() { clearTimeout(timer); timer = window.setTimeout(load, 300) }
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/" label="トップへ" />
      <h1>公開中のプロジェクト</h1>
    </header>
    <label class="field"><span class="sr-only">プロジェクトを探す</span>
      <input v-model="q" type="search" placeholder="名前で探す" autocomplete="off" @input="onInput" />
    </label>
    <LoadError v-if="loadErr" :error="loadErr" />
    <ul v-else-if="items?.length" class="list section">
      <li v-for="p in items" :key="p.id">
        <component :is="p.is_public ? 'RouterLink' : 'div'" class="item" :to="p.is_public ? `/pp/${p.id}` : undefined">
          <span class="grow"><span class="title">{{ p.name }}</span>
            <span class="sub num">ガチャ {{ num(p.gacha_set_count) }} · メンバー {{ num(p.target_count) }}<template v-if="p.description"> · {{ p.description }}</template></span></span>
          <Icon v-if="p.is_public" name="chevron" />
        </component>
      </li>
    </ul>
    <div v-else-if="items" class="empty section"><Icon name="folder" /><p>見つかりません</p></div>
  </main>
</template>
