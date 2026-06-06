<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { projectsApi } from '@/api'
import AppLayout from '@/components/common/AppLayout.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import type { Project } from '@/types'

const router = useRouter()

const projects = ref<Project[]>([])
const isLoading = ref(true)
const error = ref('')
const searchQuery = ref('')

const filteredProjects = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()
  if (!query) return projects.value
  return projects.value.filter(project =>
    project.name.toLowerCase().includes(query) ||
    (project.description || '').toLowerCase().includes(query)
  )
})

async function loadProjects() {
  try {
    isLoading.value = true
    error.value = ''
    const response = await projectsApi.getMyProjects()
    projects.value = response.projects
  } catch (e: any) {
    error.value = e.response?.data?.detail || 'プロジェクトの読み込みに失敗しました'
  } finally {
    isLoading.value = false
  }
}

function formatDate(value: string): string {
  return new Date(value).toLocaleDateString('ja-JP')
}

function goToCreate() {
  router.push('/projects/create')
}

function goToAdmin(projectId: number) {
  router.push(`/projects/${projectId}/admin`)
}

function goToDetail(projectId: number) {
  router.push(`/projects/${projectId}`)
}

onMounted(() => {
  loadProjects()
})
</script>

<template>
  <AppLayout>
    <div class="max-w-6xl mx-auto">
      <div class="page-header">
        <div>
          <h1 class="page-title">マイプロジェクト</h1>
          <p class="page-subtitle">所有しているプロジェクトを管理します</p>
        </div>
        <button class="btn btn-primary" @click="goToCreate">+ 新規作成</button>
      </div>

      <div class="mb-5 flex gap-2">
        <input v-model="searchQuery" type="text" class="input" placeholder="プロジェクト名で検索" />
      </div>

      <LoadingSpinner v-if="isLoading" size="lg" />

      <ErrorMessage v-else-if="error" :message="error" :on-retry="loadProjects" />

      <div v-else-if="filteredProjects.length > 0" class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        <article v-for="project in filteredProjects" :key="project.id" class="card card-hover">
          <div class="card-body">
            <div class="flex items-start justify-between gap-3">
              <div class="min-w-0">
                <h2 class="truncate text-lg font-semibold text-gray-900 dark:text-slate-100" :title="project.name">{{ project.name }}</h2>
                <p class="mt-1 line-clamp-2 text-sm text-gray-500 dark:text-slate-400">{{ project.description || '説明なし' }}</p>
              </div>
              <span
                class="badge"
                :class="project.status === 'archived' ? 'bg-gray-100 text-gray-600' : 'bg-green-100 text-green-700'"
              >
                {{ project.status === 'archived' ? 'アーカイブ' : '有効' }}
              </span>
            </div>

            <dl class="mt-4 grid grid-cols-3 gap-2 text-center">
              <div class="rounded-lg bg-gray-50 p-3 dark:bg-slate-700/50">
                <dt class="text-xs text-gray-500 dark:text-slate-400">対象者</dt>
                <dd class="text-lg font-semibold text-gray-900 dark:text-slate-100">{{ project.target_count || 0 }}</dd>
              </div>
              <div class="rounded-lg bg-gray-50 p-3 dark:bg-slate-700/50">
                <dt class="text-xs text-gray-500 dark:text-slate-400">ファイル</dt>
                <dd class="text-lg font-semibold text-gray-900 dark:text-slate-100">{{ project.file_count || 0 }}</dd>
              </div>
              <div class="rounded-lg bg-gray-50 p-3 dark:bg-slate-700/50">
                <dt class="text-xs text-gray-500 dark:text-slate-400">ガチャ</dt>
                <dd class="text-lg font-semibold text-gray-900 dark:text-slate-100">{{ project.gacha_set_count || 0 }}</dd>
              </div>
            </dl>

            <div class="mt-4 flex items-center justify-between text-xs text-gray-500 dark:text-slate-400">
              <span>{{ project.is_public ? '公開' : '非公開' }}</span>
              <span>{{ formatDate(project.created_at) }}</span>
            </div>

            <div class="mt-5 flex gap-2">
              <button class="btn btn-primary btn-sm flex-1" @click="goToAdmin(project.id)">管理</button>
              <button class="btn btn-secondary btn-sm" @click="goToDetail(project.id)">詳細</button>
            </div>
          </div>
        </article>
      </div>

      <EmptyState
        v-else
        title="プロジェクトがありません"
        description="新しいプロジェクトを作成して配布準備を始めます"
        action-label="新規作成"
        @action="goToCreate"
      />
    </div>
  </AppLayout>
</template>
