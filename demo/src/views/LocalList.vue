<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import BackLink from '../components/BackLink.vue'
import { TEMPLATES, type TemplateId } from '../domain/templates.ts'
import { addGacha, exportJson, importJson, ready, storage, ws } from '../store/workspace.ts'
import { user } from '../store/session.ts'
import { toast } from '../toast.ts'

const router = useRouter()
const fileInput = ref<HTMLInputElement>()

const drawCount = computed(() => {
  const m = new Map<string, number>()
  for (const d of ws.draws) m.set(d.gacha_local_id, (m.get(d.gacha_local_id) ?? 0) + d.paid_rolls + d.haipos_rolls)
  return m
})

function create(t: TemplateId) {
  const g = addGacha(t)
  router.push(`/local/g/${g.local_id}`)
}

function exportFile() {
  const blob = new Blob([exportJson()], { type: 'application/json' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `gachabox-${new Date().toISOString().slice(0, 10)}.json`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

async function importFile(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  if (ws.gachas.length > 0 && !confirm('この端末のガチャを、読み込むファイルの中身で置き換えます')) return
  const err = importJson(await f.text())
  toast(err ?? '読み込みました')
  if (fileInput.value) fileInput.value.value = ''
}

function price(g: (typeof ws.gachas)[number]) {
  if (g.pt.pt_per_roll == null) return '回数指定'
  const b = g.pt.bundles[0]
  return `1回 ${g.pt.pt_per_roll.toLocaleString('ja-JP')}pt${b ? ` · ${b.rolls}連 ${b.pt.toLocaleString('ja-JP')}pt` : ''}`
}
</script>

<template>
  <main class="page">
    <header class="bar">
      <BackLink to="/" label="トップへ" />
      <h1>ガチャ</h1>
      <RouterLink v-if="!user" class="btn quiet" to="/signup">はじめる</RouterLink>
      <span v-else class="badge">{{ user.username ?? user.email }}</span>
    </header>

    <p v-if="storage === 'memory'" class="warn small" role="status">この端末では保存できません</p>

    <section v-if="ready && ws.gachas.length" class="section" aria-labelledby="mine">
      <h2 id="mine">ガチャ</h2>
      <ul class="list">
        <li v-for="g in ws.gachas" :key="g.local_id" class="gacha">
          <RouterLink class="item grow" :to="`/local/g/${g.local_id}`">
            <span class="grow">
              <span class="title">{{ g.name }}</span>
              <span class="sub num">{{ price(g) }} · 景品 {{ g.prizes.length }}<template v-if="drawCount.get(g.local_id)"> · {{ drawCount.get(g.local_id)!.toLocaleString('ja-JP') }}回</template></span>
            </span>
          </RouterLink>
          <RouterLink class="btn run" :to="`/local/g/${g.local_id}/run`" :aria-label="`${g.name} を回す`">回す</RouterLink>
        </li>
      </ul>
    </section>

    <section class="section" aria-labelledby="new">
      <h2 id="new">新しく作る</h2>
      <div class="templates">
        <button v-for="t in TEMPLATES" :key="t.id" class="tpl" type="button" @click="create(t.id)">
          <span class="title">{{ t.name }}</span>
          <span v-if="t.price" class="sub num">{{ t.price }}</span>
        </button>
      </div>
    </section>

    <footer class="tools row">
      <button class="btn quiet" type="button" :disabled="!ws.gachas.length" @click="exportFile">書き出し</button>
      <label class="btn quiet file">読み込み<input ref="fileInput" class="sr-only" type="file" accept="application/json,.json" @change="importFile" /></label>
    </footer>
  </main>
</template>

<style scoped>
.gacha { display: flex; align-items: center; padding-right: 12px; }
.gacha .item { min-width: 0; }
.run { flex: none; min-height: 36px; padding: 0 14px; font-size: 14px; }
.templates { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.tpl { display: grid; gap: 2px; align-content: center; min-height: 72px; padding: 10px 12px; text-align: left; border: 1px solid var(--line); border-radius: var(--radius); background: var(--bg); color: var(--fg); font: inherit; cursor: pointer; }
.tpl:hover { background: var(--soft); }
.tpl .title { font-weight: 600; }
.tpl .sub { font-size: 12px; color: var(--muted); }
.tools { justify-content: center; padding-top: 24px; }
.file:focus-within { outline: 2px solid var(--accent); outline-offset: 2px; }
.warn { padding: 8px 12px; border-radius: 10px; background: var(--soft); color: var(--danger); }
</style>
