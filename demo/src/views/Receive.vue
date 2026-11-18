<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AdSlot from '../components/AdSlot.vue'
import Icon from '../components/Icon.vue'
import Rarity from '../components/Rarity.vue'
import { api, ApiError, type ReceiveInfo, type ReceivePrize } from '../api/index.ts'
import { user } from '../store/session.ts'
import { toast } from '../toast.ts'

const props = defineProps<{ token: string }>()
const info = ref<ReceiveInfo | null>(null)
const error = ref('')
const loading = ref(true)
const added = ref(false)

watch(() => props.token, async (t) => {
  loading.value = true
  error.value = ''
  info.value = null
  try {
    info.value = await api.downloadInfo(t)
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '読み込めませんでした'
  } finally {
    loading.value = false
  }
}, { immediate: true })

// 一覧 12 件ごとに 1 枠（docs: 広告の置き場）
const chunks = computed(() => {
  const ps = info.value?.prizes ?? []
  const out: ReceivePrize[][] = []
  for (let i = 0; i < ps.length; i += 12) out.push(ps.slice(i, i + 12))
  return out
})
// 1 画面に同時 1 枠まで: 前の枠との間は 1 画面ぶん空ける（.spaced）。末尾の短い残りの後ろには出さない。
const adAfter = (i: number) => i < chunks.value.length - 1 || chunks.value.length === 1 || chunks.value[i].length === 12
const KIND = { voice: 'ボイス', image: '画像', text: 'テキスト' } as const

function saveOne(p: ReceivePrize) {
  download(`${p.name}.txt`, `${p.name}\n（デモ: 本物では景品のファイルが保存されます）\n`)
}
function saveAll() {
  if (!info.value) return
  download(`${info.value.project_name}.txt`, info.value.prizes.map((p) => `${p.tag ?? ''}\t${p.name}`).join('\n') + '\n')
  toast('保存しました（デモでは一覧のテキスト）')
}
function download(name: string, body: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([body], { type: 'text/plain' }))
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
async function addMine() {
  try {
    await api.addMyLink(props.token)
    added.value = true
    toast('自分の景品に追加しました')
  } catch (e) {
    toast(e instanceof ApiError ? e.message : '追加できませんでした')
  }
}
</script>

<template>
  <div class="page recv" :class="{ 'has-action': info && info.prizes.length }">
    <main id="main" tabindex="-1">
      <template v-if="loading">
        <div class="head" aria-busy="true">
          <div class="sk sk-pre" />
          <div class="sk sk-title" />
          <div class="sk sk-sub" />
        </div>
        <div class="list" aria-hidden="true"><div v-for="n in 4" :key="n" class="item"><div class="sk sk-tag" /><div class="sk sk-row" /></div></div>
        <p class="sr-only" role="status">読み込み中…</p>
        <AdSlot name="wait" />
      </template>

      <template v-else-if="error">
        <div class="empty">
          <Icon name="link" />
          <h1>{{ error }}</h1>
          <p class="muted">配信者さんに新しいリンクをもらってください</p>
        </div>
        <AdSlot name="empty" />
      </template>

      <template v-else-if="info">
        <header class="head">
          <p class="muted small">{{ info.project_name }}</p>
          <h1>{{ info.streamer_name ?? '配信者' }}</h1>
          <div class="row meta">
            <span class="grow muted small num">{{ info.target_name }} さん · {{ info.prizes.length }} 件</span>
            <button v-if="user" class="btn quiet" type="button" :disabled="added" @click="addMine"><Icon :name="added ? 'check' : 'plus'" size="sm" />{{ added ? '追加済み' : '自分の景品に追加' }}</button>
          </div>
        </header>

        <div v-if="!info.prizes.length" class="empty"><Icon name="inbox" /><p class="muted">まだ景品がありません</p></div>
        <AdSlot v-if="!info.prizes.length" name="empty" />

        <template v-for="(c, i) in chunks" :key="i">
          <ul class="list" :class="{ spaced: i > 0 && adAfter(i) }">
            <li v-for="p in c" :key="p.id" class="item">
              <Rarity class="rar" :name="p.tag" :color="p.color" />
              <span class="grow"><span class="title">{{ p.name }}</span><span v-if="p.kind" class="sub">{{ KIND[p.kind] }}</span></span>
              <button class="btn icon quiet" type="button" :aria-label="`${p.name} を保存`" @click="saveOne(p)"><Icon name="download" /></button>
            </li>
          </ul>
          <AdSlot v-if="adAfter(i)" :name="i === chunks.length - 1 ? 'end' : 'list'" :n="i + 1" />
        </template>
      </template>
    </main>

    <footer class="foot small"><RouterLink to="/">ガチャボックスで作られています</RouterLink></footer>

    <div v-if="info && info.prizes.length" class="actionbar">
      <div class="inner">
        <button class="btn primary big" type="button" @click="saveAll"><Icon name="download" />まとめて保存<span class="num cnt">{{ info.prizes.length }}</span></button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.recv.has-action { padding-bottom: calc(96px + env(safe-area-inset-bottom)); }
main { display: grid; gap: var(--space-4); }
main:focus { outline: none; }
.head { display: grid; gap: var(--space-1); padding: max(var(--space-8), env(safe-area-inset-top)) var(--space-1) var(--space-2); }
.head h1 { font-size: var(--text-2xl); }
.meta { min-height: var(--tap); }
.rar { width: 56px; flex: none; }
.item { padding-right: var(--space-1); }
.spaced { margin-top: max(0px, calc(100lvh - 12 * 61px - 24px)); }
.foot { text-align: center; padding: var(--space-6) 0; }
.foot a { color: var(--color-muted-foreground); }
.cnt { margin-left: var(--space-1); padding: 0 var(--space-2); border-radius: var(--radius-sm); border: 1px solid currentColor; font-size: var(--text-sm); }
.sk-pre { width: 30%; height: 16px; }
.sk-title { width: 50%; height: 34px; margin-top: var(--space-1); }
.sk-sub { width: 60%; height: 16px; margin-top: var(--space-2); }
.sk-tag { width: 44px; height: 16px; flex: none; }
.sk-row { flex: 1; height: 16px; }
</style>
