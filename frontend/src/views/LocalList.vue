<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import BackLink from '../components/BackLink.vue'
import Icon from '../components/Icon.vue'
import { TEMPLATES, type TemplateId } from '../domain/templates.ts'
import { addGacha, exportJson, importJson, ready, storage, ws } from '../store/workspace.ts'
import { registrationOpen, user } from '../store/session.ts'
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
  <main id="main" class="page has-nav" tabindex="-1">
    <header class="bar">
      <BackLink to="/" label="トップへ" />
      <h1>ガチャ</h1>
      <RouterLink v-if="!user && registrationOpen" class="btn quiet" to="/signup">アカウントを作る</RouterLink>
      <span v-else-if="user" class="badge">{{ user.username ?? user.email }}</span>
    </header>

    <p v-if="storage === 'memory'" class="err" role="status"><Icon name="alert" size="sm" />この端末では保存できません。閉じると消えます</p>

    <section v-if="ready && ws.gachas.length" class="section first" aria-labelledby="mine">
      <h2 id="mine">作ったガチャ</h2>
      <ul class="list">
        <li v-for="g in ws.gachas" :key="g.local_id" class="gacha">
          <RouterLink class="item grow" :to="`/local/g/${g.local_id}`">
            <span class="grow">
              <span class="title">{{ g.name }}</span>
              <span class="sub num">{{ price(g) }} · 景品 {{ g.prizes.length }}<template v-if="drawCount.get(g.local_id)"> · {{ drawCount.get(g.local_id)!.toLocaleString('ja-JP') }}回</template></span>
            </span>
          </RouterLink>
          <RouterLink class="btn primary run" :to="`/local/g/${g.local_id}/run`" :aria-label="`${g.name} を回す`"><Icon name="play" size="sm" />回す</RouterLink>
        </li>
      </ul>
    </section>

    <section class="section" :class="{ first: !(ready && ws.gachas.length) }" aria-labelledby="new">
      <h2 id="new">新しく作る</h2>
      <div class="templates">
        <button v-for="t in TEMPLATES" :key="t.id" class="tpl" type="button" @click="create(t.id)">
          <Icon name="plus" class="tpl-i" />
          <span class="title">{{ t.name }}</span>
          <span v-if="t.price" class="sub num">{{ t.price }}</span>
        </button>
      </div>
    </section>

    <footer class="tools">
      <RouterLink v-if="ws.draws.length" class="btn quiet" to="/local/history"><Icon name="history" size="sm" />履歴</RouterLink>
      <button class="btn quiet" type="button" :disabled="!ws.gachas.length" @click="exportFile"><Icon name="download" size="sm" />書き出し</button>
      <label class="btn quiet file"><Icon name="upload" size="sm" />読み込み<input ref="fileInput" class="sr-only" type="file" accept="application/json,.json" @change="importFile" /></label>
    </footer>
  </main>
</template>

<style scoped>
.first { padding-top: 0; }
.gacha { display: flex; align-items: center; gap: var(--space-2); padding-right: var(--space-3); }
.gacha .item { flex: 1; min-width: 0; }
.run { flex: none; padding: 0 var(--space-4); }
.templates { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-2); }
.tpl { display: grid; gap: var(--space-1); align-content: start; min-height: 96px; padding: var(--space-3) var(--space-4); text-align: left; border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-card); color: var(--color-foreground); font: inherit; transition: background-color var(--dur-press) linear, border-color var(--dur-press) linear; }
@media (hover: hover) and (pointer: fine) { .tpl:hover { border-color: var(--color-input); } }
.tpl:active { background: var(--color-muted); }
.tpl-i { color: var(--color-foreground); margin-bottom: var(--space-1); }
.tpl .title { font-weight: 700; }
.tpl .sub { font-size: var(--text-xs); color: var(--color-muted-foreground); }
.tools { display: flex; justify-content: center; gap: var(--space-2); padding-top: var(--space-8); }
.file:focus-within { outline: 3px solid var(--color-ring); outline-offset: 2px; }
</style>
