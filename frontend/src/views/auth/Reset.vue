<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PubShell from '../../components/PubShell.vue'
import FormField from '../../components/FormField.vue'
import Icon from '../../components/Icon.vue'
import { api, ApiError } from '../../api/index.ts'
import { user } from '../../store/session.ts'
import { useFieldValidation } from '../../composables/formValidation.ts'

const isMock = import.meta.env.VITE_API === 'mock'
import { toast } from '../../toast.ts'

const route = useRoute()
const router = useRouter()
const formEl = ref<HTMLFormElement>()
const v = useFieldValidation<'email' | 'code' | 'password'>(formEl)
const email = ref(typeof route.query.email === 'string' ? route.query.email : '')
const code = ref('')
const password = ref('')
const showPw = ref(false)
const error = ref('')
const busy = ref(false)

async function submit() {
  error.value = ''
  const ok = v.validate({
    email: () => {
      const s = email.value.trim()
      if (!s) return 'メールアドレスを入力してください'
      if (!/^\S+@\S+$/.test(s)) return 'メールアドレスの形式が正しくありません'
      return null
    },
    code: () => {
      const s = code.value.trim()
      if (!s) return '認証コードを入力してください'
      if (!/^\d{6}$/.test(s)) return '認証コードは 6 桁の数字です'
      return null
    },
    password: () => {
      if (!password.value) return '新しいパスワードを入力してください'
      if (password.value.length < 8) return 'パスワードは 8 文字以上です'
      return null
    },
  })
  if (!ok) return
  busy.value = true
  try {
    user.value = await api.resetPassword({ email: email.value.trim(), code: code.value.trim(), new_password: password.value })
    toast('パスワードを変更しました')
    router.replace('/p')
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '通信できませんでした'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PubShell narrow>
    <form ref="formEl" class="card auth-card" novalidate @submit.prevent="submit">
      <div class="card-b">
        <RouterLink class="linkish up" :to="email ? `/forgot?email=${encodeURIComponent(email)}` : '/forgot'"><Icon name="back" size="sm" />戻る</RouterLink>
        <h1>パスワードの再設定</h1>
        <p class="small muted">メールに書かれた認証コードと、新しいパスワードを入力してください。</p>
        <FormField id="rs-email" label="メールアドレス" required :error="v.errors.email">
          <template #default="{ id, describedBy, invalid }">
            <input :id="id" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required
              :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('email')" />
          </template>
        </FormField>
        <FormField id="rs-code" label="認証コード" required :error="v.errors.code"
          :hint-id="isMock ? 'code-hint' : undefined"
          :hint="isMock ? 'デモの認証コード: 123456' : undefined">
          <template #default="{ id, describedBy, invalid }">
            <input :id="id" v-model="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="\d{6}" required
              class="num" :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('code')" />
          </template>
        </FormField>
        <FormField id="rs-pass" label="新しいパスワード" required :error="v.errors.password" hint-id="pw-rule" hint="8 文字以上">
          <template #default="{ id, describedBy, invalid }">
            <span class="pw">
              <input :id="id" v-model="password" name="password" :type="showPw ? 'text' : 'password'" minlength="8" maxlength="100" required autocomplete="new-password"
                :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('password')" />
              <button class="btn icon" type="button" :aria-label="showPw ? 'パスワードを隠す' : 'パスワードを表示'" :aria-pressed="showPw" @click="showPw = !showPw"><Icon :name="showPw ? 'eyeOff' : 'eye'" /></button>
            </span>
          </template>
        </FormField>
        <p v-if="error" class="err" role="alert"><Icon name="alert" size="sm" />{{ error }}</p>
        <button class="btn primary big block" type="submit" :disabled="busy">変更してログイン</button>
      </div>
    </form>
  </PubShell>
</template>

