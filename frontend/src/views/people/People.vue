<script setup lang="ts">
// 参加者（すべてのイベントで共通の名簿、D1）。新しいデザインのモック（2026-11-28）の「参加者」の形: 見出し・追加のカード・名簿のカード。
// 同じ名前の人は並ぶだけで、まとめるのは人の画面から配信者が選ぶ。
import { computed, onMounted, ref } from 'vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type Person } from '../../api/index.ts'
import { nameKey, sameName, searchNames } from '../../domain/names.ts'
import { errText, num } from '../../components/account/util.ts'
import { fromLocalInput, localInput, shortText } from '../../domain/ptEntries.ts'
import type { PtBulkResult } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { useBusyGuard } from '../../composables/actState.ts'

const people = ref<Person[] | null>(null)
const archived = ref<Person[]>([])
const projects = ref(new Map<number, string>())
const loadErr = ref<unknown>(null)
const q = ref('')
const sort = ref<'name' | 'left' | 'pt' | 'new'>('name')
// 参加したイベントで絞る（'' はすべて）
const ev = ref('')

async function load() {
  loadErr.value = null
  try {
    const [all, ps] = await Promise.all([api.listPeople(true), api.myProjects()])
    people.value = all.filter((p) => !p.is_archived); archived.value = all.filter((p) => p.is_archived)
    projects.value = new Map(ps.map((p) => [p.id, p.name]))
  } catch (e) { loadErr.value = e }
}
onMounted(load)

// 足す（2026-11-22）: 名前だけで共通の名簿に。どのイベントにも参加させない。同じ名前の人がいれば止めてその人を開けるようにする
const newName = ref('')
const addErr = ref('')
const adding = ref(false)
const samePerson = computed(() => (nameKey(newName.value) ? sameName(people.value ?? [], newName.value) : null))
async function add() {
  addErr.value = ''
  if (!nameKey(newName.value)) { addErr.value = '名前を入力してください'; return }
  if (samePerson.value) { addErr.value = `「${samePerson.value.name}」さんと同じ名前の参加者がいます`; return }
  adding.value = true
  try {
    const p = await api.createPerson(newName.value)
    people.value = [p, ...(people.value ?? [])]; newName.value = ''
    toast(`${p.name} さんを追加しました`)
  } catch (e) { addErr.value = errText(e, '追加できませんでした') } finally { adding.value = false }
}

// まとめて記録（A-3）: 1 行「名前 pt」。名前は検索と同じ比べ方でサーバーが当てる。当たらない行は記録せず行ごとに出す
const bulkText = ref('')
const bulkAt = ref(localInput())
const bulkMemo = ref('')
const bulkBusy = ref(false)
const bulkRes = ref<PtBulkResult | null>(null)
async function addBulk() {
  const when = fromLocalInput(bulkAt.value)
  if (!bulkText.value.trim() || !when) return
  bulkBusy.value = true
  try {
    const r = await api.ptBulk({ text: bulkText.value, occurred_at: when, memo: bulkMemo.value.trim() || null })
    bulkRes.value = r
    if (r.added.length) toast(`${num(r.added.length)} 件を記録しました`)
    // 記録できなかった行だけ欄に残す（直してもう一度押せる）
    const bad = new Set(r.errors.map((e) => e.line))
    bulkText.value = bulkText.value.split(/\r?\n/).filter((_, i) => bad.has(i + 1)).join('\n')
    await load()
  } catch (e) { toast(errText(e, '記録できませんでした')) } finally { bulkBusy.value = false }
}

