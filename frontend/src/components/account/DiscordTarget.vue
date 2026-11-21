<script setup lang="ts">
// リスナーの Discord 個人チャンネルの Webhook。設定すると回すたびに結果と受け取りリンクが届く。
import { ref, watch } from 'vue'
import Icon from '../Icon.vue'
import { api } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText } from './util.ts'

const props = defineProps<{ pid: number; tid: number }>()
const state = ref<{ set: boolean; hint: string | null } | null>(null)
const url = ref('')
const error = ref('')
const busy = ref(false)

watch(() => props.tid, async () => { state.value = null; try { state.value = await api.targetDiscord(props.pid, props.tid) } catch { state.value = { set: false, hint: null } } }, { immediate: true })

async function save() {
  error.value = ''
  busy.value = true
  try { state.value = await api.setTargetDiscord(props.pid, props.tid, url.value.trim()); url.value = ''; toast('送り先を設定しました') } catch (e) { error.value = errText(e, '設定できませんでした') } finally { busy.value = false }
}
async function test() {
  busy.value = true
  try { await api.testTargetDiscord(props.pid, props.tid); toast('送りました。Discord を確かめてください') } catch (e) { toast(errText(e, '送れませんでした')) } finally { busy.value = false }
}
async function remove() {
  busy.value = true
  try { await api.deleteTargetDiscord(props.pid, props.tid); state.value = { set: false, hint: null }; toast('外しました') } catch (e) { toast(errText(e, '外せませんでした')) } finally { busy.value = false }
}
</script>

<template>
  <section class="section stack" aria-labelledby="dc-h">
    <h2 id="dc-h">Discord に送る</h2>
    <div v-if="state?.set" class="row">
      <span class="grow"><span class="title"><Icon name="check" size="sm" />送り先あり</span> <span class="small muted num">{{ state.hint }}</span></span>
      <button class="btn quiet" type="button" :disabled="busy" @click="test">試しに送る</button>
      <button class="btn icon quiet" type="button" aria-label="Discord の送り先を外す" :disabled="busy" @click="remove"><Icon name="x" /></button>
    </div>
    <form v-else-if="state" class="row end" novalidate @submit.prevent="save">
      <label class="field grow">Webhook URL
        <input v-model="url" type="url" inputmode="url" placeholder="https://discord.com/api/webhooks/…" autocomplete="off" spellcheck="false" :aria-invalid="!!error" aria-describedby="dc-err" @input="error = ''" />
      </label>
      <button class="btn" type="submit" :disabled="busy || !url.trim()">設定</button>
    </form>
    <p id="dc-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
  </section>
</template>

<style scoped>
.end { align-items: end; }
.title { display: inline-flex; gap: var(--space-1); align-items: center; font-weight: 600; }
</style>
