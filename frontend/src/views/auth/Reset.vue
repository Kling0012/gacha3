<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BackLink from '../../components/BackLink.vue'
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
const busy = ref(false)

async function submit() {
  error.value = ''
  if (!/^\d{6}$/.test(code.value.trim())) { error.value = '認証コードは 6 桁の数字です'; return }
  if (password.value.length < 8) { error.value = 'パスワードは 8 文字以上です'; return }
  busy.value = true
  try {
    user.value = await api.resetPassword({ email: email.value.trim(), code: code.value.trim(), new_password: password.value })
    toast('パスワードを変えました')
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
      <BackLink :to="email ? `/forgot?email=${encodeURIComponent(email)}` : '/forgot'" label="戻る" />
      <h1>パスワードの再設定</h1>
    </header>

    <form class="stack" novalidate @submit.prevent="submit">
      <label class="field">メールアドレス
        <input v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required />
      </label>
      <label class="field">認証コード
        <input v-model="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="\d{6}" required
          class="num" :aria-describedby="isMock ? 'code-hint' : undefined" />
        <span v-if="isMock" id="code-hint" class="hint">デモの認証コード: 123456</span>
      </label>
      <label class="field">新しいパスワード
        <span class="pw">
          <input v-model="password" name="password" :type="showPw ? 'text' : 'password'" minlength="8" maxlength="100" required autocomplete="new-password" aria-describedby="pw-rule" />
          <button class="btn icon quiet eye" type="button" :aria-label="showPw ? 'パスワードを隠す' : 'パスワードを表示'" :aria-pressed="showPw" @click="showPw = !showPw"><Icon :name="showPw ? 'eyeOff' : 'eye'" /></button>
        </span>
        <span id="pw-rule" class="hint">8 文字以上</span>
      </label>
      <p v-if="error" class="err" role="alert"><Icon name="alert" size="sm" />{{ error }}</p>
      <button class="btn primary big" type="submit" :disabled="busy">変えてログイン</button>
    </form>
  </main>
</template>

<style scoped>
.pw { position: relative; display: block; }
.pw input { padding-right: 52px; }
.eye { position: absolute; right: 0; top: 0; color: var(--color-muted-foreground); }
</style>