const evOptions = computed(() => [...projects.value.entries()].map(([id, name]) => ({ id, name })))
const shown = computed(() => {
  const list = (people.value ?? []).filter((p) => !ev.value || p.project_ids.includes(Number(ev.value)))
  const hit = nameKey(q.value) ? searchNames(list, q.value) : [...list]
  if (sort.value === 'pt') hit.sort((a, b) => b.total_pt_spent - a.total_pt_spent)
  else if (sort.value === 'left') hit.sort((a, b) => b.pt_balance - a.pt_balance)
  else if (sort.value === 'new') hit.sort((a, b) => b.id - a.id)
  else if (!nameKey(q.value)) hit.sort((a, b) => nameKey(a.name).localeCompare(nameKey(b.name), 'ja'))
  return hit
})
const evName = computed(() => (ev.value ? projects.value.get(Number(ev.value)) ?? '' : ''))
// 1 つのイベントだけならその名前、2 つ以上は数
const where = (p: Person) => (p.project_ids.length > 1 ? `${num(p.project_ids.length)} イベント` : projects.value.get(p.project_ids[0]) ?? '')
const { isBusy, guard } = useBusyGuard()
async function restore(p: Person) {
  await guard(`restore-${p.id}`, async () => {
    try { await api.restorePerson(p.id); toast(`${p.name} さんを戻しました`); await load() } catch (e) { toast(errText(e, '戻せませんでした')) }
  })
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="ph">
      <div class="ph-t">
        <h1>参加者</h1>
        <p class="ph-lead"><template v-if="people">{{ num(people.length) }} 人。</template>すべてのイベントで共通の名簿です。名前を押すと、その人の参加したイベント・抽選の記録・pt の記録がすべて確認できます。</p>
      </div>
    </header>
    <LoadError v-if="loadErr" :error="loadErr" @retry="load" />
    <div v-else class="pe-stack">
      <section class="card" aria-labelledby="add-h">
        <div class="card-h"><h2 id="add-h">参加者を追加</h2></div>
        <form class="card-b add" novalidate @submit.prevent="add">
          <label class="field" for="new-m">名前</label>
          <p id="new-m-hint" class="hint">追加した人は、どのイベントの「ガチャ実行」画面でも選べます。</p>
          <div class="add-row">
            <input id="new-m" v-model="newName" maxlength="40" autocomplete="off" enterkeyhint="done" :aria-invalid="!!addErr" aria-describedby="new-m-hint add-err" @input="addErr = ''" />
            <button class="btn primary" type="submit" :disabled="adding"><Icon name="plus" size="sm" />追加</button>
          </div>
          <p id="add-err" class="err" role="alert"><template v-if="addErr"><Icon name="alert" size="sm" />{{ addErr }}<RouterLink v-if="samePerson" class="open" :to="`/listeners/${samePerson.id}`">{{ samePerson.name }} さんを開く</RouterLink></template></p>
        </form>
        <details class="bulk">
          <summary><Icon name="list" size="sm" />pt をまとめて記録</summary>
          <form class="bulk-b" novalidate @submit.prevent="addBulk">
            <label class="field">1 行に名前と pt<textarea v-model="bulkText" rows="5" autocomplete="off" spellcheck="false" /></label>
            <div class="bulk-row">
              <label class="field at">日時<input v-model="bulkAt" type="datetime-local" required /></label>
              <label class="field memo">メモ<input v-model="bulkMemo" maxlength="200" autocomplete="off" /></label>
              <button class="btn" type="submit" :disabled="bulkBusy || !bulkText.trim()">記録する</button>
            </div>
            <div role="status"><ul v-if="bulkRes && (bulkRes.errors.length || bulkRes.short.length)" class="small bulk-out">
              <li v-for="e in bulkRes.errors" :key="`e${e.line}`" class="err"><Icon name="alert" size="sm" /><span class="num">{{ e.line }} 行目</span> {{ e.text }} · {{ e.reason }}</li>
              <li v-for="x in bulkRes.short" :key="`s${x.listener_id}`" class="muted">{{ x.name }} · {{ shortText(x.short) }}</li>
            </ul></div>
          </form>
        </details>
      </section>

      <section class="card" aria-labelledby="ml-h">
        <div class="card-h"><h2 id="ml-h">名簿</h2><span v-if="people" class="pe-count">{{ num(people.length) }} 人</span></div>
        <div class="toolbar" role="search" aria-label="名簿の絞り込み">
          <label class="field">名前で検索<input v-model="q" type="search" autocomplete="off" enterkeyhint="search" /></label>
          <label class="field sort">並べ替え
            <select v-model="sort"><option value="name">名前順</option><option value="left">残り pt の多い順</option><option value="pt">使った pt の多い順</option><option value="new">追加した日の新しい順</option></select>
          </label>
          <label class="field sort">参加したイベント
            <select v-model="ev"><option value="">すべてのイベント</option><option v-for="p in evOptions" :key="p.id" :value="String(p.id)">{{ p.name }}</option></select>
          </label>
        </div>
        <ul v-if="people == null" class="pe-rows" aria-busy="true" aria-label="読み込み中"><li v-for="i in 3" :key="i"><span class="pe-main"><span class="pe-sk w40" /><span class="pe-sk w70" /></span></li></ul>
        <ul v-else-if="shown.length" class="pe-rows">
          <li v-for="p in shown" :key="p.id" class="pe-rowbtn">
            <RouterLink class="pe-link" :to="`/listeners/${p.id}`">
              <span class="pe-main"><span class="pe-title">{{ p.name }} さん</span>
                <span class="pe-sub num"><template v-if="p.project_ids.length">{{ where(p) }} · </template><template v-else>まだどのイベントにも参加していません · </template>使った {{ num(p.total_pt_spent) }}pt · 残り {{ num(p.pt_balance) }}pt</span></span>
              <span v-if="p.discord_channel_id" class="pe-tag">Discord</span>
              <Icon name="chevron" size="sm" />
            </RouterLink>
          </li>
        </ul>
        <div v-else-if="!people.length" class="pe-empty"><Icon name="users" /><p class="small muted">まだ参加者がいません。上の欄から追加するか、ガチャ実行画面でその場で追加できます。</p></div>
        <div v-else class="card-b"><p class="small muted">{{ nameKey(q) ? `「${q.trim()}」に当てはまる参加者はいません。` : 'この絞り込みに当てはまる参加者はいません。' }}<template v-if="evName"> 今は「{{ evName }}」に参加した人だけを出しています。</template></p></div>
      </section>

      <section v-if="archived.length" class="card" aria-labelledby="ar-h">
        <div class="card-h"><h2 id="ar-h">アーカイブした参加者</h2><span class="pe-count">{{ num(archived.length) }} 人</span></div>
        <ul class="pe-rows">
          <li v-for="p in archived" :key="p.id">
            <span class="pe-main"><RouterLink class="pe-title" :to="`/listeners/${p.id}`">{{ p.name }} さん</RouterLink><span class="pe-sub num">使った {{ num(p.total_pt_spent) }}pt</span></span>
            <button class="btn quiet" type="button" :disabled="isBusy(`restore-${p.id}`)" :aria-busy="isBusy(`restore-${p.id}`)" @click="restore(p)">{{ isBusy(`restore-${p.id}`) ? '戻しています…' : '元に戻す' }}</button>
          </li>
        </ul>
      </section>

      <p class="hint">全員分の抽選の合計は「履歴」で確認できます。 <RouterLink class="linkish" to="/history">履歴を表示</RouterLink></p>
    </div>
  </main>
</template>

<style scoped>
.add { display: grid; gap: var(--space-1); }
.add-row { display: flex; gap: var(--space-2); align-items: center; margin-top: var(--space-1); }
.add-row input { flex: 1 1 0; }
.add-row .btn { flex: none; }
.open { margin-left: var(--space-2); }
.bulk { border-top: 1px solid var(--color-border); }
.bulk > summary { display: flex; align-items: center; gap: var(--space-2); min-height: 48px; padding: 0 var(--space-4); font-size: var(--text-sm); font-weight: 600; list-style: none; }
.bulk > summary::-webkit-details-marker { display: none; }
.bulk > summary::after { content: ""; width: 8px; height: 8px; margin-left: var(--space-1); border-right: 2px solid currentColor; border-bottom: 2px solid currentColor; transform: rotate(45deg) translateY(-2px); flex: none; }
.bulk[open] > summary::after { transform: rotate(225deg) translateY(-2px); }
.bulk-b { display: grid; gap: var(--space-3); padding: 0 var(--space-4) var(--space-4); }
.bulk-b textarea { width: 100%; min-width: 0; padding: var(--space-2) var(--space-3); border: 1px solid var(--color-input); border-radius: var(--radius-md); background: var(--color-card); color: var(--color-foreground); font: inherit; font-weight: 400; }
.bulk-row { display: flex; flex-wrap: wrap; gap: var(--space-2); align-items: flex-end; }
.bulk-row .at { flex: 0 1 220px; min-width: 0; }
.bulk-row .memo { flex: 1 1 200px; min-width: 0; }
.bulk-out { display: grid; gap: var(--space-1); margin: 0; padding: 0; list-style: none; overflow-wrap: anywhere; }
.toolbar > .sort { flex: 0 1 220px; }
.w40 { width: 40%; margin-bottom: 6px; }
.w70 { width: 70%; }
</style>
