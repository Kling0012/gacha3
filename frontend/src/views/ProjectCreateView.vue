<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { projectsApi } from '@/api'
import AppLayout from '@/components/common/AppLayout.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'

const router = useRouter()

const name = ref('')
const description = ref('')
const isPublic = ref(false)
const allowSearch = ref(false)
const passwordEnabled = ref(false)
const password = ref('')
const isSubmitting = ref(false)
const error = ref('')

async function handleSubmit() {
  if (!name.value.trim()) {
    error.value = 'プロジェクト名を入力してください'
    return
  }

  isSubmitting.value = true
  error.value = ''

  try {
    const project = await projectsApi.create({
      name: name.value.trim(),
      description: description.value.trim() || undefined,
      is_public: isPublic.value,
      allow_search: isPublic.value && allowSearch.value,
      password: passwordEnabled.value ? password.value || undefined : undefined,
    })
    router.push(`/projects/${project.id}/admin`)
  } catch (e: any) {
    error.value = e.response?.data?.detail || 'プロジェクトの作成に失敗しました'
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <AppLayout>
    <div class="max-w-3xl mx-auto">
      <div class="page-header">
        <div>
          <h1 class="page-title">新規プロジェクト</h1>
          <p class="page-subtitle">配布対象者、ファイル、ガチャ設定をまとめるプロジェクトを作成します</p>
        </div>
      </div>

      <form class="card" @submit.prevent="handleSubmit">
        <div class="card-body space-y-5">
          <ErrorMessage v-if="error" :message="error" />

          <div class="form-group">
            <label for="name" class="form-label">プロジェクト名 <span class="text-red-500">*</span></label>
            <input id="name" v-model="name" type="text" required class="input" placeholder="例: 2026年春キャンペーン" />
          </div>

          <div class="form-group">
            <label for="description" class="form-label">説明</label>
            <textarea id="description" v-model="description" class="textarea" placeholder="プロジェクトの用途やメモ" />
          </div>

          <div class="space-y-3 rounded-lg border border-gray-200 p-4 dark:border-slate-700">
            <label class="flex items-start gap-3">
              <input v-model="isPublic" type="checkbox" class="mt-1 h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500" />
              <span>
                <span class="block text-sm font-medium text-gray-900 dark:text-slate-100">公開プロジェクトにする</span>
                <span class="block text-xs text-gray-500 dark:text-slate-400">公開するとプロジェクト一覧から参照できます</span>
              </span>
            </label>

            <label class="flex items-start gap-3" :class="{ 'opacity-50': !isPublic }">
              <input v-model="allowSearch" type="checkbox" :disabled="!isPublic" class="mt-1 h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500" />
              <span>
                <span class="block text-sm font-medium text-gray-900 dark:text-slate-100">検索対象にする</span>
                <span class="block text-xs text-gray-500 dark:text-slate-400">公開プロジェクトの検索結果に含めます</span>
              </span>
            </label>

            <label class="flex items-start gap-3">
              <input v-model="passwordEnabled" type="checkbox" class="mt-1 h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500" />
              <span>
                <span class="block text-sm font-medium text-gray-900 dark:text-slate-100">閲覧パスワードを設定する</span>
                <span class="block text-xs text-gray-500 dark:text-slate-400">必要な場合のみ入力してください</span>
              </span>
            </label>

            <input
              v-if="passwordEnabled"
              v-model="password"
              type="password"
              class="input"
              placeholder="閲覧パスワード"
              autocomplete="new-password"
            />
          </div>
        </div>

        <div class="flex items-center justify-end gap-3 border-t border-gray-200 px-5 py-4 dark:border-slate-700">
          <router-link to="/my-projects" class="btn btn-secondary">キャンセル</router-link>
          <button type="submit" :disabled="isSubmitting" class="btn btn-primary">
            {{ isSubmitting ? '作成中...' : '作成' }}
          </button>
        </div>
      </form>
    </div>
  </AppLayout>
</template>
