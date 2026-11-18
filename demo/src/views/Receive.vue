<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AdSlot from '../components/AdSlot.vue'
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
  <div class="page recv">
    <main>
      <template v-if="loading">
        <div class="head" aria-busy="true">
          <div class="sk sk-title" />
          <div class="sk sk-sub" />
        </div>
        <p class="sr-only" role="status">読み込み中…</p>
        <AdSlot name="wait" />
      </template>

      <template v-else-if="error">
        <div class="empty">
          <h1>{{ error }}</h1>
          <p class="muted small">配信者さんに新しいリンクをもらってください</p>
        </div>
        <AdSlot name="empty" />
      </template>

      <template v-else-if="info">
        <header class="head">
          <p class="muted small">{{ info.project_name }}</p>
          <h1>{{ info.streamer_name ?? '配信者' }}</h1>
          <div class="row meta">
            <span class="grow muted small num">{{ info.target_name }} さん · {{ info.prizes.length }} 件</span>
            <button v-if="user" class="btn quiet small-btn" type="button" :disabled="added" @click="addMine">{{ added ? '追加済み' : '自分の景品に追加' }}</button>
          </div>
        </header>

        <div v-if="!info.prizes.length" class="empty"><p class="muted">まだ景品がありません</p></div>
        <AdSlot v-if="!info.prizes.length" name="empty" />

        <template v-for="(c, i) in chunks" :key="i">
          <ul class="list" :class="{ spaced: i > 0 && adAfter(i) }">
            <li v-for="p in c" :key="p.id" class="item">
              <Rarity class="rar" :name="p.tag" :color="p.color" />
              <span class="grow"><span class="title">{{ p.name }}</span><span v-if="p.kind" class="sub">{{ KIND[p.kind] }}</span></span>
              <button class="btn quiet" type="button" :aria-label="`${p.name} を保存`" @click="saveOne(p)">保存</button>
            </li>
          </ul>
          <AdSlot v-if="adAfter(i)" :name="i === chunks.length - 1 ? 'end' : 'list'" :n="i + 1" />
        </template>
      </template>
    </main>

    <footer class="foot small"><RouterLink to="/">ガチャボックスで作られています</RouterLink></footer>

    <div v-if="info && info.prizes.length" class="savebar">
      <button class="btn primary big" type="button" @click="saveAll">まとめて保存</button>
    </div>
  </div>
</template>

<style scoped>
.recv { padding-bottom: calc(112px + env(safe-area-inset-bottom)); }
main { display: grid; gap: 16px; }
.head { display: grid; gap: 2px; padding: max(24px, env(safe-area-inset-top)) 0 8px; }
.head h1 { font-size: 24px; }
.meta { min-height: 40px; }
.small-btn { min-height: 36px; font-size: 14px; }
.rar { width: 56px; flex: none; }
.spaced { margin-top: max(0px, calc(100lvh - 12 * 57px - 24px)); }
.foot { text-align: center; padding: 24px 0; color: var(--muted); }
.foot a { color: var(--muted); }
.savebar { position: fixed; left: 0; right: 0; bottom: 0; padding: 12px 16px calc(12px + env(safe-area-inset-bottom)); background: color-mix(in srgb, var(--bg) 92%, transparent); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); border-top: 1px solid var(--line); }
.savebar .btn { max-width: 528px; margin: 0 auto; display: flex; }
.sk { background: var(--soft); border-radius: 8px; }
.sk-title { width: 40%; height: 28px; }
.sk-sub { width: 60%; height: 16px; margin-top: 6px; }
</style>
