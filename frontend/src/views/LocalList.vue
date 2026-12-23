<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import PubShell from '../components/PubShell.vue'
import Icon from '../components/Icon.vue'
import { TEMPLATES, type TemplateId } from '../domain/templates.ts'
import { gachaRolls } from '../domain/tally.ts'
import { addGacha, exportJson, importJson, ready, storage, ws } from '../store/workspace.ts'
import { registrationOpen, user } from '../store/session.ts'
import { toast } from '../toast.ts'
import { useConfirm } from '../composables/confirm.ts'
import { api, ApiError } from '../api/index.ts'
import { forgetGuest, guestPending } from '../domain/guestLinks.ts'

const { confirm } = useConfirm()

const router = useRouter()
const fileInput = ref<HTMLInputElement>()

// 引いた回数。記録から消えた古い分も含む（#124-4）
const drawCount = computed(() => new Map(ws.gachas.map((g) => [g.local_id, gachaRolls(ws, g.local_id)])))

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
  if (ws.gachas.length > 0 && !await confirm({
    title: 'この端末のガチャを置き換えますか？',
    message: '現在のガチャは読み込むファイルの中身で上書きされます。',
    confirmLabel: '置き換える',
    tone: 'danger',
  })) {
    if (fileInput.value) fileInput.value.value = ''
    return
  }
  const err = importJson(await f.text())
  toast(err ?? '読み込みました')
  if (fileInput.value) fileInput.value.value = ''
}

// ログイン前にこの端末で出した受け取りリンクを、アカウントに移す（#389）。出したことのある端末にだけ出す
const pending = ref(guestPending())
const claiming = ref(false)
async function claim() {
  claiming.value = true
  try {
    const moved = await api.claimDevice()
    forgetGuest()
    pending.value = false
    toast(moved ? '受け取りリンクをアカウントに移しました' : '移せる受け取りリンクはありません')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '移せませんでした')
  } finally {
    claiming.value = false
  }
}

function price(g: (typeof ws.gachas)[number]) {
  if (g.pt.pt_per_roll == null) return '値段未設定'
  const b = g.pt.bundles[0]
  return `1回 ${g.pt.pt_per_roll.toLocaleString('ja-JP')}pt${b ? ` · ${b.rolls}連 ${b.pt.toLocaleString('ja-JP')}pt` : ''}`
}
</script>

<template>
  <PubShell class="has-tabs">
    <header class="ph">
      <div class="ph-t">
        <RouterLink class="linkish up" to="/"><Icon name="back" size="sm" />トップへ</RouterLink>
        <h1>ガチャ</h1>
        <p class="ph-lead">ログインなしで作成して抽選できます。ガチャと記録はこの端末に保存されます。</p>
      </div>
      <div class="ph-acts">
        <RouterLink v-if="!user && registrationOpen" class="btn" to="/signup">アカウント作成</RouterLink>
        <span v-else-if="user" class="tag">{{ user.username ?? user.email }}</span>
      </div>
    </header>

    <div class="stack-md">
      <p v-if="storage === 'memory'" class="err" role="status"><Icon name="alert" size="sm" />この端末では保存できません。閉じると消えます。</p>
      <div v-if="user && pending" class="card card-b lg-claim">
        <p class="small">ログイン前にこの端末で発行した受け取りリンクがあります。</p>
        <button class="btn primary sm" type="button" :disabled="claiming" @click="claim">アカウントに移す</button>
      </div>

      <section v-if="ready && ws.gachas.length" class="card" aria-labelledby="mine">
        <div class="card-h"><h2 id="mine">作成したガチャ</h2><span class="small muted num">{{ ws.gachas.length.toLocaleString('ja-JP') }} 件</span></div>
        <ul class="rows">
          <li v-for="g in ws.gachas" :key="g.local_id" class="lg-row">
            <RouterLink class="row-link od-fill" :to="`/local/g/${g.local_id}`">
              <span class="kind" aria-hidden="true"><Icon name="gift" size="sm" /></span>
              <span class="row-main">
                <span class="row-title od-truncate">{{ g.name }}</span>
                <span class="row-sub num">{{ price(g) }} · 景品 {{ g.prizes.length }}<template v-if="drawCount.get(g.local_id)"> · {{ drawCount.get(g.local_id)!.toLocaleString('ja-JP') }}回</template></span>
              </span>
            </RouterLink>
            <RouterLink class="btn primary sm run" :to="`/local/g/${g.local_id}/run`" :aria-label="`${g.name} を実行`"><Icon name="play" size="sm" />実行</RouterLink>
          </li>
        </ul>
      </section>

      <section class="card" aria-labelledby="new">
        <div class="card-h"><h2 id="new">新しく作成</h2></div>
        <div class="card-b templates">
          <button v-for="t in TEMPLATES" :key="t.id" class="tpl" type="button" @click="create(t.id)">
            <Icon name="plus" class="tpl-i" />
            <span class="tpl-t">{{ t.name }}</span>
            <span v-if="t.price" class="tpl-s num">{{ t.price }}</span>
          </button>
        </div>
      </section>

      <div class="od-cluster tools">
        <RouterLink v-if="ws.draws.length" class="btn quiet" to="/local/history"><Icon name="history" size="sm" />履歴</RouterLink>
        <button class="btn quiet" type="button" :disabled="!ws.gachas.length" @click="exportFile"><Icon name="download" size="sm" />書き出し</button>
        <label class="btn quiet file"><Icon name="upload" size="sm" />読み込み<input ref="fileInput" class="sr-only" type="file" accept="application/json,.json" @change="importFile" /></label>
      </div>
    </div>
  </PubShell>
</template>

<style scoped>
.lg-row { padding: 0 var(--space-4) 0 0; }
.lg-row > .row-link { min-width: 0; }
.run { flex: none; }
.templates { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: var(--space-2); }
.tpl { display: grid; gap: var(--space-1); align-content: start; min-height: 96px; padding: var(--space-3) var(--space-4); text-align: left; border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-card); color: var(--color-foreground); font: inherit; transition: background-color var(--dur-press) linear, border-color var(--dur-press) linear; }
@media (hover: hover) and (pointer: fine) { .tpl:hover { border-color: var(--color-input); background: var(--color-muted); } }
.tpl:active { background: var(--color-muted); }
.tpl-i { color: var(--color-primary-text); margin-bottom: var(--space-1); }
.tpl-t { font-weight: 700; }
.tpl-s { font-size: var(--text-xs); color: var(--color-muted-foreground); }
.tools { justify-content: center; }
.lg-claim { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2) var(--space-3); }
.lg-claim p { margin: 0; min-width: 0; flex: 1 1 16em; }
.file:focus-within { outline: 3px solid var(--color-ring); outline-offset: 2px; }
</style>
