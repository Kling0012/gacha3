<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BackLink from '../../components/BackLink.vue'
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
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink :to="email ? `/login?email=${encodeURIComponent(email)}` : '/login'" label="ログインへ" />
      <h1>パスワードを忘れた</h1>
    </header>

    <form class="stack" novalidate @submit.prevent="submit">
      <label class="field">メールアドレス
        <input v-model="email" name="email" type="email" inputmode="email" autocomplete="email" spellcheck="false" required
          :aria-invalid="!!error" aria-describedby="forgot-err" />
        <span id="forgot-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></span>
      </label>
      <button class="btn primary big" type="submit" :disabled="busy">認証コードを送る</button>
    </form>
  </main>
</template>
