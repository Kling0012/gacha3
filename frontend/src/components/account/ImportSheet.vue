<script setup lang="ts">
// 既存のガチャの取り込み（#356、docs/design/mock の g-import）: 単体のガチャは記録ごとこのイベントへ移し、ほかのイベントのガチャはコピーする。
// 候補はサーバーの順（最近実行した順）。取り込んだガチャは下書きで並びの最後に入る（サーバーが決める）
import { computed, ref } from 'vue'
import Icon from '../Icon.vue'
import FormError from '../FormError.vue'
import { api, type ImportSource } from '../../api/index.ts'
import { addedTagNames, searchSources } from '../../domain/setOrder.ts'
import { toast } from '../../toast.ts'
import { dateText, errText, num } from './util.ts'
import { useSheet } from '../../composables/sheet.ts'
import { useFormError } from '../../composables/formError.ts'

const props = defineProps<{ pid: number }>()
const emit = defineEmits<{ done: [] }>()
const dlg = ref<HTMLDialogElement>()
const sh = useSheet(dlg)
const items = ref<ImportSource[] | null>(null)
const q = ref('')
const sel = ref<number[]>([])
const busy = ref(false)
const formErr = useFormError()
const hits = computed(() => searchSources(items.value ?? [], q.value))
// 選んだ物は検索で隠れても残す
const picked = computed(() => (items.value ?? []).filter((x) => sel.value.includes(x.gacha_set_id)))
const added = computed(() => addedTagNames(picked.value))

async function open() {
  q.value = ''; sel.value = []; formErr.clear(); items.value = null; sh.open()
  try { items.value = await api.importSources(props.pid) } catch (e) { items.value = []; formErr.set(errText(e, '取り込めるガチャを読めませんでした'), ['sel']) }
}
defineExpose({ open })

async function run() {
  formErr.clear()
  if (!picked.value.length) { formErr.set('取り込むガチャを選んでください', ['sel']); return }
  if (picked.value.length > 50) { formErr.set('一度に取り込めるのは 50 個までです', ['sel']); return }
  busy.value = true
  try {
    const r = await api.importSets(props.pid, picked.value.map((x) => ({ gacha_set_id: x.gacha_set_id, mode: x.mode })))
    toast(`${num(r.items.length)} 個のガチャを取り込みました`)
    // 知らせるのは窓が閉じて開いた所へフォーカスが戻った後。閉じる前に読み直すと、空の時の開くボタンが消えてフォーカスが body へ落ちる
    const d = dlg.value
    if (d?.open) d.addEventListener('close', () => emit('done'), { once: true }); else emit('done')
    sh.close()
  } catch (e) { formErr.set(errText(e, '取り込めませんでした'), ['sel']) } finally { busy.value = false }
}
</script>

<template>
  <dialog ref="dlg" class="sheet csheet" aria-labelledby="is-h" @cancel="sh.onCancel">
    <div class="sheet-grab" v-on="sh.grab"><span class="sheet-grip" aria-hidden="true" /><div class="sheet-head"><h2 id="is-h">既存のガチャの取り込み</h2><button class="btn icon quiet" type="button" aria-label="閉じる" @click="sh.close()"><Icon name="x" /></button></div></div>
    <form class="stack" novalidate @submit.prevent="run">
      <label class="field">ガチャを検索<input v-model="q" type="search" autocomplete="off" placeholder="ガチャ名・イベント名" /></label>
      <p v-if="items == null" class="small muted" aria-live="polite">読み込み中…</p>
      <div v-else class="srcs" role="group" aria-label="取り込むガチャ" :aria-describedby="formErr.describedBy('sel')">
        <label v-for="x in hits" :key="x.gacha_set_id" class="check src"><input v-model="sel" type="checkbox" :value="x.gacha_set_id" v-bind="formErr.fieldAttrs('sel')" @change="formErr.clear()" />
          <span class="grow"><span class="title">{{ x.name }}</span><span class="sub num">{{ x.mode === 'move' ? '単体 · 移動' : `${x.project_name} · コピー` }}<template v-if="x.last_rolled_at"> · 最後に実行した日 {{ dateText(x.last_rolled_at) }}</template></span></span></label>
        <p v-if="!hits.length" class="small muted">{{ q.trim() ? `「${q.trim()}」に合うガチャはありません` : '取り込めるガチャがありません' }}</p>
      </div>
      <div class="small" aria-live="polite">
        <p v-if="picked.length" class="num">{{ num(picked.length) }} 個を選択中</p>
        <p v-if="added.length">等級「{{ added.join('・') }}」がこのイベントに無いので、取り込む場合に追加します。</p>
      </div>
      <FormError :error-id="formErr.errorId" :message="formErr.message.value" />
      <button class="btn primary block" type="submit" :disabled="busy">取り込む</button>
    </form>
  </dialog>
</template>
