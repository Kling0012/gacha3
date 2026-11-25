<script setup lang="ts">
// 設定のログインのタブ（/settings/login、2026-11-24 設計案 v13 のセキュリティ）: ログインの方法。普段あまり触らない設定なので主な画面とは別のページ。
// パスワード・パスキー（追加・名前の変更・削除は行の右端）。外部ログインの連携は段 5 でここに入る。
import { onMounted, ref } from 'vue'
import Icon from '../../components/Icon.vue'
import SettingsTabs from '../../components/SettingsTabs.vue'
import { ApiError } from '../../api/index.ts'
import { paid, type Identity, type Security } from '../../api/paid.ts'
import { useRoute } from 'vue-router'
import { oauthMessage } from '../../domain/oauth.ts'
import { addPasskey, cancelled } from '../../domain/passkey.ts'
import { features } from '../../store/features.ts'
import { toast } from '../../toast.ts'

const s = ref<Security | null>(null)
const err = ref('')
const busy = ref(false)
const askDisable = ref(false)
const editing = ref<number | null>(null)
const draft = ref('')

// 外部サービスの連携（段 5）。鍵のある提供元だけ並べる
const NAMES: Record<string, string> = { google: 'Google', discord: 'Discord', x: 'X' }
const linked = ref<Identity[]>([])
const route = useRoute()
const providers = () => (['google', 'discord', 'x'] as const).filter((p) => features.value.oauth[p])
const ident = (p: string) => linked.value.find((i) => i.provider === p)
onMounted(async () => {
  const m = oauthMessage(route.query.oauth)
  if (m) toast(m)
  try {
    if (features.value.passkey) s.value = await paid.security()
    else s.value = { has_password: true, password_disabled: false, passkeys: [] }
    linked.value = (await paid.identities()).items
  } catch (e) { err.value = e instanceof ApiError ? e.message : '読み込めませんでした' }
})
async function unlink(p: string) {
  if (!confirm(`${NAMES[p]} の連携を解除しますか`)) return
  const r = await act(() => paid.unlinkIdentity(p), '連携を解除しました')
  if (r) linked.value = r.items
}
async function act<T>(fn: () => Promise<T>, done?: string): Promise<T | undefined> {
  busy.value = true
  try { const r = await fn(); if (done) toast(done); return r }
  catch (e) { if (!cancelled(e)) toast(e instanceof ApiError ? e.message : '処理できませんでした') }
  finally { busy.value = false }
}
async function add() {
  const r = await act(() => addPasskey(), 'パスキーを追加しました')
  if (r) { s.value = r; askDisable.value = r.ask_disable_password }
}
async function disablePw() { const r = await act(() => paid.disablePassword(), 'パスワードを無効にしました'); if (r) s.value = r; askDisable.value = false }
async function enablePw() { const r = await act(() => paid.enablePassword(), 'パスワードを有効にしました'); if (r) s.value = r }
function startEdit(id: number, name: string | null) { editing.value = id; draft.value = name ?? '' }
async function save(id: number) {
  const r = await act(() => paid.renamePasskey(id, draft.value), '名前を変更しました')
  if (r) { s.value = r; editing.value = null }
}
async function remove(id: number, name: string | null) {
  if (!confirm(`「${name ?? 'パスキー'}」を削除しますか`)) return
  const r = await act(() => paid.deletePasskey(id), '削除しました')
  if (r) s.value = r
}
const date = (v: string | null) => (v ? new Date(v).toLocaleDateString('ja-JP') : '')
</script>

