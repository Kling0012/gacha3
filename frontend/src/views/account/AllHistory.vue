<script setup lang="ts">
// 全部のイベントの履歴（2026-11-28 の新しいデザインの上のバーの「履歴」）。直す・開くはイベントの履歴で行うので、行はそこへ移る
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type DrawSummary, type GlobalDrawRow, type Project } from '../../api/index.ts'
import { rollsText } from '../../domain/historyDraws.ts'
import { toast } from '../../toast.ts'
import { errText, num, timeText } from '../../components/account/util.ts'

const PAGE = 50
const projects = ref<Project[]>([])
const pid = ref('')
const word = ref('')
const rows = ref<GlobalDrawRow[] | null>(null)
const summary = ref<DrawSummary | null>(null)
const total = ref(0)
const page = ref(1)
const pages = ref(0)
const busy = ref(false)
const loadErr = ref<unknown>(null)
let seq = 0

// 選べるのはアーカイブしていないイベント（サーバーもアーカイブしたイベントの履歴は返さない）
const active = computed(() => projects.value.filter((p) => p.status === 'active'))
async function load(more = false) {
  const my = ++seq
  busy.value = true
  if (!more) loadErr.value = null
  try {
    const r = await api.allHistoryDraws({ project_id: pid.value ? Number(pid.value) : undefined, q: word.value.trim() || undefined, page: more ? page.value + 1 : 1, page_size: PAGE })
    if (my !== seq) return
    rows.value = more ? [...(rows.value ?? []), ...r.items] : r.items
    summary.value = r.summary; total.value = r.total; page.value = r.page; pages.value = r.pages
  } catch (e) { if (my === seq) { if (more) toast(errText(e, '履歴を読めませんでした')); else loadErr.value = e } } finally { if (my === seq) busy.value = false }
}
onMounted(async () => {
  void load()
  // 絞り込みの選択肢だけ。読めなくても全部のイベントの履歴は出せる
  try { projects.value = await api.myProjects() } catch (e) { toast(errText(e, 'イベントの一覧を読めませんでした')) }
})
watch(pid, () => void load())
let timer: ReturnType<typeof setTimeout> | undefined
watch(word, () => { clearTimeout(timer); timer = setTimeout(() => void load(), 300) })
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="ph">
      <div class="ph-t">
        <h1>履歴</h1>
        <p class="ph-lead">全部のイベントの引いた記録。新しい順</p>
      </div>
    </header>

    <div class="card toolbar" role="search" aria-label="履歴の絞り込み">
      <label class="field">イベント
        <select v-model="pid"><option value="">すべて</option><option v-for="p in active" :key="p.id" :value="String(p.id)">{{ p.name }}</option></select>
      </label>
      <label class="field">検索<input v-model="word" type="search" placeholder="景品・参加者・ガチャの名前" autocomplete="off" enterkeyhint="search" /></label>
    </div>

    <LoadError v-if="loadErr" :error="loadErr" />
    <section v-else class="section" aria-labelledby="ah-h">
      <h2 id="ah-h" class="sr-only">引いた記録</h2>
      <p v-if="summary" class="small muted num" role="status">{{ num(summary.draw_count) }} 回 · {{ num(summary.roll_count) }} 連<template v-if="summary.pt_total"> · {{ num(summary.pt_total) }} pt</template></p>
      <ul v-if="rows == null" class="list" aria-busy="true" aria-label="読み込み中">
        <li v-for="i in 3" :key="i" class="item"><span class="grow"><span class="sk l1" /><span class="sk l2" /></span></li>
      </ul>
      <div v-else-if="!rows.length" class="empty"><Icon name="history" /><p>{{ pid || word.trim() ? '該当なし' : '履歴なし' }}</p></div>
      <template v-else>
        <ul class="list">
          <li v-for="d in rows" :key="`${d.project_id}-${d.key}`">
            <component :is="d.project_id != null ? RouterLink : 'div'" class="item" :to="d.project_id != null ? `/p/${d.project_id}/history` : undefined">
              <span class="grow"><span class="title">{{ d.target_name }}<span v-if="d.target_archived" class="badge arc">アーカイブ</span></span>
                <span class="sub num"><time :datetime="d.at">{{ timeText(d.at) }}</time> · {{ d.project_name }} · {{ d.gacha_set_name }} · {{ rollsText(d) }}<template v-if="d.pt"> · {{ num(d.pt) }} pt</template></span></span>
              <span v-if="d.voided" class="badge">取り消し</span>
              <Icon v-if="d.project_id != null" name="chevron" size="sm" class="chev" />
            </component>
          </li>
        </ul>
        <div v-if="page < pages" class="more">
          <span class="small muted num" role="status">{{ num(rows.length) }} / {{ num(total) }} 件</span>
          <button class="btn" type="button" :disabled="busy" @click="load(true)">さらに表示</button>
        </div>
      </template>
    </section>
  </main>
</template>

<style scoped>
.section { padding-top: var(--space-4); }
.sk { display: block; height: 14px; }
.l1 { width: 40%; margin-bottom: 6px; }
.l2 { width: 70%; }
.arc { margin-left: var(--space-2); }
.more { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2); margin-top: var(--space-3); }
</style>
