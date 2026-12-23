<script setup lang="ts">
// 運営の Discord（2026-11-22）: Bot のトークンなどを入れる。値は返らないので、入っているかだけを出す。
// 画面から入れた値があればそれを使い、無ければサーバーの環境変数の値を使う。
import { onMounted, ref } from 'vue'
import Icon from '../Icon.vue'
import { api, type DiscordSecretKey, type DiscordSecrets } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { useConfirm } from '../../composables/confirm.ts'
import { errText } from './util.ts'

const { confirm } = useConfirm()
import { gatewayText } from '../../domain/gatewayText.ts'

const rows: { key: DiscordSecretKey; label: string }[] = [
  { key: 'discord_bot_token', label: 'Bot のトークン' },
  { key: 'discord_client_id', label: 'クライアント ID' },
  { key: 'discord_client_secret', label: 'クライアントシークレット' },
]
const st = ref<DiscordSecrets | null>(null)
const vals = ref<Record<DiscordSecretKey, string>>({ discord_bot_token: '', discord_client_id: '', discord_client_secret: '' })
const busy = ref(false)
const err = ref('')

onMounted(async () => {
  try { st.value = await api.adminDiscord() } catch (e) { err.value = errText(e, '読めませんでした') }
})
const gw = () => gatewayText(st.value?.gateway)
async function refresh() { try { st.value = await api.adminDiscord() } catch { /* そのまま */ } }
const dirty = () => rows.some((r) => vals.value[r.key].trim())

async function save() {
  busy.value = true
  try {
    const body: Partial<Record<DiscordSecretKey, string>> = {}
    for (const r of rows) if (vals.value[r.key].trim()) body[r.key] = vals.value[r.key].trim()
    st.value = await api.adminSaveDiscord(body)
    setTimeout(refresh, 5000)
    vals.value = { discord_bot_token: '', discord_client_id: '', discord_client_secret: '' }
    toast('保存しました')
  } catch (e) { toast(errText(e, '保存できませんでした')) } finally { busy.value = false }
}
async function clear(r: { key: DiscordSecretKey; label: string }) {
  if (!await confirm({
    title: `画面から入れた${r.label}を削除しますか？`,
    message: 'サーバーの環境変数に値があればそれに戻ります。',
    confirmLabel: '削除する',
    tone: 'danger',
  })) return
  busy.value = true
  try { st.value = await api.adminSaveDiscord({ clear: [r.key] }); toast('削除しました') }
  catch (e) { toast(errText(e, '削除できませんでした')) } finally { busy.value = false }
}
</script>

<template>
  <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
  <div v-if="st && !err" class="acct-stack">
    <section class="card" aria-labelledby="ds-st-h">
      <div class="card-h"><h2 id="ds-st-h">Bot</h2></div>
      <p class="card-b ac-gw" :class="{ ok: gw().ok }" role="status"><span class="ac-dot" aria-hidden="true" />{{ gw().text }}</p>
    </section>
    <section class="card" aria-labelledby="ds-h">
      <div class="card-h"><h2 id="ds-h">鍵</h2></div>
      <form class="card-b stack" novalidate @submit.prevent="save">
        <p class="small muted">値は表示されません。入れ替える場合だけ入力してください。</p>
        <div v-for="r in rows" :key="r.key" class="ac-acts">
          <label class="field grow">
            <span class="ac-ds-lbl">{{ r.label }}<span class="badge" :class="{ ok: st[r.key].configured }">{{ st[r.key].configured ? '設定済み' : '未設定' }}</span></span>
            <input v-model="vals[r.key]" :type="r.key === 'discord_client_id' ? 'text' : 'password'" autocomplete="off" spellcheck="false" />
          </label>
          <button v-if="st[r.key].saved" class="btn icon quiet" type="button" :aria-label="`${r.label}を削除`" :disabled="busy" @click="clear(r)"><Icon name="trash" size="sm" /></button>
        </div>
        <button class="btn primary start" type="submit" :disabled="busy || !dirty()">保存</button>
      </form>
    </section>
  </div>
</template>
