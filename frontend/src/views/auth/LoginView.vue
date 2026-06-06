<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import ErrorMessage from '@/components/common/ErrorMessage.vue'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const email = ref('')
const password = ref('')
const isLoading = ref(false)
const error = ref('')

function getRedirectPath(): string {
  const redirect = route.query.redirect
  return typeof redirect === 'string' && redirect.startsWith('/') ? redirect : '/my-projects'
}

async function handleSubmit() {
  if (!email.value || !password.value) {
    error.value = 'メールアドレスとパスワードを入力してください'
    return
  }

  isLoading.value = true
  error.value = ''

  try {
    const success = await authStore.login({ email: email.value, password: password.value })
    if (success) {
      router.push(getRedirectPath())
    } else {
      error.value = authStore.error || 'ログインに失敗しました'
    }
  } catch (e: any) {
    error.value = e.response?.data?.detail || 'ログインに失敗しました'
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
        <h1 class="mt-6 text-xl font-semibold text-gray-900 dark:text-slate-100">ログイン</h1>
        <p class="mt-2 text-sm text-gray-500 dark:text-slate-400">アカウントで管理画面にアクセスします</p>
      </div>

      <form class="card p-6 space-y-5" @submit.prevent="handleSubmit">
        <ErrorMessage v-if="error" :message="error" />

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

        <div class="form-group">
          <div class="flex items-center justify-between">
            <label for="password" class="form-label">パスワード</label>
            <router-link to="/forgot-password" class="text-xs font-medium text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300">
              パスワードを忘れた場合
            </router-link>
          </div>
          <input
            id="password"
            v-model="password"
            type="password"
            autocomplete="current-password"
            required
            class="input"
            placeholder="パスワード"
          />
        </div>

        <button type="submit" :disabled="isLoading" class="btn btn-primary w-full">
          {{ isLoading ? 'ログイン中...' : 'ログイン' }}
        </button>
      </form>
    </div>
  </div>
</template>
