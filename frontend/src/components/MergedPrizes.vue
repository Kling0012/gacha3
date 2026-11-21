<script setup lang="ts">
// 足した受け取りリンク（別の配信者・別のプロジェクトでも）の景品を 1 つの一覧にまとめる。新しい順。
import { computed, ref, watch } from 'vue'
import Icon from './Icon.vue'
import Rarity from './Rarity.vue'
import { api, type MyLink } from '../api/index.ts'
import { isUrl, kindIcon, saveBlob } from '../domain/receive.ts'
import { copyText, toast } from '../toast.ts'

const props = defineProps<{ links: MyLink[] }>()
interface Row { key: string; token: string; id: number; name: string; tag: string | null; color: string | null; text: string | null; mime: string | null; at: string | null; from: string }
const rows = ref<Row[] | null>(null)
const failed = ref(0)
const q = ref('')

const tokenOf = (u: string) => decodeURIComponent(new URL(u, location.origin).pathname.split('/dl/')[1] ?? '')
watch(() => props.links.map((l) => l.dl_url).join(), async () => {
  rows.value = null; failed.value = 0
  const ok = props.links.filter((l) => l.status === 'ok' && l.dl_url)
  const pages = await Promise.allSettled(ok.map(async (l) => {
    const token = tokenOf(l.dl_url!)
    const p = await api.dlPage(token)
    const colors = api.tagColors(token)
    const from = `${l.streamer_name ?? '配信者'} · ${l.project_name}`
    return [...p.files, ...p.common_files].map((f): Row => ({ key: `${token}:f${f.id}`, token, id: f.id, name: f.original_name, tag: f.tag_name, color: f.tag_name ? colors[f.tag_name] ?? null : null, text: null, mime: f.mime_type, at: f.won_at ?? f.added_at, from }))
      .concat([...p.text_entries, ...p.common_text_entries].map((t): Row => ({ key: `${token}:t${t.id}`, token, id: t.id, name: t.original_name, tag: t.tag_name, color: t.tag_name ? colors[t.tag_name] ?? null : null, text: t.text_content, mime: null, at: t.won_at ?? t.added_at, from })))
  }))
  failed.value = pages.filter((p) => p.status === 'rejected').length
  rows.value = pages.flatMap((p) => (p.status === 'fulfilled' ? p.value : [])).sort((a, b) => (b.at ?? '').localeCompare(a.at ?? ''))
}, { immediate: true })

const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return (rows.value ?? []).filter((r) => !s || r.name.toLowerCase().includes(s) || r.from.toLowerCase().includes(s))
})
async function copy(r: Row) { toast((await copyText(r.text ?? '')) ? 'コピーしました' : 'コピーできませんでした') }
async function save(r: Row) {
  try { const f = await api.downloadFile(r.token, r.id); saveBlob(f) } catch { toast('保存できませんでした') }
}
</script>

<template>
  <ul v-if="rows == null" class="list" aria-busy="true" aria-label="読み込み中"><li class="item"><span class="grow muted">読み込み中…</span></li></ul>
  <template v-else>
    <label v-if="rows.length > 20" class="field"><span class="sr-only">景品を探す</span>
      <input v-model="q" type="search" placeholder="景品・配信者で探す" autocomplete="off" />
    </label>
    <ul v-if="shown.length" class="list" aria-label="全部の景品">
      <li v-for="r in shown" :key="r.key" class="item">
        <Rarity class="rar" :name="r.tag" :color="r.color" />
        <Icon :name="r.text == null ? kindIcon(r.mime) : isUrl(r.text) ? 'link' : 'text'" class="kind" />
        <span class="grow"><span class="title">{{ r.name }}</span><span class="sub">{{ r.from }}</span></span>
        <a v-if="r.text != null && isUrl(r.text)" class="btn quiet" :href="r.text" target="_blank" rel="noopener" :aria-label="`${r.name} を開く`"><Icon name="external" size="sm" />開く</a>
        <button v-else-if="r.text != null" class="btn quiet" type="button" :aria-label="`${r.name} をコピー`" @click="copy(r)"><Icon name="copy" size="sm" />コピー</button>
        <button v-else class="btn icon quiet" type="button" :aria-label="`${r.name} を保存`" @click="save(r)"><Icon name="download" /></button>
      </li>
    </ul>
    <div v-else class="empty"><Icon name="inbox" /><p class="muted">まだありません</p></div>
    <p v-if="failed" class="small muted">{{ failed }} 件のリンクを読めませんでした</p>
  </template>
</template>

<style scoped>
.rar { min-width: 3.5em; }
.kind { color: var(--color-muted-foreground); flex: none; }
</style>
