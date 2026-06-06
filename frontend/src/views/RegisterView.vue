<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import ErrorMessage from '@/components/common/ErrorMessage.vue'

const router = useRouter()
const authStore = useAuthStore()

const email = ref('')
const password = ref('')
const confirmPassword = ref('')
const isLoading = ref(false)
const error = ref('')

async function handleSubmit() {
  if (!email.value || !password.value || !confirmPassword.value) {
    error.value = 'すべてのフィールドを入力してください'
    return
  }

  if (password.value !== confirmPassword.value) {
    error.value = 'パスワードが一致しません'
    return
  }

  if (password.value.length < 6) {
    error.value = 'パスワードは6文字以上で入力してください'
    return
  }

  isLoading.value = true
  error.value = ''

  try {
    const success = await authStore.register({ email: email.value, password: password.value })
    if (success) {
      router.push('/my-projects')
    } else {
      error.value = authStore.error || '登録に失敗しました'
    }
  } catch (e: any) {
    error.value = e.response?.data?.detail || '登録に失敗しました'
  } finally {
    isLoading.value = false
  }
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center bg-gray-50 py-12 px-4">
    <div class="max-w-md w-full space-y-8">
      <div class="text-center">
        <h1 class="text-3xl font-bold text-primary-600">🎁 ガチャツール3.0</h1>
        <h2 class="mt-4 text-xl text-gray-600">新規登録</h2>
      </div>

      <form class="mt-8 space-y-6" @submit.prevent="handleSubmit">
        <ErrorMessage v-if="error" :message="error" />

        <div class="space-y-4">
          <div>
            <label for="email" class="block text-sm font-medium text-gray-700">
              メールアドレス
            </label>
            <input
              id="email"
              v-model="email"
              type="email"
              autocomplete="email"
              required
              class="mt-1 input"
              placeholder="example@email.com"
            />
          </div>

          <div>
            <label for="password" class="block text-sm font-medium text-gray-700">
              パスワード
            </label>
            <input
              id="password"
              v-model="password"
              type="password"
              autocomplete="new-password"
              required
              class="mt-1 input"
              placeholder="6文字以上"
            />
          </div>

          <div>
            <label for="confirmPassword" class="block text-sm font-medium text-gray-700">
              パスワード確認
            </label>
            <input
              id="confirmPassword"
              v-model="confirmPassword"
              type="password"
              autocomplete="new-password"
              required
              class="mt-1 input"
              placeholder="もう一度入力"
            />
          </div>
        </div>

        <button
          type="submit"
          :disabled="isLoading"
          class="btn btn-primary w-full"
        >
          {{ isLoading ? '登録中...' : '登録' }}
        </button>

        <div class="text-center text-sm">
          <span class="text-gray-600">すでにアカウントをお持ちですか？</span>
          <router-link to="/login" class="text-primary-600 hover:text-primary-700 ml-1">
            ログイン
          </router-link>
        </div>
      </form>
    </div>
  </div>
</template>
