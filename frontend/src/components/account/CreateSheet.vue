<script setup lang="ts">
// ガチャを作るシート（設計案 6 章）: 「新しく作る／プリセット／コピーする」。コピーは他のイベントのガチャからも、名前と引き方を選び直せる
// プリセットは端末のガチャの雛形と同じ物（domain/presets.ts）。レアリティ・pt・天井・景品の仮置きまで作る
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '../Icon.vue'
import FormField from '../FormField.vue'
import { api, type GachaSet } from '../../api/index.ts'
import { copySources } from '../../domain/createSheet.ts'
import { createFromPreset, PRESETS, type PresetId } from '../../domain/presets.ts'
import { toast } from '../../toast.ts'
import { errText, modeLabel } from './util.ts'
import { useFieldValidation } from '../../composables/formValidation.ts'
import { useSheet } from '../../composables/sheet.ts'

const props = defineProps<{ pid: number }>()
const router = useRouter()
const dlg = ref<HTMLDialogElement>()
const formEl = ref<HTMLFormElement>()
const sh = useSheet(dlg)
const v = useFieldValidation<'preset' | 'src'>(formEl)
const tab = ref<'new' | 'preset' | 'copy'>('new')
const preset = ref<PresetId | null>(null)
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

watch(preset, (p) => { v.clear('preset'); const x = PRESETS.find((t) => t.id === p); if (x) { name.value = x.name; mode.value = 'repeatable' } })
watch(src, () => { v.clear('src'); const p = picked.value; if (p) { name.value = p.name; mode.value = p.draw_mode as GachaSet['draw_mode'] } })
watch(tab, async (t) => {
  err.value = ''
  v.clearAll()
  if (t !== 'copy') { name.value = ''; mode.value = 'repeatable'; src.value = null }
  if (t !== 'preset') preset.value = null
  if (t === 'copy' && lists.value == null) {
    try {
      const ps = await api.myProjects()
      lists.value = await Promise.all(ps.map(async (p) => ({ project_id: p.id, project: p.name, sets: await api.listSets(p.id).catch(() => []) })))
    } catch (e) { lists.value = []; err.value = errText(e, 'ガチャを読めませんでした') }
  }
})
function open() { name.value = ''; mode.value = 'repeatable'; src.value = null; preset.value = null; q.value = ''; err.value = ''; v.clearAll(); tab.value = 'new'; sh.open() }
defineExpose({ open })

async function make() {
  err.value = ''
  const ok = v.validate({
    preset: tab.value === 'preset' ? () => (!preset.value ? 'プリセットを選んでください' : null) : undefined,
    src: tab.value === 'copy' ? () => (!src.value ? 'コピー元を選んでください' : null) : undefined,
  })
  if (!ok) return
  busy.value = true
  try {
    const n = name.value.trim()
    const s = tab.value === 'new'
      ? await api.createSet(props.pid, { name: n || '新しいガチャ', draw_mode: mode.value })
      : tab.value === 'preset'
        ? await createFromPreset(api, props.pid, preset.value!, { name: n, draw_mode: mode.value })
        : await api.copySet(props.pid, src.value!, { name: n || undefined, draw_mode: mode.value })
    sh.close(); toast(`「${s.name}」を作りました`); router.push(`/p/${props.pid}/g/${s.id}`)
  } catch (e) { err.value = errText(e, '作れませんでした') } finally { busy.value = false }
}
</script>

