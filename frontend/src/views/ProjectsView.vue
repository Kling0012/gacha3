<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { projectsApi } from '@/api'
import AppLayout from '@/components/common/AppLayout.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import type { Project } from '@/types'

const router = useRouter()
const projects = ref<Project[]>([])
const isLoading = ref(true)
const error = ref('')
const searchQuery = ref('')

async function loadProjects() {
  try {
    isLoading.value = true
    error.value = ''
    const response = await projectsApi.list({ search: searchQuery.value || undefined })
    projects.value = response.items
  } catch (e: any) {
    error.value = e.response?.data?.detail || 'プロジェクトの読み込みに失敗しました'
  } finally {
    isLoading.value = false
  }
}

function handleSearch() {
  loadProjects()
}

function goToProject(projectId: number) {
  router.push(`/projects/${projectId}`)
}

function goToAdmin(projectId: number) {
  router.push(`/projects/${projectId}/admin`)
}

onMounted(() => {
  loadProjects()
})
</script>

<template>
  <AppLayout>
    <div class="max-w-4xl mx-auto">
      <h1 class="text-2xl font-bold text-gray-900 mb-6">プロジェクト一覧</h1>

      <!-- Search -->
      <div class="mb-6 flex gap-2">
        <input
          v-model="searchQuery"
          type="text"
          class="input flex-1"
          placeholder="プロジェクト名で検索..."
          @keyup.enter="handleSearch"
        />
        <button @click="handleSearch" class="btn btn-secondary">
          検索
        </button>
      </div>

      <!-- Loading -->
      <LoadingSpinner v-if="isLoading" size="lg" />

      <!-- Error -->
      <ErrorMessage
        v-else-if="error"
        :message="error"
        :on-retry="loadProjects"
      />

      <!-- Project List -->
      <div v-else-if="projects.length > 0" class="space-y-4">
        <div
          v-for="project in projects"
          :key="project.id"
          class="bg-white rounded-lg shadow p-4 hover:shadow-md transition-shadow"
        >
          <div class="flex items-start justify-between">
            <div>
              <h3 class="text-lg font-semibold text-gray-900">{{ project.name }}</h3>
              <p class="text-gray-600 mt-1">{{ project.description || '説明なし' }}</p>
              <div class="mt-2 flex items-center gap-4 text-sm text-gray-500">
                <span>{{ project.target_count || 0 }} 対象者</span>
                <span>{{ project.file_count || 0 }} ファイル</span>
                <span :class="project.is_public ? 'text-green-600' : 'text-gray-400'">
                  {{ project.is_public ? '公開' : '非公開' }}
                </span>
              </div>
            </div>
            <div class="flex gap-2">
              <button
                v-if="project.is_owner"
                @click="goToAdmin(project.id)"
                class="btn btn-primary text-sm"
              >
                管理画面
              </button>
              <button
                @click="goToProject(project.id)"
                class="btn btn-secondary text-sm"
              >
                詳細
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Empty State -->
      <div v-else class="text-center py-12 text-gray-500 bg-white rounded-lg shadow">
        <p>プロジェクトが見つかりません</p>
        <router-link to="/projects/create" class="text-primary-600 hover:text-primary-700 mt-2 inline-block">
          新規プロジェクトを作成
        </router-link>
      </div>
    </div>
  </AppLayout>
</template>
