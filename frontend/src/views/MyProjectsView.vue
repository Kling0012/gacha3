<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { projectsApi } from '@/api'
import AppLayout from '@/components/common/AppLayout.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import Badge from '@/components/common/Badge.vue'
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
    <div class="max-w-7xl mx-auto">
      <!-- Page Header -->
      <div class="page-header">
        <div>
          <h1 class="page-title">マイプロジェクト</h1>
          <p class="page-subtitle">所有しているプロジェクトを管理します</p>
        </div>
        <button class="btn btn-primary" @click="goToCreate">
          <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          新規作成
        </button>
      </div>

      <!-- Search Bar -->
      <div class="mb-6 relative">
        <svg class="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
        </svg>
        <input
          v-model="searchQuery"
          type="text"
          class="input pl-10"
          placeholder="プロジェクト名で検索..."
        />
      </div>

      <!-- Loading -->
      <LoadingSpinner v-if="isLoading" size="lg" label="読み込み中..." />

      <!-- Error -->
      <ErrorMessage v-else-if="error" :message="error" :on-retry="loadProjects" />

      <!-- Project Grid -->
      <div v-else-if="filteredProjects.length > 0" class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
        <article
          v-for="project in filteredProjects"
          :key="project.id"
          class="group card card-hover relative overflow-hidden"
        >
          <!-- Decorative accent line -->
          <div class="absolute top-0 left-0 right-0 h-1 bg-indigo-600 opacity-0 group-hover:opacity-100 transition-opacity" />

          <div class="card-body">
            <!-- Header -->
            <div class="flex items-start justify-between gap-3">
              <div class="min-w-0 flex-1">
                <h2 class="truncate text-lg font-bold text-slate-900 dark:text-slate-100" :title="project.name">
                  {{ project.name }}
                </h2>
                <p class="mt-1 line-clamp-2 text-sm text-slate-500 dark:text-slate-400">
                  {{ project.description || '説明なし' }}
                </p>
              </div>
              <Badge :variant="project.status === 'archived' ? 'gray' : 'success'">
                {{ project.status === 'archived' ? 'アーカイブ' : '有効' }}
              </Badge>
            </div>

            <!-- Stats -->
            <div class="mt-5 grid grid-cols-3 gap-3">
              <div class="rounded-lg bg-slate-50 p-3 text-center dark:bg-slate-700/50">
                <div class="flex items-center justify-center gap-1 mb-1">
                  <svg class="w-4 h-4 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M15 19.128a9.38 9.38 0 002.625.007 9.38 9.38 0 002.625-.007M15 19.128a9.38 9.38 0 01-2.625.007 9.38 9.38 0 01-2.625-.007M15 19.128v-3.75M15 19.128a9.38 9.38 0 002.625.007 9.38 9.38 0 002.625-.007M15 19.128a9.38 9.38 0 01-2.625.007 9.38 9.38 0 01-2.625-.007M15 19.128v-3.75" />
                  </svg>
                  <span class="text-xs font-medium text-slate-500 dark:text-slate-400">対象者</span>
                </div>
                <span class="text-xl font-bold text-slate-900 dark:text-slate-100">{{ project.target_count || 0 }}</span>
              </div>
              <div class="rounded-lg bg-slate-50 p-3 text-center dark:bg-slate-700/50">
                <div class="flex items-center justify-center gap-1 mb-1">
                  <svg class="w-4 h-4 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m2.25 0H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
                  </svg>
                  <span class="text-xs font-medium text-slate-500 dark:text-slate-400">ファイル</span>
                </div>
                <span class="text-xl font-bold text-slate-900 dark:text-slate-100">{{ project.file_count || 0 }}</span>
              </div>
              <div class="rounded-lg bg-slate-50 p-3 text-center dark:bg-slate-700/50">
                <div class="flex items-center justify-center gap-1 mb-1">
                  <svg class="w-4 h-4 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M21 7.5l-9-5.25L3 7.5m18 0l-9 5.25m9-5.25v9l-9 5.25M3 7.5l9 5.25M3 7.5v9l9 5.25m0-9v9" />
                  </svg>
                  <span class="text-xs font-medium text-slate-500 dark:text-slate-400">ガチャ</span>
                </div>
                <span class="text-xl font-bold text-slate-900 dark:text-slate-100">{{ project.gacha_set_count || 0 }}</span>
              </div>
            </div>

            <!-- Footer -->
            <div class="mt-5 flex items-center justify-between">
              <div class="flex items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
                <span class="flex items-center gap-1">
                  <svg v-if="project.is_public" class="w-3.5 h-3.5 text-emerald-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M2.036 12.322a1.012 1.012 0 010-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178z" />
                    <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                  </svg>
                  <svg v-else class="w-3.5 h-3.5 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M3.98 8.223A10.477 10.477 0 001.934 12C3.226 16.338 7.244 19.5 12 19.5c.993 0 1.953-.138 2.863-.395M6.228 6.228A10.45 10.45 0 0112 4.5c4.756 0 8.773 3.162 10.065 7.498a10.523 10.523 0 01-4.293 5.774M6.228 6.228L3 3m3.228 3.228l3.65 3.65m7.894 7.894L21 21m-3.228-3.228l-3.65-3.65m0 0a3 3 0 10-4.243-4.243m4.242 4.242L9.88 9.88" />
                  </svg>
                  {{ project.is_public ? '公開' : '非公開' }}
                </span>
                <span>{{ formatDate(project.created_at) }}</span>
              </div>
              <div class="flex gap-2">
                <button
                  class="btn btn-primary btn-sm"
                  @click="goToAdmin(project.id)"
                >
                  管理
                </button>
                <button
                  class="btn btn-secondary btn-sm"
                  @click="goToDetail(project.id)"
                >
                  詳細
                </button>
              </div>
            </div>
          </div>
        </article>
      </div>

      <!-- Empty State -->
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
