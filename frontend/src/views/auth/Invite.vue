<script setup lang="ts">
import TermsBox from '../../components/TermsBox.vue'
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BackLink from '../../components/BackLink.vue'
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
  if (!inv.value?.has_email && !/^\S+@\S+$/.test(email.value.trim())) { error.value = 'メールアドレスを入れてください'; return }
  if (password.value.length < 8) { error.value = 'パスワードは 8 文字以上です'; return }
  if (!agreed.value) { error.value = '利用規約とプライバシーポリシーに同意してください'; return }
  busy.value = true
  try {
    user.value = await api.inviteRegister({ token: token(), password: password.value, email: inv.value?.has_email ? undefined : email.value.trim(), username: username.value || undefined, agree_terms: true })
    toast('登録しました')
    router.replace('/p')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '通信できませんでした'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/" label="トップへ" />
      <h1>招待</h1>
    </header>

    <div v-if="!inv && !loadError" class="stack" aria-busy="true">
      <span class="sr-only" role="status">読み込み中</span>
      <div v-for="i in 3" :key="i" class="sk sk-in" />
    </div>

    <div v-else-if="loadError" class="empty">
      <Icon name="mail" />
      <p>{{ loadError }}</p>
      <RouterLink v-if="registrationOpen" class="btn primary" to="/signup">アカウント作成</RouterLink>
    </div>

    <form v-else-if="inv" class="stack" novalidate @submit.prevent="submit">
      <p v-if="inv.has_email" class="field">メールアドレス<span class="muted num mail">{{ inv.invite_email }}</span></p>
      <label v-else class="field">メールアドレス
        <input v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required />
      </label>
      <label class="field">ユーザー名
        <input v-model="username" name="username" autocomplete="nickname" maxlength="40" />
      </label>
      <label class="field">パスワード
        <span class="pw">
          <input v-model="password" name="password" :type="showPw ? 'text' : 'password'" minlength="8" maxlength="100" required autocomplete="new-password" aria-describedby="pw-rule" />
          <button class="btn icon quiet eye" type="button" :aria-label="showPw ? 'パスワードを隠す' : 'パスワードを表示'" :aria-pressed="showPw" @click="showPw = !showPw"><Icon :name="showPw ? 'eyeOff' : 'eye'" /></button>
        </span>
        <span id="pw-rule" class="hint">8 文字以上</span>
      </label>
      <p v-if="error" class="err" role="alert"><Icon name="alert" size="sm" />{{ error }}</p>
      <TermsBox v-model="agreed" :invalid="!!error && !agreed" />
      <button class="btn primary big" type="submit" :disabled="busy">アカウント作成</button>
    </form>
  </main>
</template>

<style scoped>
.center { text-align: center; }
.mail { font-weight: 400; font-size: var(--text-md); min-height: var(--tap); display: flex; align-items: center; }
.sk-in { height: var(--tap); }
.pw { position: relative; display: block; }
.pw input { padding-right: 52px; }
.eye { position: absolute; right: 0; top: 0; color: var(--color-muted-foreground); }
</style>
