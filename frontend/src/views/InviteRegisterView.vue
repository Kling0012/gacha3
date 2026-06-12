<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { authApi } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import type { InviteValidateResponse } from '@/types'

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()

const token = computed(() => typeof route.query.token === 'string' ? route.query.token : '')
const validation = ref<InviteValidateResponse | null>(null)
const email = ref('')
const username = ref('')
const password = ref('')
const confirmPassword = ref('')
const isValidating = ref(true)
const isSubmitting = ref(false)
const error = ref('')

const roleLabel = computed(() => validation.value?.site_role === 'super_admin' ? 'サイト管理者' : '通常ユーザー')

function formatDate(value: string): string {
  return new Date(value).toLocaleString('ja-JP')
}

async function loadInvitation() {
  if (!token.value) {
    error.value = '招待トークンが指定されていません'
    isValidating.value = false
    return
  }

  try {
    isValidating.value = true
    error.value = ''
    validation.value = await authApi.validateInvitation(token.value)
    if (!validation.value.valid) {
      error.value = validation.value.message || 'この招待URLは使用できません'
    }
  } catch (e: any) {
    error.value = e.response?.data?.detail || '招待URLの確認に失敗しました'
  } finally {
    isValidating.value = false
  }
}

async function handleSubmit() {
  if (!validation.value?.valid) return

  // 招待にメールがない場合、メール入力を必須とする
  if (!validation.value.has_email && !email.value.trim()) {
    error.value = 'メールアドレスを入力してください'
    return
  }

  if (!password.value || !confirmPassword.value) {
    error.value = 'パスワードを入力してください'
    return
  }

  if (password.value !== confirmPassword.value) {
    error.value = 'パスワードが一致しません'
    return
  }

  if (password.value.length < 8) {
    error.value = 'パスワードは8文字以上で入力してください'
    return
  }

  isSubmitting.value = true
  error.value = ''

  try {
    const response = await authApi.registerWithInvitation({
      token: token.value,
      password: password.value,
      email: !validation.value.has_email ? email.value.trim() : undefined,
      username: username.value.trim() || undefined,
    })
    authStore.setAuth(response.access_token, response.user)
    router.push('/my-projects')
  } catch (e: any) {
    error.value = e.response?.data?.detail || '登録に失敗しました'
  } finally {
    isSubmitting.value = false
  }
}

onMounted(() => {
  loadInvitation()
})
</script>

<template>
  <div class="min-h-screen flex items-center justify-center bg-gray-50 px-4 py-12 dark:bg-slate-900">
    <div class="w-full max-w-md space-y-8">
      <div class="text-center">
        <router-link to="/" class="inline-flex items-center gap-2 text-3xl font-bold text-blue-600 dark:text-blue-400">
          <span>🎁</span>
          <span>ガチャツール3.0</span>
        </router-link>
        <h1 class="mt-6 text-xl font-semibold text-gray-900 dark:text-slate-100">招待アカウント登録</h1>
      </div>

      <div class="card p-6">
        <LoadingSpinner v-if="isValidating" size="md" />

        <div v-else class="space-y-5">
          <ErrorMessage v-if="error" :message="error" />

          <template v-if="validation?.valid">
            <div class="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-800">
              <p class="font-medium">招待が確認できました</p>
              <p v-if="validation.has_email" class="mt-1">メール: {{ validation.invite_email }}</p>
              <p>権限: {{ roleLabel }}</p>
              <p>有効期限: {{ formatDate(validation.expires_at) }}</p>
            </div>

            <form class="space-y-5" @submit.prevent="handleSubmit">
              <div v-if="!validation.has_email" class="form-group">
                <label for="email" class="form-label">メールアドレス</label>
                <input id="email" v-model="email" type="email" autocomplete="email" required class="input" placeholder="your@email.com" />
              </div>

              <div class="form-group">
                <label for="username" class="form-label">ユーザー名</label>
                <input id="username" v-model="username" type="text" autocomplete="nickname" class="input" placeholder="任意" />
              </div>

              <div class="form-group">
                <label for="password" class="form-label">パスワード</label>
                <input id="password" v-model="password" type="password" autocomplete="new-password" required class="input" placeholder="8文字以上" />
              </div>

              <div class="form-group">
                <label for="confirmPassword" class="form-label">パスワード確認</label>
                <input id="confirmPassword" v-model="confirmPassword" type="password" autocomplete="new-password" required class="input" placeholder="もう一度入力" />
              </div>

              <button type="submit" :disabled="isSubmitting" class="btn btn-primary w-full">
                {{ isSubmitting ? '登録中...' : '登録して開始' }}
              </button>
            </form>
          </template>

          <div v-else class="text-center">
            <router-link to="/login" class="btn btn-secondary">ログインに戻る</router-link>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
