<script setup lang="ts">
// 足した受け取りリンク（別の配信者・別のイベントでも）の景品を 1 つの一覧にまとめる。新しい順。
// 見た目は mock の viewReceiveAll: イベントごとのカード（見出し＝イベント名と配信者）に景品の行を並べる
import { computed, ref, watch } from 'vue'
import Icon from './Icon.vue'
import Rarity from './Rarity.vue'
import { api, ApiError, type MyLink } from '../api/index.ts'
import { filterKind, kindFromMime, kindsOf, KIND_LABEL, type ItemKind } from '../domain/prizeKind.ts'
import { fmtSize, isUrl, kindIcon, mediaOf, saveBlob } from '../domain/receive.ts'
import MediaPlayer from './MediaPlayer.vue'
import { copyText, toast } from '../toast.ts'
import { middleName } from '../domain/middle.ts'
import { useActState } from '../composables/actState.ts'
import RingTry from './RingTry.vue'
import { reloadKey } from '../domain/deviceLinks.ts'
import { isRing } from '../domain/ringtry.ts'

// filter は種類の絞り込みを出す（#388、自分の景品の画面）。invalid はこの端末の記録のリンクが無効だった時
const props = defineProps<{ links: MyLink[]; filter?: boolean }>()
const emit = defineEmits<{ count: [n: number]; invalid: [token: string] }>()
interface Row { key: string; token: string; id: number; name: string; tag: string | null; color: string | null; text: string | null; mime: string | null; size: number | null; kind?: ItemKind | null; at: string | null; from: string; ev: string; st: string; who: string; pending?: boolean; dead?: boolean }
const rows = ref<Row[] | null>(null)
const failed = ref(0)
const q = ref('')
const playing = ref<string | null>(null)
const media = (r: Row) => (r.text == null && !r.pending && !r.dead ? mediaOf(r.kind, r.mime) : null)

const tokenOf = (u: string) => decodeURIComponent(new URL(u, location.origin).pathname.split('/dl/')[1] ?? '')
// 無効になったリンクは、端末の記録に残した名前を並べる（開く・保存はできない）
const deadRows = (l: MyLink): Row[] => (l.device?.items ?? []).map((x, i): Row => ({ key: `${l.token}:d${i}`, token: l.token!, id: 0, name: x.name, tag: x.tag, color: null, text: null, mime: x.mime, size: x.size, kind: x.kind, at: x.at,
  from: `${l.streamer_name ?? '配信者'} · ${l.project_name}`, ev: l.project_name, st: l.streamer_name ?? '配信者', who: l.target_name, dead: true }))

let run = 0
watch(() => reloadKey(props.links), async () => {
  const mine = ++run
  rows.value = null; failed.value = 0; playing.value = null
  const ok = props.links.filter((l) => (l.status === 'ok' && l.dl_url) || l.device)
  const pages = await Promise.allSettled(ok.map(async (l) => {
    if (l.device && l.status !== 'ok') return deadRows(l)
    const token = l.token ?? tokenOf(l.dl_url!)
    const p = await api.dlPage(token).catch((e: unknown) => {
      if (l.device && e instanceof ApiError && e.status === 404) return null
      throw e
    })
    if (!p || (l.device && p.is_archived)) { emit('invalid', token); return deadRows(l) }
    const colors = api.tagColors(token)
    const st = l.streamer_name ?? '配信者', ev = l.project_name, who = l.target_name
    const from = `${st} · ${ev}`
    return [...p.files, ...p.common_files].map((f): Row => ({ key: `${token}:${f.is_common ? 'c' : 'f'}${f.id}:${f.gacha_set_id ?? ''}:${f.tag_id ?? ''}`, token, id: f.id, name: f.original_name, tag: f.tag_name, color: f.tag_name ? colors[f.tag_name] ?? null : null, text: null, mime: f.mime_type, size: f.file_size, kind: f.item_kind, at: f.won_at ?? f.added_at, from, ev, st, who }))
      .concat([...p.text_entries, ...p.common_text_entries].map((t): Row => ({ key: `${token}:${t.is_common ? 'ct' : 't'}${t.id}:${t.gacha_set_id ?? ''}:${t.tag_id ?? ''}`, token, id: t.id, name: t.original_name, tag: t.tag_name, color: t.tag_name ? colors[t.tag_name] ?? null : null, text: t.text_content, mime: null, size: null, at: t.won_at ?? t.added_at, from, ev, st, who })))
      .concat((p.pending_entries ?? []).map((t): Row => ({ key: `${token}:p${t.id}`, token, id: t.id, name: t.original_name, tag: t.tag_name, color: t.tag_name ? colors[t.tag_name] ?? null : null, text: null, mime: null, size: null, at: t.won_at, from, ev, st, who, pending: true })))
  }))
  if (mine !== run) return // 絞り込みや削除で一覧が変わった後の、古い読み込みは捨てる
  failed.value = pages.filter((p) => p.status === 'rejected').length
  rows.value = pages.flatMap((p) => (p.status === 'fulfilled' ? p.value : [])).sort((a, b) => (b.at ?? '').localeCompare(a.at ?? ''))
  emit('count', rows.value.length)
}, { immediate: true })

