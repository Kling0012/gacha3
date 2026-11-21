<script setup lang="ts">
// 好きな物と交換の天井で、景品が決まっていない分（交換待ち）。リスナーごとに景品を選ぶ → 受け取りページに入る。
import { computed, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import { api, type GachaPrize, type PityGrant, type Target } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText } from './util.ts'

const props = defineProps<{ pid: number; sid: number; prizes: GachaPrize[]; targets: Target[]; stamp: unknown }>()
const emit = defineEmits<{ chosen: [] }>()
const list = ref<PityGrant[]>([])
const pick = ref<Record<number, number | ''>>({})
const busy = ref(false)

const choices = computed(() => props.prizes.filter((p) => !p.is_lose))
const nameOf = (tid: number) => props.targets.find((t) => t.id === tid)?.name ?? 'リスナー'
async function load() { try { list.value = await api.pityGrants(props.pid, props.sid) } catch { list.value = [] } }
watch(() => [props.sid, props.stamp], load, { immediate: true })

async function choose(g: PityGrant) {
  const prize = pick.value[g.id]
  if (!prize) { toast('景品を選んでください'); return }
  busy.value = true
  try { await api.choosePityGrant(props.pid, props.sid, g.id, prize); toast(`${nameOf(g.target_id)} さんに渡しました`); await load(); emit('chosen') }
  catch (e) { toast(errText(e, '渡せませんでした')) } finally { busy.value = false }
}
</script>

<template>
  <section v-if="list.length" class="section" aria-labelledby="pc-h">
    <h2 id="pc-h">交換待ち <span class="num muted">{{ list.length }}</span></h2>
    <ul class="list">
      <li v-for="g in list" :key="g.id" class="item">
        <span class="who title">{{ nameOf(g.target_id) }}</span>
        <select v-model="pick[g.id]" class="grow" :aria-label="`${nameOf(g.target_id)} さんに渡す景品`">
          <option value="" disabled>景品を選ぶ</option>
          <option v-for="p in choices" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
        <button class="btn" type="button" :disabled="busy || !pick[g.id]" @click="choose(g)"><Icon name="check" size="sm" />渡す</button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.who { flex: none; max-width: 30%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
select { min-width: 0; }
</style>
