<script setup lang="ts">
// ガチャを作るシート（設計案 6 章）: 「新しく作る／コピーする」だけ。コピーは他のプロジェクトのガチャからも、名前と引き方を選び直せる
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../Icon.vue'
import { api, type GachaSet } from '../../api/index.ts'
import { copySources } from '../../domain/createSheet.ts'
import { toast } from '../../toast.ts'
import { errText, modeLabel } from './util.ts'
import { useSheet } from '../../composables/sheet.ts'

const props = defineProps<{ pid: number }>()
const router = useRouter()
const dlg = ref<HTMLDialogElement>()
const sh = useSheet(dlg)
const tab = ref<'new' | 'copy'>('new')
const name = ref('')
const mode = ref<GachaSet['draw_mode']>('repeatable')
const lists = ref<{ project_id: number; project: string; sets: GachaSet[] }[] | null>(null)
const q = ref('')
const src = ref<number | null>(null)
const busy = ref(false)
const err = ref('')
const MODES: GachaSet['draw_mode'][] = ['repeatable', 'exhaustible_target', 'exhaustible_set']
const sources = computed(() => copySources(props.pid, lists.value ?? [], q.value))
const picked = computed(() => sources.value.find((x) => x.id === src.value) ?? (lists.value ?? []).flatMap((l) => l.sets).find((x) => x.id === src.value) ?? null)

watch(src, () => { const p = picked.value; if (p) { name.value = p.name; mode.value = p.draw_mode as GachaSet['draw_mode'] } })
watch(tab, async (t) => {
  err.value = ''
  if (t === 'new') { name.value = ''; mode.value = 'repeatable'; src.value = null }
  if (t === 'copy' && lists.value == null) {
    try {
      const ps = await api.myProjects()
      lists.value = await Promise.all(ps.map(async (p) => ({ project_id: p.id, project: p.name, sets: await api.listSets(p.id).catch(() => []) })))
    } catch (e) { lists.value = []; err.value = errText(e, 'ガチャを読めませんでした') }
  }
})
function open() { tab.value = 'new'; name.value = ''; mode.value = 'repeatable'; src.value = null; q.value = ''; err.value = ''; sh.open() }
defineExpose({ open })

async function make() {
  err.value = ''
  if (tab.value === 'copy' && !src.value) { err.value = 'コピー元を選んでください'; return }
  busy.value = true
  try {
    const n = name.value.trim()
    const s = tab.value === 'new'
      ? await api.createSet(props.pid, { name: n || '新しいガチャ', draw_mode: mode.value })
      : await api.copySet(props.pid, src.value!, { name: n || undefined, draw_mode: mode.value })
    sh.close(); toast(`「${s.name}」を作りました`); router.push(`/p/${props.pid}/g/${s.id}`)
  } catch (e) { err.value = errText(e, '作れませんでした') } finally { busy.value = false }
}
</script>

<template>
  <dialog ref="dlg" class="sheet csheet" aria-labelledby="cs-h" @cancel="sh.onCancel">
    <div class="sheet-grab" v-on="sh.grab"><span class="sheet-grip" aria-hidden="true" /><div class="sheet-head"><h2 id="cs-h">新しいガチャ</h2><button class="btn icon quiet" type="button" aria-label="閉じる" @click="sh.close()"><Icon name="x" /></button></div></div>
    <form class="stack" novalidate @submit.prevent="make">
      <fieldset class="seg" aria-label="作り方">
        <label><input v-model="tab" type="radio" name="cs-tab" value="new" />新しく作る</label>
        <label><input v-model="tab" type="radio" name="cs-tab" value="copy" />コピーする</label>
      </fieldset>
      <template v-if="tab === 'copy'">
        <label class="field">元のガチャを探す<input v-model="q" type="search" autocomplete="off" /></label>
        <p v-if="lists == null" class="small muted" aria-live="polite">読み込み中…</p>
        <div v-else class="srcs" role="radiogroup" aria-label="元のガチャ">
          <label v-for="x in sources" :key="x.id" class="check src"><input v-model="src" type="radio" name="cs-src" :value="x.id" />
            <span class="grow"><span class="title">{{ x.project ? `${x.project} / ${x.name}` : x.name }}</span><span class="sub">{{ x.project ? '別のプロジェクト · ' : '' }}景品 {{ x.prizes }} · {{ modeLabel(x.draw_mode as never) }}</span></span></label>
          <p v-if="!sources.length" class="small muted">見つかりません</p>
        </div>
      </template>
      <label class="field">名前<input v-model="name" maxlength="255" autocomplete="off" :placeholder="tab === 'new' ? '新しいガチャ' : ''" /></label>
      <label class="field">引き方<select v-model="mode"><option v-for="m in MODES" :key="m" :value="m">{{ modeLabel(m) }}</option></select></label>
      <p class="err" role="alert"><template v-if="err"><Icon name="alert" size="sm" />{{ err }}</template></p>
      <button class="btn primary block" type="submit" :disabled="busy">{{ tab === 'new' ? '作る' : 'コピーして作る' }}</button>
    </form>
  </dialog>
</template>

<style scoped>
.csheet { width: min(100vw, 520px); }
.srcs { max-height: 300px; overflow-y: auto; border: 1px solid var(--color-border); border-radius: var(--radius-lg); padding: var(--space-1) var(--space-3); background: var(--color-card); }
.src { display: flex; gap: var(--space-3); align-items: center; min-height: 52px; }
.src .title { display: block; font-weight: 600; overflow-wrap: anywhere; }
.src .sub { display: block; font-size: var(--text-sm); color: var(--color-muted-foreground); }
</style>
