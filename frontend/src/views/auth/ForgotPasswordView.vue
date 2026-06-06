<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { authApi } from '@/api/auth'
import ErrorMessage from '@/components/common/ErrorMessage.vue'

const router = useRouter()

const email = ref('')
const isLoading = ref(false)
const error = ref('')
const message = ref('')

async function handleSubmit() {
  if (!email.value) {
    error.value = 'メールアドレスを入力してください'
    return
  }

  isLoading.value = true
  error.value = ''
  message.value = ''

  try {
    const response = await authApi.forgotPassword({ email: email.value })
    message.value = response.message
  } catch (e: any) {
    error.value = e.response?.data?.detail || '認証コードの送信に失敗しました'
  } finally {
    isLoading.value = false
  }
}

function goToReset() {
  router.push({ path: '/reset-password', query: { email: email.value } })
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
        <h1 class="mt-6 text-xl font-semibold text-gray-900 dark:text-slate-100">パスワード再設定</h1>
        <p class="mt-2 text-sm text-gray-500 dark:text-slate-400">登録メールアドレスに認証コードを送信します</p>
      </div>

      <form class="card p-6 space-y-5" @submit.prevent="handleSubmit">
        <ErrorMessage v-if="error" :message="error" />

        <div v-if="message" class="rounded-lg border border-green-200 bg-green-50 p-4 text-sm text-green-700">
          {{ message }}
        </div>

        <div class="form-group">
          <label for="email" class="form-label">メールアドレス</label>
          <input
            id="email"
            v-model="email"
            type="email"
            autocomplete="email"
            required
            class="input"
            placeholder="example@email.com"
          />
        </div>

        <button type="submit" :disabled="isLoading" class="btn btn-primary w-full">
          {{ isLoading ? '送信中...' : '認証コードを送信' }}
        </button>

        <button v-if="message" type="button" class="btn btn-secondary w-full" @click="goToReset">
          認証コードを入力する
        </button>

        <div class="text-center text-sm">
          <router-link to="/login" class="text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300">
            ログインに戻る
          </router-link>
        </div>
      </form>
    </div>
  </div>
</template>
