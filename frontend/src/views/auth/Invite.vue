<script setup lang="ts">
import TermsBox from '../../components/TermsBox.vue'
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PubShell from '../../components/PubShell.vue'
import Icon from '../../components/Icon.vue'
import { api, ApiError, type InviteValidate } from '../../api/index.ts'
import { registrationOpen, user } from '../../store/session.ts'
import { toast } from '../../toast.ts'

const route = useRoute()
const router = useRouter()
const token = () => (typeof route.query.token === 'string' ? route.query.token : '')
const inv = ref<InviteValidate | null>(null)
const loadError = ref('')
const email = ref('')
const username = ref('')
const password = ref('')
const showPw = ref(false)
const error = ref('')
const errorField = ref<'email' | 'password' | 'agreed' | 'all' | null>(null)
const busy = ref(false)

watch(() => route.query.token, async () => {
  inv.value = null
  loadError.value = ''
  if (!token()) { loadError.value = '招待が見つかりません'; return }
  try {
    inv.value = await api.inviteValidate(token())
    if (!inv.value.valid) loadError.value = inv.value.message ?? '招待が無効です'
  } catch (e) {
    loadError.value = e instanceof ApiError ? e.message : '読み込めませんでした'
  }
}, { immediate: true })

const agreed = ref(false)
async function submit() {
  error.value = ''
  errorField.value = null
  if (!inv.value?.has_email && !/^\S+@\S+$/.test(email.value.trim())) { error.value = 'メールアドレスを入れてください'; errorField.value = 'email'; return }
  if (password.value.length < 8) { error.value = 'パスワードは 8 文字以上です'; errorField.value = 'password'; return }
  if (!agreed.value) { error.value = '利用規約とプライバシーポリシーに同意してください'; errorField.value = 'agreed'; return }
  busy.value = true
  try {
    user.value = await api.inviteRegister({ token: token(), password: password.value, email: inv.value?.has_email ? undefined : email.value.trim(), username: username.value || undefined, agree_terms: true })
    toast('登録しました')
    router.replace('/p')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '通信できませんでした'
    errorField.value = 'all'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PubShell narrow>
    <div v-if="!inv && !loadError" class="card auth-card" aria-busy="true">
      <div class="card-b">
        <h1>招待</h1>
        <span class="sr-only" role="status">読み込み中</span>
        <div v-for="i in 3" :key="i" class="sk sk-in" />
      </div>
    </div>

    <div v-else-if="loadError" class="card auth-card">
      <div class="card-b empty">
        <Icon name="mail" />
        <h1>{{ loadError }}</h1>
        <RouterLink v-if="registrationOpen" class="btn primary" to="/signup">アカウント作成</RouterLink>
        <RouterLink class="linkish" to="/"><Icon name="back" size="sm" />トップへ</RouterLink>
      </div>
    </div>

    <form v-else-if="inv" class="card auth-card" novalidate @submit.prevent="submit">
      <div class="card-b">
        <RouterLink class="linkish up" to="/"><Icon name="back" size="sm" />トップへ</RouterLink>
        <h1>招待</h1>
        <p class="small muted">招待されたアカウントを作成します。</p>
        <div v-if="inv.has_email" class="field">
          <span>メールアドレス</span>
          <span class="num mail">{{ inv.invite_email }}</span>
        </div>
        <div v-else class="field">
          <label for="iv-email">メールアドレス<span class="req">必須</span></label>
          <input id="iv-email" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required
            :aria-invalid="!!error && (errorField === 'email' || errorField === 'all')"
            :aria-describedby="error && (errorField === 'email' || errorField === 'all') ? 'invite-err' : undefined" />
        </div>
        <div class="field">
          <label for="iv-name">ユーザー名</label>
          <input id="iv-name" v-model="username" name="username" autocomplete="nickname" maxlength="40" aria-describedby="iv-name-h" />
          <span id="iv-name-h" class="hint">参加者には表示されません。後で変更できます。</span>
        </div>
        <div class="field">
          <label for="iv-pass">パスワード<span class="req">必須</span></label>
          <span class="pw">
            <input id="iv-pass" v-model="password" name="password" :type="showPw ? 'text' : 'password'" minlength="8" maxlength="100" required autocomplete="new-password"
              :aria-invalid="!!error && (errorField === 'password' || errorField === 'all')"
              :aria-describedby="error && (errorField === 'password' || errorField === 'all') ? 'pw-rule invite-err' : 'pw-rule'" />
            <button class="btn icon" type="button" :aria-label="showPw ? 'パスワードを隠す' : 'パスワードを表示'" :aria-pressed="showPw" @click="showPw = !showPw"><Icon :name="showPw ? 'eyeOff' : 'eye'" /></button>
          </span>
          <span id="pw-rule" class="hint">8 文字以上</span>
        </div>
        <TermsBox v-model="agreed" :invalid="!!error && errorField === 'agreed' && !agreed" :described-by="error && errorField === 'agreed' && !agreed ? 'invite-err' : undefined" />
        <p id="invite-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
        <button class="btn primary big block" type="submit" :disabled="busy">アカウント作成</button>
      </div>
    </form>
  </PubShell>
</template>

<style scoped>
.mail { display: flex; align-items: center; min-height: var(--tap); font-weight: 400; font-size: var(--text-md); overflow-wrap: anywhere; }
.sk-in { height: var(--tap); }
</style>
