<script setup lang="ts">
// サイト管理の Discord（2026-11-22）: Bot のトークンなどを入れる。値は返らないので、入っているかだけを出す。
// 画面から入れた値があればそれを使い、無ければサーバーの環境変数の値を使う。
import { onMounted, ref } from 'vue'
import Icon from '../Icon.vue'
import { api, type DiscordSecretKey, type DiscordSecrets } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText } from './util.ts'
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
  if (!confirm(`画面から入れた${r.label}を消します。サーバーの環境変数に値があればそれに戻ります。`)) return
  busy.value = true
  try { st.value = await api.adminSaveDiscord({ clear: [r.key] }); toast('消しました') }
  catch (e) { toast(errText(e, '消せませんでした')) } finally { busy.value = false }
}
</script>

<template>
  <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
  <p v-if="st && !err" class="gw" :class="{ ok: gw().ok }" role="status"><span class="dot" aria-hidden="true" />{{ gw().text }}</p>
  <form v-if="st && !err" class="stack" novalidate @submit.prevent="save">
    <div v-for="r in rows" :key="r.key" class="row end">
      <label class="field grow">
        <span class="lbl">{{ r.label }}<span class="badge" :class="{ accent: st[r.key].configured }">{{ st[r.key].configured ? '設定済み' : '未設定' }}</span></span>
        <input v-model="vals[r.key]" :type="r.key === 'discord_client_id' ? 'text' : 'password'" autocomplete="off" spellcheck="false"
          :placeholder="st[r.key].configured ? '入れ替えるときだけ入れる' : ''" />
      </label>
      <button v-if="st[r.key].saved" class="btn icon quiet" type="button" :aria-label="`${r.label}を消す`" :disabled="busy" @click="clear(r)"><Icon name="trash" size="sm" /></button>
    </div>
    <button class="btn" type="submit" :disabled="busy || !dirty()">保存</button>
  </form>
</template>

<style scoped>
.lbl { display: flex; align-items: center; gap: var(--space-2); }
.end { align-items: end; }
.gw { display: flex; align-items: center; gap: var(--space-2); margin: 0 0 var(--space-2); font-weight: 600; color: var(--color-muted-foreground); }
.gw.ok { color: var(--color-foreground); }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--color-muted-foreground); }
.gw.ok .dot { background: #16a34a; }
</style>
