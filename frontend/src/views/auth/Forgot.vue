<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PubShell from '../../components/PubShell.vue'
import Icon from '../../components/Icon.vue'
import { api, ApiError } from '../../api/index.ts'
import { toast } from '../../toast.ts'

const route = useRoute()
const router = useRouter()
const email = ref(typeof route.query.email === 'string' ? route.query.email : '')
const error = ref('')
const busy = ref(false)

async function submit() {
  error.value = ''
  if (!/^\S+@\S+$/.test(email.value.trim())) { error.value = 'メールアドレスを入れてください'; return }
  busy.value = true
  try {
    const r = await api.forgotPassword({ email: email.value.trim() })
    toast(r.message)
    router.push({ path: '/reset', query: { email: email.value.trim() } })
  } catch (e) {
    error.value = e instanceof ApiError ? e.message : '通信できませんでした'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PubShell narrow>
    <form class="card auth-card" novalidate @submit.prevent="submit">
      <div class="card-b">
        <RouterLink class="linkish up" :to="email ? `/login?email=${encodeURIComponent(email)}` : '/login'"><Icon name="back" size="sm" />ログインへ</RouterLink>
        <h1>パスワードを忘れた</h1>
        <p class="small muted">登録したメールアドレスに、パスワードを再設定するための認証コードを送ります。</p>
        <div class="field">
          <label for="fg-email">メールアドレス<span class="req">必須</span></label>
          <input id="fg-email" v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required
            :aria-invalid="!!error" aria-describedby="forgot-err" />
          <span id="forgot-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></span>
        </div>
        <button class="btn primary big block" type="submit" :disabled="busy">認証コードを送信</button>
        <p class="hint">登録されていないメールアドレスには届きません。</p>
      </div>
    </form>
  </PubShell>
</template>