// 種類の絞り込み。今ある種類だけ出し、1 種類しか無ければ出さない
const kindOf = (r: Row) => filterKind(r.kind ?? kindFromMime(r.mime))
const kinds = computed(() => (props.filter ? kindsOf((rows.value ?? []).map(kindOf)) : []))
const picked = ref<ItemKind | ''>('')
const cur = computed(() => (picked.value && kinds.value.includes(picked.value) ? picked.value : ''))
const shown = computed(() => {
  const s = q.value.trim().toLowerCase()
  return (rows.value ?? []).filter((r) => (!cur.value || kindOf(r) === cur.value) && (!s || r.name.toLowerCase().includes(s) || r.from.toLowerCase().includes(s)))
})
// イベントごとにまとめる（並びは新しく当たった順のまま）
const fileTokens = computed(() => new Set((rows.value ?? []).filter((r) => r.text == null && !r.pending && !r.dead).map((r) => r.token)))
const evs = computed(() => {
  const out: { token: string; ev: string; st: string; who: string; dead: boolean; hasFiles: boolean; rows: Row[] }[] = []
  for (const r of shown.value) {
    const x = out.find((y) => y.token === r.token)
    if (x) x.rows.push(r)
    else out.push({ token: r.token, ev: r.ev, st: r.st, who: r.who, dead: !!r.dead, hasFiles: !r.dead && fileTokens.value.has(r.token), rows: [r] })
  }
  return out
})
const { st, act } = useActState()
async function copy(r: Row) { await act(r.key, async () => { if (await copyText(r.text ?? '')) return; toast('コピーできませんでした'); return false }) }
async function save(r: Row) {
  try { await act(r.key, async () => saveBlob(await api.downloadFile(r.token, r.id))) } catch { toast('保存できませんでした') }
}
async function saveZip(token: string) {
  try { await act(`z:${token}`, async () => saveBlob(await api.downloadZip(token))) } catch (e) { toast(e instanceof ApiError ? e.message : '保存できませんでした') }
}
const ringTry = ref<InstanceType<typeof RingTry>>()
const tryOn = (r: Row) => ringTry.value?.open(r.name, () => api.downloadFile(r.token, r.id))
</script>

