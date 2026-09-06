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
  <div class="min-h-screen flex items-center justify-center bg-slate-50 px-4 py-12 dark:bg-slate-900">
    <div class="w-full max-w-md space-y-8">
      <!-- Logo -->
      <div class="text-center">
        <router-link to="/" class="inline-flex items-center gap-3 text-3xl font-bold text-indigo-600 dark:text-indigo-400 hover:opacity-80 transition-opacity">
          <div class="w-10 h-10 rounded-xl bg-indigo-600 flex items-center justify-center">
            <svg class="w-6 h-6 text-white" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/>
              <polyline points="3.27 6.96 12 12.01 20.73 6.96"/>
              <line x1="12" y1="22.08" x2="12" y2="12"/>
            </svg>
          </div>
          <span>ガチャボックス</span>
        </router-link>
        <h1 class="mt-6 text-xl font-bold text-slate-900 dark:text-slate-100">ログイン</h1>
        <p class="mt-2 text-sm text-slate-500 dark:text-slate-400">アカウントで管理画面にアクセスします</p>
      </div>

      <!-- Form -->
      <form class="card p-8 space-y-6" @submit.prevent="handleSubmit">
        <ErrorMessage v-if="error" :message="error" />

        <div class="space-y-5">
          <div class="form-group">
            <label for="email" class="form-label">メールアドレス</label>
            <div class="relative">
              <svg class="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M21.75 6.75v10.5a2.25 2.25 0 01-2.25 2.25h-15a2.25 2.25 0 01-2.25-2.25V6.75m19.5 0A2.25 2.25 0 0019.5 4.5h-15a2.25 2.25 0 00-2.25 2.25m19.5 0v.243a2.25 2.25 0 01-1.07 1.916l-7.5 4.615a2.25 2.25 0 01-2.36 0L3.32 8.91a2.25 2.25 0 01-1.07-1.916V6.75" />
              </svg>
              <input
                id="email"
                v-model="email"
                type="email"
                autocomplete="email"
                required
                class="input pl-10"
                placeholder="example@email.com"
              />
            </div>
          </div>

          <div class="form-group">
            <div class="flex items-center justify-between">
              <label for="password" class="form-label">パスワード</label>
              <router-link to="/forgot-password" class="text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300">
                パスワードを忘れた場合
              </router-link>
            </div>
            <div class="relative">
              <svg class="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M16.5 10.5V6.75a4.5 4.5 0 10-9 0v3.75m-.75 11.25h10.5a2.25 2.25 0 002.25-2.25v-6.75a2.25 2.25 0 00-2.25-2.25H6.75a2.25 2.25 0 00-2.25 2.25v6.75a2.25 2.25 0 002.25 2.25z" />
              </svg>
              <input
                id="password"
                v-model="password"
                type="password"
                autocomplete="current-password"
                required
                class="input pl-10"
                placeholder="パスワード"
              />
            </div>
          </div>
        </div>

        <button type="submit" :disabled="isLoading" class="btn btn-primary w-full">
          <svg v-if="isLoading" class="animate-spin -ml-1 mr-2 h-4 w-4 text-white" fill="none" viewBox="0 0 24 24">
            <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
            <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
          </svg>
          {{ isLoading ? 'ログイン中...' : 'ログイン' }}
        </button>
      </form>

      <p class="text-center text-xs text-slate-500 dark:text-slate-400">
        <router-link to="/privacy" class="hover:text-indigo-600 dark:hover:text-indigo-400">
          プライバシーポリシー
        </router-link>
      </p>
    </div>
  </div>
</template>
