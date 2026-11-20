<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../Icon.vue'
import { api, type GachaSet } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText, num, price } from './util.ts'

const props = defineProps<{ pid: number }>()
const router = useRouter()
const sets = ref<GachaSet[] | null>(null)
const busy = ref(false)

onMounted(async () => {
  try { sets.value = await api.listSets(props.pid) } catch (e) { sets.value = []; toast(errText(e, 'ガチャを読めませんでした')) }
})
async function create() {
  busy.value = true
  try { const s = await api.createSet(props.pid, { name: '新しいガチャ' }); router.push(`/p/${props.pid}/g/${s.id}`) } catch (e) { toast(errText(e, '作れませんでした')) } finally { busy.value = false }
}
</script>

<template>
  <section class="section" aria-labelledby="sets-h">
    <h2 id="sets-h" class="sr-only">ガチャ</h2>
    <ul v-if="sets == null" class="list" aria-busy="true" aria-label="読み込み中"><li v-for="i in 2" :key="i" class="item"><span class="sk" /></li></ul>
    <ul v-else-if="sets.length" class="list">
      <li v-for="s in sets" :key="s.id" class="gacha">
        <RouterLink class="item grow" :to="`/p/${pid}/g/${s.id}`">
          <span class="grow">
            <span class="title">{{ s.name }}</span>
            <span class="sub num">{{ price(s) }} · 景品 {{ s.prizes.length }}<template v-if="s.roll_count"> · {{ num(s.roll_count) }}回</template></span>
          </span>
        </RouterLink>
        <RouterLink class="btn primary run" :to="`/p/${pid}/g/${s.id}/run`" :aria-label="`${s.name} を回す`"><Icon name="play" size="sm" />回す</RouterLink>
      </li>
    </ul>
    <div v-else class="empty"><Icon name="box" /><p>ガチャがありません</p></div>
    <button v-if="sets" class="btn block" :class="{ primary: !sets.length }" type="button" :disabled="busy" @click="create"><Icon name="plus" size="sm" />新しく作る</button>
  </section>
</template>

<style scoped>
.gacha { display: flex; align-items: center; gap: var(--space-2); padding-right: var(--space-3); }
.gacha .item { flex: 1; min-width: 0; }
.run { flex: none; padding: 0 var(--space-4); }
.sk { display: block; height: 16px; width: 60%; }
</style>
