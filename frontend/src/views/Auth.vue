<script setup lang="ts">
import TermsBox from '../components/TermsBox.vue'
import FormError from '../components/FormError.vue'
import { computed, ref, watch } from 'vue'
import { useFormError } from '../composables/formError.ts'
import { useRoute, useRouter } from 'vue-router'
import PubShell from '../components/PubShell.vue'
import Icon from '../components/Icon.vue'
import { api, ApiError } from '../api/index.ts'
import { registrationOpen, user } from '../store/session.ts'
import { rememberImport } from '../domain/imported.ts'
import { ws, ready, snapshot } from '../store/workspace.ts'
import { toast } from '../toast.ts'
import { features } from '../store/features.ts'
import { paid } from '../api/paid.ts'
import { normalizeCode, signupInviteToast } from '../domain/plan.ts'
import { cancelled, loginWithPasskey } from '../domain/passkey.ts'
import { homeOf, modeOf, viewerEntry } from '../domain/mode.ts'
import OAuthButtons from '../components/OAuthButtons.vue'
import { oauthMessage, TERMS_REQUIRED } from '../domain/oauth.ts'

const props = defineProps<{ mode: 'signup' | 'login' }>()
const route = useRoute()
const router = useRouter()
const nextQ = computed(() => (typeof route.query.next === 'string' && route.query.next.startsWith('/') && !route.query.next.startsWith('//') ? route.query.next : null))
// 行き先の指定が無ければ、最後に使った方の最初の画面（参加者は受け取った景品）
const next = computed(() => nextQ.value ?? (features.value.billing ? homeOf(modeOf(user.value)) : '/p'))

const email = ref(typeof route.query.email === 'string' ? route.query.email : '')
const password = ref('')
const username = ref('')
const formErr = useFormError()
const importErr = useFormError()
const initOauth = oauthMessage(route.query.oauth)
if (initOauth) formErr.set(initOauth, [])
const busy = ref(false)
const showPw = ref(false)
const step = ref<'form' | 'import'>('form')
const agreed = ref(false)
watch([email, password, agreed, () => props.mode], () => { if (formErr.message.value) formErr.clear() })
// 招待コード（BILLING_ENABLED の設置だけ）。/signup?invite=コード で開いて入った状態。打ち間違いでも作成は止めない
const inviteCode = ref(typeof route.query.invite === 'string' ? route.query.invite : '')
// ログイン済みの人が招待リンクを開いた時: 作成ではなく、プランのページの入力欄にコードを入れて開く（作成後も入力できる）
let submitted = false
watch([user, () => features.value.billing], () => {
  if (props.mode === 'signup' && !submitted && user.value && features.value.billing && inviteCode.value.trim())
    router.replace({ path: '/plan', query: { invite: normalizeCode(inviteCode.value) } })
}, { immediate: true })

async function submit() {
  submitted = true
  formErr.clear()
  if (props.mode === 'signup' && !agreed.value) { formErr.set(TERMS_REQUIRED, ['terms']); return }
  busy.value = true
  try {
    user.value = props.mode === 'signup'
      ? await api.register({ email: email.value, password: password.value, username: username.value || undefined, agree_terms: true })
      : await api.login({ email: email.value, password: password.value })
    // 受け取りリンク・受け取った景品から来た人は参加者として開く（見せ方だけ）
    if (user.value && features.value.billing && viewerEntry(nextQ.value) && modeOf(user.value) !== 'viewer') {
      try { await paid.setMode('viewer'); user.value = { ...user.value, last_mode: 'viewer' } } catch { /* 見せ方だけなので止めない */ }
    }
    if (props.mode === 'signup' && features.value.billing && inviteCode.value.trim()) {
      let t = signupInviteToast('not_found', false)
      try { const r = await paid.applyCode(inviteCode.value); t = signupInviteToast(r.status, r.email_verified) } catch { /* 下の 1 行で知らせる */ }
      if (t) toast(t.text, t.action ? { label: t.action, run: () => router.push('/plan') } : undefined)
    }
    if (props.mode === 'signup' && ready.value && ws.gachas.length > 0 && !route.query.next) step.value = 'import'
    else router.replace(next.value)
  } catch (e) {
    formErr.set(e instanceof ApiError ? e.message : '通信できませんでした', ['email', 'password'])
  } finally {
    busy.value = false
  }
}

async function passkey() {
  formErr.clear()
  busy.value = true
  try { user.value = await loginWithPasskey(); router.replace(next.value) }
  catch (e) { if (!cancelled(e)) formErr.set(e instanceof ApiError ? e.message : 'パスキーでログインできませんでした', []) }
  finally { busy.value = false }
}