<template>
  <dialog ref="dlg" class="sheet csheet" aria-labelledby="cs-h" @cancel="sh.onCancel">
    <div class="sheet-grab" v-on="sh.grab"><span class="sheet-grip" aria-hidden="true" /><div class="sheet-head"><h2 id="cs-h">新しいガチャ</h2><button class="btn icon quiet" type="button" aria-label="閉じる" @click="sh.close()"><Icon name="x" /></button></div></div>
    <form ref="formEl" class="stack" novalidate @submit.prevent="make">
      <fieldset class="seg" aria-label="作り方">
        <label><input v-model="tab" type="radio" name="cs-tab" value="new" />新しく作る</label>
        <label><input v-model="tab" type="radio" name="cs-tab" value="preset" />プリセット</label>
        <label><input v-model="tab" type="radio" name="cs-tab" value="copy" />コピーする</label>
      </fieldset>
      <div v-if="tab === 'preset'" class="field">
        <div class="presets" role="radiogroup" aria-label="プリセット" :aria-invalid="!!v.errors.preset" :aria-describedby="v.errors.preset ? 'cs-preset-err' : undefined">
          <label v-for="t in PRESETS" :key="t.id" class="preset" :class="{ on: preset === t.id }"><input v-model="preset" class="sr-only" type="radio" name="cs-preset" :value="t.id" />
            <span class="title">{{ t.label }}</span><span class="sub num">{{ t.price }}</span><span class="sub num">景品 {{ t.prizes }}</span></label>
        </div>
        <p v-if="v.errors.preset" id="cs-preset-err" class="err" role="alert"><Icon name="alert" size="sm" /><span>{{ v.errors.preset }}</span></p>
      </div>
      <template v-if="tab === 'copy'">
        <FormField id="cs-q" label="元のガチャを探す">
          <template #default="{ id }">
            <input :id="id" v-model="q" type="search" autocomplete="off" />
          </template>
        </FormField>
        <p v-if="lists == null" class="small muted" aria-live="polite">読み込み中…</p>
        <div v-else class="field">
          <div class="srcs" role="radiogroup" aria-label="元のガチャ" :aria-invalid="!!v.errors.src" :aria-describedby="v.errors.src ? 'cs-src-err' : undefined">
            <label v-for="x in sources" :key="x.id" class="check src"><input v-model="src" type="radio" name="cs-src" :value="x.id" />
              <span class="grow"><span class="title">{{ x.project ? `${x.project} / ${x.name}` : x.name }}</span><span class="sub">{{ x.project ? '別のイベント · ' : '' }}景品 {{ x.prizes }} · {{ modeLabel(x.draw_mode as never) }}</span></span></label>
            <p v-if="!sources.length" class="small muted">見つかりません</p>
          </div>
          <p v-if="v.errors.src" id="cs-src-err" class="err" role="alert"><Icon name="alert" size="sm" /><span>{{ v.errors.src }}</span></p>
        </div>
      </template>
      <FormField id="cs-name" label="名前">
        <template #default="{ id }">
          <input :id="id" v-model="name" maxlength="255" autocomplete="off" :placeholder="tab === 'new' ? '新しいガチャ' : ''" />
        </template>
      </FormField>
      <FormField id="cs-mode" label="引き方">
        <template #default="{ id }">
          <select :id="id" v-model="mode"><option v-for="m in MODES" :key="m" :value="m">{{ modeLabel(m) }}</option></select>
        </template>
      </FormField>
      <p class="err" role="alert"><template v-if="err"><Icon name="alert" size="sm" />{{ err }}</template></p>
      <button class="btn primary block" type="submit" :disabled="busy">{{ tab === 'copy' ? 'コピーして作る' : '作る' }}</button>
    </form>
  </dialog>
</template>

<style scoped>
.presets { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: var(--space-2); }
.preset { display: grid; gap: var(--space-1); align-content: start; min-height: 88px; padding: var(--space-3) var(--space-4); border: 1px solid var(--color-border); border-radius: var(--radius-lg); background: var(--color-card); cursor: pointer; transition: border-color var(--dur-press) linear; }
.presets[aria-invalid="true"] .preset { border-color: var(--color-destructive); }
.preset .title { font-weight: 600; overflow-wrap: anywhere; }
.preset .sub { font-size: var(--text-sm); color: var(--color-muted-foreground); }
.preset.on { border-color: var(--color-primary); box-shadow: inset 0 0 0 1px var(--color-primary); }
.preset:has(:focus-visible) { outline: 3px solid var(--color-ring); outline-offset: 2px; }
@media (hover: hover) and (pointer: fine) { .preset:hover { border-color: var(--color-input); } .preset.on:hover { border-color: var(--color-primary); } }
</style>