<template>
  <main id="main" class="page wide" tabindex="-1">
    <header class="bar"><h1>設定</h1></header>
    <SettingsTabs />
    <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
    <div v-if="s" class="cols">
      <section v-if="features.passkey" class="panel" aria-labelledby="h-pk">
        <div class="head">
          <h2 id="h-pk">パスキー</h2>
          <button class="btn primary" type="button" :disabled="busy" @click="add"><Icon name="plus" size="sm" />パスキーを追加</button>
        </div>
        <div v-if="askDisable" class="ask" role="alertdialog" aria-labelledby="ask-h">
          <p id="ask-h" class="grow">パスワードを無効にしますか</p>
          <button class="btn" type="button" :disabled="busy" @click="disablePw">無効にする</button>
          <button class="btn primary" type="button" @click="askDisable = false">そのまま使う</button>
        </div>
        <ul v-if="s.passkeys.length" class="list">
          <li v-for="p in s.passkeys" :key="p.id" class="item">
            <template v-if="editing === p.id">
              <form class="row grow" @submit.prevent="save(p.id)">
                <label class="grow"><span class="sr-only">名前</span><input v-model="draft" maxlength="100" required /></label>
                <button class="btn primary" type="submit" :disabled="busy || !draft.trim()">保存</button>
                <button class="btn" type="button" @click="editing = null">取り消し</button>
              </form>
            </template>
            <template v-else>
              <Icon name="lock" size="sm" />
              <span class="grow"><span class="title">{{ p.name }}</span>
                <span class="sub">追加 {{ date(p.created_at) }}<template v-if="p.last_used_at"> ・ 最終使用 {{ date(p.last_used_at) }}</template></span></span>
              <button class="btn quiet" type="button" @click="startEdit(p.id, p.name)">名前を変更</button>
              <button class="btn icon quiet" type="button" :aria-label="`${p.name} を削除`" @click="remove(p.id, p.name)"><Icon name="trash" /></button>
            </template>
          </li>
        </ul>
        <p v-else class="small muted">パスキーはまだありません</p>
      </section>

      <section class="panel" aria-labelledby="h-pw">
        <h2 id="h-pw">パスワード</h2>
        <template v-if="s.has_password">
          <p class="row"><Icon :name="s.password_disabled ? 'x' : 'check'" size="sm" />{{ s.password_disabled ? '無効' : '有効' }}</p>
          <div class="row wrap">
            <button v-if="s.password_disabled" class="btn" type="button" :disabled="busy" @click="enablePw">パスワードを有効にする</button>
            <button v-else-if="s.passkeys.length" class="btn" type="button" :disabled="busy" @click="disablePw">パスワードを無効にする</button>
            <RouterLink class="btn quiet" to="/forgot">パスワードの再設定</RouterLink>
          </div>
        </template>
        <p v-else class="small muted">外部サービスでログインしている</p>
      </section>

      <section v-if="providers().length" class="panel" aria-labelledby="h-oa">
        <h2 id="h-oa">外部サービスの連携</h2>
        <ul class="list">
          <li v-for="p in providers()" :key="p" class="item">
            <span class="grow"><span class="title">{{ NAMES[p] }}</span>
              <span class="sub">{{ ident(p) ? (ident(p)!.email || '連携済み') : '未連携' }}</span></span>
            <button v-if="ident(p) && ident(p)!.removable" class="btn" type="button" :disabled="busy" @click="unlink(p)">連携を解除</button>
            <span v-else-if="ident(p)" class="badge">連携済み</span>
            <a v-else class="btn primary" :href="`/api/auth/oauth/${p}/start?mode=link`">{{ NAMES[p] }} と連携</a>
          </li>
        </ul>
      </section>
    </div>
  </main>
</template>

<style scoped>
.cols { display: grid; gap: var(--space-3); }
@media (min-width: 900px) { .cols { grid-template-columns: 3fr 2fr; align-items: start; } }
.panel { display: grid; gap: var(--space-3); padding: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); }
.panel h2 { font-size: var(--text-md); }
.head { display: flex; align-items: center; justify-content: space-between; gap: var(--space-2); flex-wrap: wrap; }
.ask { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); padding: var(--space-3); border: 1px solid var(--color-primary); border-radius: var(--radius-md); }
.ask .grow { flex: 1; min-width: 10em; font-weight: 700; }
.item { display: flex; align-items: center; gap: var(--space-2); }
.wrap { flex-wrap: wrap; }
</style>
