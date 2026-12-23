<script setup lang="ts">
// 設定のログインと安全（/settings/login、docs/design/mock の viewSecurity）: ログインの方法。普段あまり触らない設定なので主な画面とは別のページ。
// パスワード・パスキー（追加・名前の変更・削除は行の右端）。外部ログインの連携は段 5 でここに入る。
import { nextTick, onMounted, ref } from 'vue'
import Icon from '../../components/Icon.vue'
import SettingsTabs from '../../components/SettingsTabs.vue'
import { ApiError } from '../../api/index.ts'
import { paid, type Identity, type Security } from '../../api/paid.ts'
import { useRoute } from 'vue-router'
import { oauthMessage } from '../../domain/oauth.ts'
import { addPasskey, cancelled } from '../../domain/passkey.ts'
import { features, featuresLoaded } from '../../store/features.ts'
import { toast } from '../../toast.ts'

const s = ref<Security | null>(null)
const err = ref('')
const busy = ref(false)
const askDisable = ref(false)
const disableDlg = ref<HTMLDialogElement>()
const addBtn = ref<HTMLButtonElement>()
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
    await featuresLoaded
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
  if (r) {
    s.value = r
    askDisable.value = r.ask_disable_password
    if (r.ask_disable_password) {
      await nextTick()
      if (askDisable.value && !disableDlg.value?.open) {
        addBtn.value?.focus()
        disableDlg.value?.showModal()
      }
    }
  }
}
async function disablePw() {
  const r = await act(() => paid.disablePassword(), 'パスワードを無効にしました')
  if (r) s.value = r
  disableDlg.value?.close()
  askDisable.value = false
}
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
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <header class="ph">
        <div class="ph-t">
          <h1>ログインと安全</h1>
          <p class="ph-lead">ログインの方法です。</p>
        </div>
      </header>
      <p v-if="err" class="err" role="alert"><Icon name="alert" size="sm" />{{ err }}</p>
      <div v-if="s" class="acct-stack">
        <section v-if="features.passkey" class="card" aria-labelledby="h-pk">
          <div class="card-h">
            <h2 id="h-pk">パスキー</h2>
            <button ref="addBtn" class="btn" type="button" :disabled="busy" @click="add"><Icon name="plus" size="sm" />パスキーを追加</button>
          </div>
          <ul v-if="s.passkeys.length" class="list">
            <li v-for="p in s.passkeys" :key="p.id" class="item wrap">
              <form v-if="editing === p.id" class="row wrap grow" @submit.prevent="save(p.id)">
                <label class="grow"><span class="sr-only">名前</span><input v-model="draft" maxlength="100" required /></label>
                <button class="btn primary" type="submit" :disabled="busy || !draft.trim()">保存</button>
                <button class="btn" type="button" @click="editing = null">取り消し</button>
              </form>
              <template v-else>
                <span class="ac-kind" aria-hidden="true"><Icon name="lock" size="sm" /></span>
                <span class="grow"><span class="title">{{ p.name }}</span>
                  <span class="sub num">{{ date(p.created_at) }} に追加<template v-if="p.last_used_at"> · {{ date(p.last_used_at) }} に使用</template></span></span>
                <button class="btn quiet" type="button" @click="startEdit(p.id, p.name)">名前を変更</button>
                <button class="btn icon quiet" type="button" :aria-label="`${p.name} を削除`" @click="remove(p.id, p.name)"><Icon name="trash" /></button>
              </template>
            </li>
          </ul>
          <div v-else class="empty ac-empty"><Icon name="lock" /><p class="small muted">指紋や顔でログインしたい場合は、パスキーを追加してください。</p></div>
        </section>

        <section class="card" aria-labelledby="h-pw">
          <div class="card-h">
            <h2 id="h-pw">パスワード</h2>
            <span v-if="s.has_password" class="badge" :class="{ ok: !s.password_disabled }">{{ s.password_disabled ? '無効' : '使用中' }}</span>
          </div>
          <div class="card-b stack">
            <template v-if="s.has_password">
              <p v-if="features.passkey && !s.password_disabled" class="small muted">パスキーがあれば、パスワードを無効にしてパスキーだけでログインできます。</p>
              <div class="ac-acts">
                <button v-if="s.password_disabled" class="btn" type="button" :disabled="busy" @click="enablePw">パスワードを有効にする</button>
                <button v-else-if="s.passkeys.length" class="btn" type="button" :disabled="busy" @click="disablePw">パスワードを無効にする</button>
                <RouterLink class="btn" to="/forgot">パスワードの再設定</RouterLink>
              </div>
            </template>
            <p v-else class="small muted">外部サービスでログインしています。</p>
          </div>
        </section>

        <section v-if="providers().length" class="card" aria-labelledby="h-oa">
          <div class="card-h"><h2 id="h-oa">外部サービスの連携</h2></div>
          <ul class="list">
            <li v-for="p in providers()" :key="p" class="item wrap">
              <span class="grow"><span class="title">{{ NAMES[p] }}</span>
                <span class="sub">{{ ident(p) ? (ident(p)!.email || '連携済み') : '未連携' }}</span></span>
              <button v-if="ident(p) && ident(p)!.removable" class="btn" type="button" :disabled="busy" @click="unlink(p)">連携を解除</button>
              <span v-else-if="ident(p)" class="badge ok">連携済み</span>
              <a v-else class="btn primary" :href="`/api/auth/oauth/${p}/start?mode=link`">{{ NAMES[p] }} と連携</a>
            </li>
          </ul>
        </section>
      </div>
    </SettingsTabs>
    <dialog ref="disableDlg" class="ac-confirm" role="alertdialog" aria-labelledby="ask-h" @close="askDisable = false">
      <div v-if="askDisable" class="stack">
        <h2 id="ask-h">パスワードを無効にしますか</h2>
        <div class="row ac-end">
          <button class="btn" type="button" :disabled="busy" @click="disablePw">無効にする</button>
          <button class="btn primary" type="button" @click="disableDlg?.close()">そのまま使う</button>
        </div>
      </div>
    </dialog>
  </main>
</template>