<template>
  <div v-if="rows == null" class="card" aria-busy="true"><ul class="rows"><li v-for="i in 3" :key="i"><span class="sk sk-row" /><span class="sr-only">読み込み中</span></li></ul></div>
  <template v-else>
    <label v-if="rows.length > 20" class="field pub-q">景品を検索
      <input v-model="q" type="search" placeholder="景品・配信者の名前" autocomplete="off" enterkeyhint="search" />
    </label>
    <fieldset v-if="kinds.length > 1" class="chips">
      <legend class="sr-only">種類</legend>
      <label class="fchip"><input type="radio" name="ra-kind" value="" :checked="!cur" @change="picked = ''" />すべて</label>
      <label v-for="k in kinds" :key="k" class="fchip"><input type="radio" name="ra-kind" :value="k" :checked="cur === k" @change="picked = k" />{{ KIND_LABEL[k] }}</label>
    </fieldset>
    <!-- 同じイベントのリンクが並んでも領域の名前が重ならないよう、名前にメンバー名を含める -->
    <section v-for="e in evs" :key="e.token" class="card" :aria-labelledby="`ra-${e.token} ra-w-${e.token}`">
      <div class="card-h">
        <h2 :id="`ra-${e.token}`" class="od-truncate">
          <RouterLink v-if="!e.dead" class="ev-link" :to="`/dl/${encodeURIComponent(e.token)}`"><span class="od-truncate">{{ e.ev }}</span></RouterLink>
          <template v-else>{{ e.ev }}</template>
        </h2>
        <span class="small muted od-nowrap">{{ e.st }}</span>
        <span :id="`ra-w-${e.token}`" class="sr-only">{{ e.who }}</span>
        <span v-if="e.dead" class="tag">リンクが無効です</span>
        <button v-else-if="e.hasFiles" class="btn quiet gsave" type="button" :aria-label="`${e.ev} を保存`" :aria-busy="st[`z:${e.token}`] === 'busy'" @click="saveZip(e.token)"><span :key="st[`z:${e.token}`] ?? 'idle'" class="morph"><Icon :name="st[`z:${e.token}`] === 'done' ? 'check' : 'download'" size="sm" />{{ st[`z:${e.token}`] === 'busy' ? '保存中…' : st[`z:${e.token}`] === 'done' ? '保存済み' : '保存' }}</span></button>
      </div>
      <ul class="rows">
        <li v-for="r in e.rows" :key="r.key" :class="{ playing: playing === r.key }">
          <Rarity v-if="r.tag" box class="row-rar" :name="r.tag" :color="r.color" />
          <span class="kind" aria-hidden="true"><Icon :name="r.pending ? 'gift' : r.text == null ? kindIcon(r.mime) : isUrl(r.text) ? 'link' : 'text'" size="sm" /></span>
          <span class="row-main">
            <span class="row-title" :title="r.name">{{ r.text == null ? middleName(r.name) : r.name }}</span>
            <span v-if="r.text != null && !isUrl(r.text) && r.text !== r.name" class="row-sub txt">{{ r.text }}</span>
            <span v-else-if="r.size" class="row-sub num">{{ fmtSize(r.size) }}</span>
          </span>
          <span v-if="r.pending" class="tag">準備中</span>
          <a v-if="r.text != null && isUrl(r.text)" class="btn sm" :href="r.text" target="_blank" rel="noopener" :aria-label="`${r.name} を開く`"><Icon name="external" size="sm" /><span class="lbl">開く</span></a>
          <button v-else-if="r.text != null" class="btn icon quiet" type="button" :aria-label="`${r.name} をコピー`" @click="copy(r)"><span :key="st[r.key] ?? 'idle'" class="morph"><Icon :name="st[r.key] === 'done' ? 'check' : 'copy'" /></span></button>
          <button v-if="media(r)" class="btn sm play" type="button" :aria-label="playing === r.key ? `${r.name} を閉じる` : media(r) === 'image' ? `${r.name} を表示` : `${r.name} を再生`" :aria-expanded="playing === r.key" @click="playing = playing === r.key ? null : r.key"><Icon :name="playing === r.key ? 'x' : media(r) === 'image' ? 'eye' : 'play'" size="sm" /><span class="lbl">{{ playing === r.key ? '閉じる' : media(r) === 'image' ? '表示' : '再生' }}</span></button>
          <button v-if="r.text == null && !r.pending && !r.dead && isRing(r)" class="btn icon quiet" type="button" :aria-label="`${r.name} を試着`" @click="tryOn(r)"><Icon name="user" /></button>
          <button v-if="r.text == null && !r.pending && !r.dead" class="btn icon quiet" type="button" :aria-label="`${r.name} を保存`" :aria-busy="st[r.key] === 'busy'" @click="save(r)"><span :key="st[r.key] ?? 'idle'" class="morph"><Icon :name="st[r.key] === 'done' ? 'check' : 'download'" /></span></button>
          <MediaPlayer v-if="playing === r.key && media(r)" :kind="media(r)!" :mime="r.mime" :label="r.name" :src="api.mediaUrl(r.token, r.id)" @save="save(r)" />
        </li>
      </ul>
    </section>
    <div v-if="!evs.length" class="card empty"><Icon :name="q.trim() ? 'search' : 'inbox'" /><p class="row-title">{{ q.trim() ? `「${q.trim()}」に合う景品はありません` : 'まだ景品がありません' }}</p></div>
    <p v-if="failed" class="small muted">{{ failed }} 件のリンクを読み込めませんでした。</p>
    <RingTry ref="ringTry" />
  </template>
</template>

<style scoped>
.sk-row { display: block; width: 100%; height: 20px; }
.txt { overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.ev-link { display: inline-flex; align-items: center; min-height: 44px; max-width: 100%; color: inherit; text-decoration: none; }
@media (hover: hover) and (pointer: fine) { .ev-link:hover { text-decoration: underline; } }
.gsave { flex: none; }
.rows li.playing { flex-wrap: wrap; }
.play { flex: none; min-height: 44px; }
@media (max-width: 767px) and (orientation: portrait) {
  .rows li { gap: var(--space-2); }
  .rows li a.btn, .rows li .btn { min-width: 48px; }
  .rows li .btn.play { padding: 0; }
  .play .lbl { display: none; }
}
</style>
