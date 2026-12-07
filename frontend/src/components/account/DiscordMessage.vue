<script setup lang="ts">
// Discord に送る結果の本文の 1 行目（#384）。DiscordFeed が Bot をつないだ配信者にだけ出す。未設定は既定の文面
import { computed, ref } from 'vue'
import Icon from '../Icon.vue'
import { api } from '../../api/index.ts'
import { DEFAULT_TEMPLATE, previewOf, TEMPLATE_MAX, TOKENS } from '../../domain/discordMessage.ts'
import { toast } from '../../toast.ts'
import { errText } from './util.ts'

const props = defineProps<{ pid: number; sendLink: boolean }>()
const saved = ref<string | null>(null)
const draft = ref(DEFAULT_TEMPLATE)
const loaded = ref(false)
const busy = ref(false)
const error = ref('')
const box = ref<HTMLTextAreaElement>()

api.discordMessage(props.pid).then((t) => { saved.value = t; draft.value = t ?? DEFAULT_TEMPLATE; loaded.value = true })
  .catch((e) => { error.value = errText(e, '読み込めませんでした') })

const dirty = computed(() => draft.value !== (saved.value ?? DEFAULT_TEMPLATE))
const over = computed(() => [...draft.value].length > TEMPLATE_MAX) // サーバーと同じ数え方
const preview = computed(() => previewOf(draft.value, props.sendLink))
const message = computed(() => (over.value ? `文面は ${TEMPLATE_MAX} 字までです` : error.value))

function insert(k: string) {
  const el = box.value!
  el.setRangeText(`#${k}#`, el.selectionStart, el.selectionEnd, 'end')
  draft.value = el.value
  el.focus()
}
async function save(template: string | null, done: string, undo?: { label: string; run: () => void }) {
  error.value = ''; busy.value = true
  try {
    saved.value = await api.saveDiscordMessage(props.pid, template)
    draft.value = saved.value ?? DEFAULT_TEMPLATE
    toast(done, undo)
  } catch (e) { error.value = errText(e, '保存できませんでした') } finally { busy.value = false }
}
const submit = () => save(draft.value === DEFAULT_TEMPLATE || !draft.value.trim() ? null : draft.value, '文面を保存しました')
function reset() {
  const before = saved.value
  if (before == null) { draft.value = DEFAULT_TEMPLATE; return }
  void save(null, '既定の文面に戻しました', { label: '元に戻す', run: () => void save(before, '文面を戻しました') })
}
</script>

<template>
  <details class="fold">
    <summary>Discord の文面<span class="val">{{ !loaded ? '' : saved == null ? '既定の文面' : '変更済み' }}</span></summary>
    <form class="body" @submit.prevent="submit">
      <label class="field">結果の 1 行目
        <textarea ref="box" v-model="draft" rows="3" :disabled="!loaded" :aria-invalid="over" aria-describedby="dm-err" />
      </label>
      <div class="dm-tokens" role="group" aria-label="差し込みの追加">
        <button v-for="k in TOKENS" :key="k" class="fchip" type="button" :disabled="!loaded" @click="insert(k)">#{{ k }}#</button>
      </div>
      <div class="field">見本<p class="dm-preview">{{ preview }}</p></div>
      <p id="dm-err" class="err" role="alert"><template v-if="message"><Icon name="alert" size="sm" />{{ message }}</template></p>
      <div class="ac-acts">
        <button class="btn primary" type="submit" :disabled="!loaded || busy || over || !dirty">保存</button>
        <button class="btn quiet" type="button" :disabled="!loaded || busy || (saved == null && !dirty)" @click="reset">既定に戻す</button>
      </div>
    </form>
  </details>
</template>

<style scoped>
.dm-tokens { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.dm-preview { margin: 0; padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-muted); color: var(--color-foreground); font-weight: 400; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
