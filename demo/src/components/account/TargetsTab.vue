<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Icon from '../Icon.vue'
import { api, type Target } from '../../api/index.ts'
import { copyText, toast } from '../../toast.ts'
import { dateText, errText, num } from './util.ts'

const props = defineProps<{ pid: number }>()
const all = ref<Target[] | null>(null)
const lastRoll = ref(new Map<number, string>())
const q = ref('')
const name = ref('')
const error = ref('')
const busy = ref(false)

onMounted(async () => {
  try {
    const [ts, h] = await Promise.all([api.listTargets(props.pid, true), api.history(props.pid, { page_size: 200 })])
    all.value = ts
    for (const r of h.items) if (!lastRoll.value.has(r.target_id)) lastRoll.value.set(r.target_id, r.rolled_at)
  } catch (e) { all.value = []; toast(errText(e, 'リスナーを読めませんでした')) }
})
const active = computed(() => (all.value ?? []).filter((t) => !t.is_archived))
const archived = computed(() => (all.value ?? []).filter((t) => t.is_archived))
const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return s ? active.value.filter((t) => t.name.toLowerCase().includes(s)) : active.value
})
// 景品があって、最後に引いた後に受け取りページを開いていない
const unopened = (t: Target) => {
  if (!t.prize_count) return false
  const r = lastRoll.value.get(t.id)
  return !t.receive_last_opened_at || (!!r && t.receive_last_opened_at < r)
}

async function add() {
  error.value = ''
  if (!name.value.trim()) { error.value = '名前を入れてください'; return }
  busy.value = true
  try { const t = await api.createTarget(props.pid, name.value); all.value = [t, ...(all.value ?? [])]; name.value = ''; toast(`${t.name} を足しました`) } catch (e) { error.value = errText(e, '足せませんでした') } finally { busy.value = false }
}
async function copy(t: Target) {
  toast(t.dl_url && (await copyText(t.dl_url)) ? '受け取りリンクをコピーしました' : 'コピーできませんでした')
}
</script>

<template>
  <section class="section" aria-labelledby="tg-h">
    <h2 id="tg-h" class="sr-only">リスナー</h2>
    <label v-if="active.length > 8" class="field">探す<input v-model="q" type="search" autocomplete="off" /></label>
    <ul v-if="all == null" class="list" aria-busy="true" aria-label="読み込み中"><li v-for="i in 3" :key="i" class="item"><span class="sk" /></li></ul>
    <ul v-else-if="shown.length" class="list">
      <li v-for="t in shown" :key="t.id" class="tg">
        <RouterLink class="item grow" :to="`/p/${pid}/t/${t.id}`">
          <span class="grow"><span class="title">{{ t.name }}</span>
            <span class="sub num">景品 {{ num(t.prize_count) }} · {{ num(t.total_pt_spent) }}pt · {{ dateText(t.created_at) }}</span></span>
          <span v-if="unopened(t)" class="badge">未開封</span>
        </RouterLink>
        <button class="btn icon quiet" type="button" :aria-label="`${t.name} の受け取りリンクをコピー`" @click="copy(t)"><Icon name="link" /></button>
      </li>
    </ul>
    <div v-else-if="!q" class="empty"><Icon name="users" /><p>リスナーがいません</p></div>
    <p v-else class="small muted">見つかりません</p>

    <form class="row end" novalidate @submit.prevent="add">
      <label class="field grow">リスナーを足す
        <input v-model="name" maxlength="40" autocomplete="off" enterkeyhint="done" :aria-invalid="!!error" aria-describedby="tg-err" @input="error = ''" />
      </label>
      <button class="btn" type="submit" :disabled="busy">足す</button>
    </form>
    <p id="tg-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>

    <details v-if="archived.length" class="fold arch">
      <summary>アーカイブ済み<span class="val num">{{ archived.length }} 人</span></summary>
      <ul class="list body-list">
        <li v-for="t in archived" :key="t.id" class="item">
          <span class="grow"><span class="title">{{ t.archived_name ?? t.name }}</span>
            <span class="sub num">景品 {{ num(t.prize_count) }}<template v-if="t.archived_at"> · {{ dateText(t.archived_at) }} にアーカイブ</template></span></span>
        </li>
      </ul>
    </details>
  </section>
</template>

<style scoped>
.tg { display: flex; align-items: center; gap: var(--space-1); padding-right: var(--space-2); }
.tg .item { min-width: 0; }
.end { align-items: flex-end; }
.sk { display: block; height: 16px; width: 50%; }
.arch { border-radius: var(--radius-lg); margin-top: var(--space-4); }
.body-list { border-radius: 0; border-left: 0; border-right: 0; border-bottom: 0; }
</style>
