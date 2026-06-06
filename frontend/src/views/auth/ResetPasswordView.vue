<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { authApi } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
import ErrorMessage from '@/components/common/ErrorMessage.vue'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const initialEmail = typeof route.query.email === 'string' ? route.query.email : ''
const initialCode = typeof route.query.code === 'string' ? route.query.code : ''

const email = ref(initialEmail)
const code = ref(initialCode)
const newPassword = ref('')
const confirmPassword = ref('')
const isLoading = ref(false)
const error = ref('')

async function handleSubmit() {
  if (!email.value || !code.value || !newPassword.value || !confirmPassword.value) {
    error.value = 'すべてのフィールドを入力してください'
    return
  }

  if (newPassword.value !== confirmPassword.value) {
    error.value = 'パスワードが一致しません'
    return
  }

  if (newPassword.value.length < 8) {
    error.value = 'パスワードは8文字以上で入力してください'
    return
  }

  isLoading.value = true
  error.value = ''

  try {
    const response = await authApi.resetPassword({
      email: email.value,
      code: code.value,
      new_password: newPassword.value,
    })
    authStore.setAuth(response.access_token, response.user)
    router.push('/my-projects')
  } catch (e: any) {
    error.value = e.response?.data?.detail || 'パスワードの再設定に失敗しました'
  } finally {
    isLoading.value = false
  }
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center bg-gray-50 px-4 py-12 dark:bg-slate-900">
    <div class="w-full max-w-md space-y-8">
      <div class="text-center">
        <router-link to="/" class="inline-flex items-center gap-2 text-3xl font-bold text-blue-600 dark:text-blue-400">
          <span>🎁</span>
          <span>ガチャツール3.0</span>
        </router-link>
        <h1 class="mt-6 text-xl font-semibold text-gray-900 dark:text-slate-100">新しいパスワードを設定</h1>
        <p class="mt-2 text-sm text-gray-500 dark:text-slate-400">メールに届いた認証コードを入力してください</p>
      </div>

      <form class="card p-6 space-y-5" @submit.prevent="handleSubmit">
        <ErrorMessage v-if="error" :message="error" />

        <div class="form-group">
          <label for="email" class="form-label">メールアドレス</label>
          <input id="email" v-model="email" type="email" autocomplete="email" required class="input" />
        </div>

        <div class="form-group">
          <label for="code" class="form-label">認証コード</label>
          <input id="code" v-model="code" type="text" inputmode="numeric" required class="input" placeholder="6桁のコード" />
        </div>

        <div class="form-group">
          <label for="newPassword" class="form-label">新しいパスワード</label>
          <input id="newPassword" v-model="newPassword" type="password" autocomplete="new-password" required class="input" placeholder="8文字以上" />
        </div>

        <div class="form-group">
          <label for="confirmPassword" class="form-label">新しいパスワード確認</label>
          <input id="confirmPassword" v-model="confirmPassword" type="password" autocomplete="new-password" required class="input" placeholder="もう一度入力" />
        </div>

        <button type="submit" :disabled="isLoading" class="btn btn-primary w-full">
          {{ isLoading ? '更新中...' : 'パスワードを更新' }}
        </button>

        <div class="text-center text-sm">
          <router-link to="/forgot-password" class="text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300">
            認証コードを再送する
          </router-link>
        </div>
      </form>
    </div>
  </div>
</template>
