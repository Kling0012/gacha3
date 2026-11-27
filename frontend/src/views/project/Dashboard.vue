<script setup lang="ts">
// ダッシュボード（設計案 6 章）: 数＋今日回した数・未開封の人・在庫切れ、各ページへの近道。
import { computed, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type Dashboard, type Project } from '../../api/index.ts'
import { errText, fmtBytes, num } from '../../components/account/util.ts'
import { dashTodos } from '../../domain/dashTodos.ts'
import { toast } from '../../toast.ts'

const props = defineProps<{ pid: number }>()
const project = ref<Project | null>(null)
const d = ref<Dashboard | null>(null)
const loadErr = ref<unknown>(null)
watch(() => props.pid, async () => {
  project.value = null; d.value = null; loadErr.value = null
  try { [project.value, d.value] = await Promise.all([api.getProject(props.pid), api.dashboard(props.pid)]) } catch (e) { loadErr.value = e }
}, { immediate: true })

// 対応が必要な物（数字から作る。0 件なら欄ごと出さない）
const todos = computed(() => (d.value ? dashTodos(props.pid, d.value) : []))

// 発注原価と利益（B-6）。1pt の円は配信者ごとに 1 つ、原価の所に畳んで置く
const yen = (v: number) => `${num(v)}円`
const rate = ref('')
const rateErr = ref('')
watch(d, (v) => { rate.value = v?.cost?.pt_yen_rate == null ? '' : String(v.cost.pt_yen_rate) })
async function saveRate() {
  rateErr.value = ''
  const v = rate.value.trim() === '' ? null : Number(rate.value)
  if (v != null && !(v > 0)) { rateErr.value = '0 より大きい数を入れてください'; return }
  try { await api.setPtYenRate(v); d.value = await api.dashboard(props.pid); toast(v == null ? '円換算を解除しました' : `1pt を ${v} 円に設定しました`) } catch (e) { rateErr.value = errText(e, '保存できませんでした') }
}
</script>

<template>
  <main id="main" class="page has-nav" tabindex="-1">
    <header class="bar">
      <h1>{{ project?.name ?? 'ダッシュボード' }}</h1>
      <div class="acts"><RouterLink class="btn primary" :to="`/p/${pid}/run`"><Icon name="play" size="sm" />ガチャを回す</RouterLink></div>
    </header>
    <LoadError v-if="loadErr" :error="loadErr" />
    <div v-else-if="!d" class="sk" style="height: 160px" aria-busy="true"><span class="sr-only">読み込み中</span></div>
    <div v-else class="stack">
      <section v-if="todos.length" class="todo" aria-labelledby="todo-h">
        <h2 id="todo-h">対応が必要</h2>
        <ul class="list">
          <li v-for="t in todos" :key="t.key">
            <RouterLink class="item" :to="t.to"><Icon :name="t.icon" /><span class="grow"><span class="title">{{ t.label }}</span></span><span class="cnt num">{{ t.count }}</span><span class="go">{{ t.action }}</span><Icon name="chevron" class="chev" /></RouterLink>
          </li>
        </ul>
      </section>
      <section class="stack" aria-labelledby="nums-h">
        <h2 id="nums-h">概要</h2>
        <ul class="nums">
          <li><RouterLink :to="`/p/${pid}/history`"><span class="k">今日の回数</span><span class="v num">{{ num(d.rolls_today) }}</span></RouterLink></li>
          <li><RouterLink :to="`/p/${pid}/history`"><span class="k">累計の回数</span><span class="v num">{{ num(d.rolls_total) }}<small> · {{ num(d.pt_total) }}pt</small></span></RouterLink></li>
          <li><RouterLink :to="`/p/${pid}/targets`"><span class="k">参加者</span><span class="v num">{{ num(d.listeners) }}<small v-if="d.unopened"> · 未開封 {{ num(d.unopened) }}</small></span></RouterLink></li>
          <li><RouterLink :to="`/p/${pid}/sets`"><span class="k">有効なガチャ</span><span class="v num">{{ num(d.sets.active ?? 0) }}<small v-if="d.sets.draft"> · 下書き {{ num(d.sets.draft) }}</small></span></RouterLink></li>
          <li><RouterLink to="/files"><span class="k">景品ファイル</span><span class="v num">{{ num(d.files) }}<small v-if="d.file_bytes"> · {{ fmtBytes(d.file_bytes) }}</small></span></RouterLink></li>
          <li><RouterLink to="/files"><span class="k">在庫切れ</span><span class="v num">{{ num(d.out_of_stock) }}</span></RouterLink></li>
          <li v-if="d.cost"><RouterLink to="/files"><span class="k">発注原価</span><span class="v num">{{ yen(d.cost.cost_yen) }}</span></RouterLink></li>
          <template v-if="d.cost?.sales_yen != null">
            <li><RouterLink :to="`/p/${pid}/history`"><span class="k">売上</span><span class="v num">{{ yen(d.cost.sales_yen) }}</span></RouterLink></li>
            <li><RouterLink :to="`/p/${pid}/history`"><span class="k">利益</span><span class="v num">{{ yen(d.cost.profit_yen!) }}</span></RouterLink></li>
            <li v-if="d.cost.margin != null"><RouterLink :to="`/p/${pid}/history`"><span class="k">利益率</span><span class="v num">{{ Math.round(d.cost.margin * 1000) / 10 }}%</span></RouterLink></li>
          </template>
        </ul>
      </section>
      <details v-if="d.cost" class="fold">
        <summary>pt の円換算<span class="val num">{{ d.cost.pt_yen_rate == null ? '未設定' : `1pt ${d.cost.pt_yen_rate}円` }}</span></summary>
        <div class="body">
          <form class="row end" novalidate @submit.prevent="saveRate">
            <label class="field">1pt<span class="unit"><input v-model="rate" class="pt" inputmode="decimal" autocomplete="off" :aria-invalid="!!rateErr" aria-describedby="rate-err" /><span>円</span></span></label>
            <button class="btn" type="submit">保存</button>
          </form>
          <p id="rate-err" class="err" role="alert"><template v-if="rateErr"><Icon name="alert" size="sm" />{{ rateErr }}</template></p>
        </div>
      </details>
    </div>
  </main>
</template>

<style scoped>
.nums { list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: var(--space-2); margin: 0; }
.nums a { display: grid; gap: 2px; padding: var(--space-3) var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); color: inherit; text-decoration: none; }
@media (hover: hover) and (pointer: fine) { .nums a:hover { border-color: var(--color-input); } }

.end { align-items: flex-end; }
.k { font-size: var(--text-sm); color: var(--color-muted-foreground); }

.v { font-size: var(--text-xl); font-weight: 700; }
.todo { display: grid; gap: var(--space-2); }
.todo .item { min-height: 52px; }
.todo .cnt { font-size: var(--text-lg); font-weight: 700; }
.todo .go { font-size: var(--text-sm); font-weight: 600; color: var(--color-primary-text); }
.v small { font-size: var(--text-sm); font-weight: 400; color: var(--color-muted-foreground); }
</style>