async function doImport() {
  importErr.clear()
  busy.value = true
  try {
    const r = await api.importLocal(snapshot())
    if (user.value) rememberImport(localStorage, user.value.id, r.project_id)
    toast(`${Object.keys(r.gacha_set_ids).length} 個のガチャを取り込みました`)
    router.replace(`/p/${r.project_id}`)
  } catch (e) {
    importErr.set(e instanceof ApiError ? e.message : '取り込めませんでした', [])
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PubShell narrow>
    <form v-if="step === 'form'" class="card auth-card" novalidate @submit.prevent="submit">
      <div class="card-b">
        <RouterLink v-if="mode === 'signup'" class="linkish up" to="/"><Icon name="back" size="sm" />トップへ</RouterLink>
        <h1>{{ mode === 'signup' ? 'アカウント作成' : 'ログイン' }}</h1>
        <p v-if="mode === 'login' && nextQ" class="small muted">この画面を表示するには、ログインしてください。</p>
        <div class="field">
          <label for="au-email">メールアドレス<span class="req">必須</span></label>
          <input id="au-email" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required v-bind="formErr.fieldAttrs('email')" />
        </div>
        <div v-if="mode === 'signup' && features.billing" class="field">
          <label for="au-invite">招待コード</label>
          <input id="au-invite" v-model="inviteCode" class="num" name="invite" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="12" placeholder="K7PM-Q4XA" aria-describedby="au-invite-h" />
          <span id="au-invite-h" class="hint">招待コードがない場合は、空欄のまま作成できます。</span>
        </div>
        <div v-if="mode === 'signup'" class="field">
          <label for="au-name">ユーザー名</label>
          <input id="au-name" v-model="username" name="username" autocomplete="nickname" maxlength="40" aria-describedby="au-name-h" />
          <span id="au-name-h" class="hint">参加者には表示されません。後で変更できます。</span>
        </div>
        <div class="field">
          <label for="au-pass">パスワード<span class="req">必須</span></label>
          <span class="pw">
            <input id="au-pass" v-model="password" name="password" :type="showPw ? 'text' : 'password'" minlength="8" maxlength="100" required
              :autocomplete="mode === 'signup' ? 'new-password' : 'current-password'"
              v-bind="formErr.fieldAttrs('password', mode === 'signup' ? 'pw-rule' : undefined)" />
            <button class="btn icon" type="button" :aria-label="showPw ? 'パスワードを隠す' : 'パスワードを表示'" :aria-pressed="showPw" @click="showPw = !showPw"><Icon :name="showPw ? 'eyeOff' : 'eye'" /></button>
          </span>
          <span v-if="mode === 'signup'" id="pw-rule" class="hint">8 文字以上</span>
        </div>
        <TermsBox v-if="mode === 'signup'" v-model="agreed" :invalid="formErr.isInvalid('terms')" :described-by="formErr.describedBy('terms')" />
        <FormError :error-id="formErr.errorId" :message="formErr.message.value" />
        <button class="btn primary big block" type="submit" :disabled="busy" :aria-busy="busy">{{ mode === 'signup' ? 'アカウント作成' : 'ログイン' }}</button>
        <button v-if="mode === 'login' && features.passkey" class="btn block" type="button" :disabled="busy" @click="passkey"><Icon name="lock" size="sm" />パスキーでログイン</button>
        <OAuthButtons :invite="mode === 'signup' && features.billing ? inviteCode : undefined" :next="typeof route.query.next === 'string' ? route.query.next : undefined"
          :signup="mode === 'signup'" :agreed="agreed" @need-agree="formErr.set(TERMS_REQUIRED, ['terms'])" />
        <template v-if="mode === 'login'">
          <RouterLink class="linkish" :to="{ path: '/forgot', query: email ? { email } : {} }">パスワードを忘れた</RouterLink>
          <div class="auth-alt">
            <p class="small muted">アカウントがまだない場合</p>
            <div class="od-cluster">
              <RouterLink v-if="registrationOpen" class="btn" :to="{ path: '/signup', query: route.query }">アカウント作成</RouterLink>
              <RouterLink class="btn quiet" to="/local">登録せずに試用</RouterLink>
            </div>
          </div>
        </template>
        <template v-else>
          <p class="small muted">アカウントを作成すると、参加者に受け取りリンクを送れるようになります。</p>
          <RouterLink class="linkish end" :to="{ path: '/login', query: route.query }">ログインはこちら</RouterLink>
        </template>
      </div>
    </form>

    <section v-else class="card auth-card" aria-labelledby="imp">
      <div class="card-b">
        <h1 id="imp">この端末のガチャ {{ ws.gachas.length }} 個を取り込みますか</h1>
        <ul class="rows bordered">
          <li v-for="g in ws.gachas" :key="g.local_id"><span class="row-main"><span class="row-title">{{ g.name }}</span><span class="row-sub num">景品 {{ g.prizes.length }}</span></span></li>
        </ul>
        <p class="small muted">引いた記録は取り込まれません。</p>
        <FormError :error-id="importErr.errorId" :message="importErr.message.value" />
        <button class="btn primary big block" type="button" :disabled="busy" @click="doImport">取り込む</button>
        <RouterLink class="btn block" to="/p" replace>あとで</RouterLink>
      </div>
    </section>
  </PubShell>
</template>
