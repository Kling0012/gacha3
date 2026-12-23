<script setup lang="ts">
import TermsBox from '../components/TermsBox.vue'
import FormField from '../components/FormField.vue'
import { computed, nextTick, ref, watch } from 'vue'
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
import { useFieldValidation } from '../composables/formValidation.ts'

const props = defineProps<{ mode: 'signup' | 'login' }>()
const route = useRoute()
const router = useRouter()
const nextQ = computed(() => (typeof route.query.next === 'string' && route.query.next.startsWith('/') && !route.query.next.startsWith('//') ? route.query.next : null))
// 行き先の指定が無ければ、最後に使った方の最初の画面（参加者は受け取った景品）
const next = computed(() => nextQ.value ?? (features.value.billing ? homeOf(modeOf(user.value)) : '/p'))

const formEl = ref<HTMLFormElement>()
const v = useFieldValidation<'email' | 'password' | 'agreed'>(formEl)
const email = ref(typeof route.query.email === 'string' ? route.query.email : '')
const password = ref('')
const username = ref('')
const error = ref(oauthMessage(route.query.oauth))
const busy = ref(false)
const showPw = ref(false)
const step = ref<'form' | 'import'>('form')
const agreed = ref(false)
// 招待コード（BILLING_ENABLED の設置だけ）。/signup?invite=コード で開いて入った状態。打ち間違いでも作成は止めない
const inviteCode = ref(typeof route.query.invite === 'string' ? route.query.invite : '')
// ログイン済みの人が招待リンクを開いた時: 作成ではなく、プランのページの入力欄にコードを入れて開く（作成後も入力できる）
let submitted = false
watch(() => props.mode, () => { v.clearAll(); error.value = '' })
watch([user, () => features.value.billing], () => {
  if (props.mode === 'signup' && !submitted && user.value && features.value.billing && inviteCode.value.trim())
    router.replace({ path: '/plan', query: { invite: normalizeCode(inviteCode.value) } })
}, { immediate: true })

function onNeedAgree() {
  v.setError('agreed', TERMS_REQUIRED)
  void nextTick(() => v.focusFirstInvalid())
}

async function submit() {
  submitted = true
  error.value = ''
  const ok = v.validate({
    email: () => {
      const s = email.value.trim()
      if (!s) return 'メールアドレスを入力してください'
      if (!/^\S+@\S+$/.test(s)) return 'メールアドレスの形式が正しくありません'
      return null
    },
    password: () => {
      if (!password.value) return 'パスワードを入力してください'
      if (props.mode === 'signup' && password.value.length < 8) return 'パスワードは 8 文字以上です'
      return null
    },
    agreed: props.mode === 'signup' ? () => (!agreed.value ? TERMS_REQUIRED : null) : undefined,
  })
  if (!ok) return
  busy.value = true
  try {
    user.value = props.mode === 'signup'
      ? await api.register({ email: email.value.trim(), password: password.value, username: username.value || undefined, agree_terms: true })
      : await api.login({ email: email.value.trim(), password: password.value })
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
    error.value = e instanceof ApiError ? e.message : '通信できませんでした'
  } finally {
    busy.value = false
  }
}

async function passkey() {
  error.value = ''
  busy.value = true
  try { user.value = await loginWithPasskey(); router.replace(next.value) }
  catch (e) { if (!cancelled(e)) error.value = e instanceof ApiError ? e.message : 'パスキーでログインできませんでした' }
  finally { busy.value = false }
}

async function doImport() {
  busy.value = true
  try {
    const r = await api.importLocal(snapshot())
    if (user.value) rememberImport(localStorage, user.value.id, r.project_id)
    toast(`${Object.keys(r.gacha_set_ids).length} 個のガチャを取り込みました`)
    router.replace(`/p/${r.project_id}`)
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '取り込めませんでした'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PubShell narrow>
    <form v-if="step === 'form'" ref="formEl" class="card auth-card" novalidate @submit.prevent="submit">
      <div class="card-b">
        <RouterLink v-if="mode === 'signup'" class="linkish up" to="/"><Icon name="back" size="sm" />トップへ</RouterLink>
        <h1>{{ mode === 'signup' ? 'アカウント作成' : 'ログイン' }}</h1>
        <p v-if="mode === 'login' && nextQ" class="small muted">この画面を表示するには、ログインしてください。</p>
        <FormField id="au-email" label="メールアドレス" required :error="v.errors.email">
          <template #default="{ id, describedBy, invalid }">
            <input :id="id" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required
              :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('email')" />
          </template>
        </FormField>
        <FormField v-if="mode === 'signup' && features.billing" id="au-invite" label="招待コード" hint-id="au-invite-h" hint="招待コードがない場合は、空欄のまま作成できます。">
          <template #default="{ id, describedBy }">
            <input :id="id" v-model="inviteCode" class="num" name="invite" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="12" placeholder="K7PM-Q4XA" :aria-describedby="describedBy" />
          </template>
        </FormField>
        <FormField v-if="mode === 'signup'" id="au-name" label="ユーザー名" hint-id="au-name-h" hint="参加者には表示されません。後で変更できます。">
          <template #default="{ id, describedBy }">
            <input :id="id" v-model="username" name="username" autocomplete="nickname" maxlength="40" :aria-describedby="describedBy" />
          </template>
        </FormField>
        <FormField id="au-pass" label="パスワード" required :error="v.errors.password"
          :hint-id="mode === 'signup' ? 'pw-rule' : undefined"
          :hint="mode === 'signup' ? '8 文字以上' : undefined">
          <template #default="{ id, describedBy, invalid }">
            <span class="pw">
              <input :id="id" v-model="password" name="password" :type="showPw ? 'text' : 'password'" minlength="8" maxlength="100" required
                :autocomplete="mode === 'signup' ? 'new-password' : 'current-password'"
                :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('password')" />
              <button class="btn icon" type="button" :aria-label="showPw ? 'パスワードを隠す' : 'パスワードを表示'" :aria-pressed="showPw" @click="showPw = !showPw"><Icon :name="showPw ? 'eyeOff' : 'eye'" /></button>
            </span>
          </template>
        </FormField>
        <TermsBox v-if="mode === 'signup'" v-model="agreed" :error="v.errors.agreed" error-id="au-terms-err" @update:model-value="v.clear('agreed')" />
        <p v-if="error" class="err" role="alert"><Icon name="alert" size="sm" />{{ error }}</p>
        <button class="btn primary big block" type="submit" :disabled="busy" :aria-busy="busy">{{ mode === 'signup' ? 'アカウント作成' : 'ログイン' }}</button>
        <button v-if="mode === 'login' && features.passkey" class="btn block" type="button" :disabled="busy" @click="passkey"><Icon name="lock" size="sm" />パスキーでログイン</button>
        <OAuthButtons :invite="mode === 'signup' && features.billing ? inviteCode : undefined" :next="typeof route.query.next === 'string' ? route.query.next : undefined"
          :signup="mode === 'signup'" :agreed="agreed" @need-agree="onNeedAgree" />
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
        <p v-if="error" class="err" role="alert"><Icon name="alert" size="sm" />{{ error }}</p>
        <button class="btn primary big block" type="button" :disabled="busy" @click="doImport">取り込む</button>
        <RouterLink class="btn block" to="/p" replace>あとで</RouterLink>
      </div>
    </section>
  </PubShell>
</template>
