<script setup lang="ts">
// ウォッチパーティー（2026-11-22 C-9）: 回した結果を共有 URL の見る人へ流す。既定はオフ。
// 始めるのは 1 押しで URL もコピーする。前に作った URL はサーバーが覚えていて使い回す
import { computed, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import { api, type WatchState } from '../../api/index.ts'
import { copyText, toast } from '../../toast.ts'
import { errText } from './util.ts'

const props = defineProps<{ pid: number }>()
const w = ref<WatchState | null>(null)
const busy = ref(false)
const error = ref('')

watch(() => props.pid, async () => {
  w.value = null; error.value = ''
  try { w.value = await api.watchState(props.pid) } catch { w.value = null }
}, { immediate: true })

const url = computed(() => (w.value?.code ? `${location.origin}/w/${w.value.code}` : ''))

async function save(on: boolean, renew = false) {
  error.value = ''; busy.value = true
  try {
    w.value = await api.saveWatch(props.pid, { on, renew })
    if (on) toast((await copyText(url.value)) ? (renew ? '新しい URL をコピーしました' : 'ウォッチパーティーを始めて URL をコピーしました') : 'ウォッチパーティーを始めました')
    else toast('ウォッチパーティーを終えました')
  } catch (e) { error.value = errText(e, '切り替えられませんでした') } finally { busy.value = false }
}
async function copy() { toast((await copyText(url.value)) ? 'URL をコピーしました' : 'コピーできませんでした') }
</script>

<template>
  <section v-if="w" class="section" aria-labelledby="watch-h">
    <h2 id="watch-h" class="sr-only">ウォッチパーティー</h2>
    <button v-if="!w.on" class="btn block" type="button" :disabled="busy" @click="save(true)"><Icon name="eye" size="sm" />ウォッチパーティーを始める</button>
    <div v-else class="list">
      <div class="item">
        <span class="badge accent">配信中</span>
        <a class="grow sub url" :href="url" target="_blank" rel="noopener">{{ url }}</a>
      </div>
      <div class="item acts">
        <button class="btn primary" type="button" @click="copy"><Icon name="copy" size="sm" />URL をコピー</button>
        <button class="btn" type="button" :disabled="busy" @click="save(false)">終える</button>
        <button class="btn quiet" type="button" :disabled="busy" @click="save(true, true)"><Icon name="refresh" size="sm" />URL を作り直す</button>
      </div>
    </div>
    <p class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
  </section>
</template>

<style scoped>
.url { overflow-wrap: anywhere; color: inherit; }
.acts { flex-wrap: wrap; }
.acts .btn { flex: 1 1 auto; }
</style>
