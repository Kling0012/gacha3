<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PubShell from '../../components/PubShell.vue'
import Icon from '../../components/Icon.vue'
import FormError from '../../components/FormError.vue'
import { useFormError } from '../../composables/formError.ts'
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
const formErr = useFormError()
const busy = ref(false)
watch([email, code, password], () => { if (formErr.message.value) formErr.clear() })

async function submit() {
  formErr.clear()
  if (!/^\d{6}$/.test(code.value.trim())) { formErr.set('認証コードは 6 桁の数字です', ['code']); return }
  if (password.value.length < 8) { formErr.set('パスワードは 8 文字以上です', ['password']); return }
  busy.value = true
  try {
    user.value = await api.resetPassword({ email: email.value.trim(), code: code.value.trim(), new_password: password.value })
    toast('パスワードを変更しました')
    router.replace('/p')
  } catch (e) {
    formErr.set(e instanceof ApiError ? e.message : '通信できませんでした')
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
          <input id="rs-email" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required v-bind="formErr.fieldAttrs('email')" />
        </div>
        <div class="field">
          <label for="rs-code">認証コード<span class="req">必須</span></label>
          <input id="rs-code" v-model="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="\d{6}" required
            class="num" v-bind="formErr.fieldAttrs('code', isMock ? 'code-hint' : undefined)" />
          <span v-if="isMock" id="code-hint" class="hint">デモの認証コード: 123456</span>
        </div>
        <div class="field">
          <label for="rs-pass">新しいパスワード<span class="req">必須</span></label>
          <span class="pw">
            <input id="rs-pass" v-model="password" name="password" :type="showPw ? 'text' : 'password'" minlength="8" maxlength="100" required autocomplete="new-password" v-bind="formErr.fieldAttrs('password', 'pw-rule')" />
            <button class="btn icon" type="button" :aria-label="showPw ? 'パスワードを隠す' : 'パスワードを表示'" :aria-pressed="showPw" @click="showPw = !showPw"><Icon :name="showPw ? 'eyeOff' : 'eye'" /></button>
          </span>
          <span id="pw-rule" class="hint">8 文字以上</span>
        </div>
        <FormError :error-id="formErr.errorId" :message="formErr.message.value" />
        <button class="btn primary big block" type="submit" :disabled="busy">変更してログイン</button>
      </div>
    </form>
  </PubShell>
</template>

