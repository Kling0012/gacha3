<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PubShell from '../../components/PubShell.vue'
import Icon from '../../components/Icon.vue'
import { api, ApiError } from '../../api/index.ts'
import { user } from '../../store/session.ts'

const isMock = import.meta.env.VITE_API === 'mock'
import { toast } from '../../toast.ts'

const route = useRoute()
const router = useRouter()
const email = ref(typeof route.query.email === 'string' ? route.query.email : '')
const code = ref('')
const password = ref('')
const showPw = ref(false)
const error = ref('')
const errorField = ref<'email' | 'code' | 'password' | 'all' | null>(null)
const busy = ref(false)

async function submit() {
  error.value = ''
  errorField.value = null
  if (!/^\d{6}$/.test(code.value.trim())) { error.value = '認証コードは 6 桁の数字です'; errorField.value = 'code'; return }
  if (password.value.length < 8) { error.value = 'パスワードは 8 文字以上です'; errorField.value = 'password'; return }
  busy.value = true
  try {
    user.value = await api.resetPassword({ email: email.value.trim(), code: code.value.trim(), new_password: password.value })
    toast('パスワードを変更しました')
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
    <form class="card auth-card" novalidate @submit.prevent="submit">
      <div class="card-b">
        <RouterLink class="linkish up" :to="email ? `/forgot?email=${encodeURIComponent(email)}` : '/forgot'"><Icon name="back" size="sm" />戻る</RouterLink>
        <h1>パスワードの再設定</h1>
        <p class="small muted">メールに書かれた認証コードと、新しいパスワードを入力してください。</p>
        <div class="field">
          <label for="rs-email">メールアドレス<span class="req">必須</span></label>
          <input id="rs-email" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required
            :aria-invalid="!!error && (errorField === 'email' || errorField === 'all')"
            :aria-describedby="error && (errorField === 'email' || errorField === 'all') ? 'reset-err' : undefined" />
        </div>
        <div class="field">
          <label for="rs-code">認証コード<span class="req">必須</span></label>
          <input id="rs-code" v-model="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="\d{6}" required
            class="num"
            :aria-invalid="!!error && (errorField === 'code' || errorField === 'all')"
            :aria-describedby="[isMock ? 'code-hint' : '', error && (errorField === 'code' || errorField === 'all') ? 'reset-err' : ''].filter(Boolean).join(' ') || undefined" />
          <span v-if="isMock" id="code-hint" class="hint">デモの認証コード: 123456</span>
        </div>
        <div class="field">
          <label for="rs-pass">新しいパスワード<span class="req">必須</span></label>
          <span class="pw">
            <input id="rs-pass" v-model="password" name="password" :type="showPw ? 'text' : 'password'" minlength="8" maxlength="100" required autocomplete="new-password"
              :aria-invalid="!!error && (errorField === 'password' || errorField === 'all')"
              :aria-describedby="error && (errorField === 'password' || errorField === 'all') ? 'pw-rule reset-err' : 'pw-rule'" />
            <button class="btn icon" type="button" :aria-label="showPw ? 'パスワードを隠す' : 'パスワードを表示'" :aria-pressed="showPw" @click="showPw = !showPw"><Icon :name="showPw ? 'eyeOff' : 'eye'" /></button>
          </span>
          <span id="pw-rule" class="hint">8 文字以上</span>
        </div>
        <p id="reset-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
        <button class="btn primary big block" type="submit" :disabled="busy">変更してログイン</button>
      </div>
    </form>
  </PubShell>
</template>

