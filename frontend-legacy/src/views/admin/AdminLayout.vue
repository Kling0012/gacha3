<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { projectsApi } from '@/api'
import AppLayout from '@/components/common/AppLayout.vue'

const route = useRoute()
const projectName = ref('')
const loadError = ref('')
const isEditingProjectName = ref(false)
const editProjectName = ref('')
const isSavingProjectName = ref(false)
const projectNameError = ref('')

const projectId = computed(() => Number(route.params.projectId))

const navItems = computed(() => [
  { label: 'ダッシュボード', to: `/projects/${projectId.value}/admin`, names: ['admin-dashboard', 'admin-dashboard-alt'] },
  { label: '対象者', to: `/projects/${projectId.value}/admin/targets`, names: ['admin-targets', 'admin-target-files'] },
  { label: 'ファイル', to: `/projects/${projectId.value}/admin/files`, names: ['admin-files'] },
  { label: 'タグ', to: `/projects/${projectId.value}/admin/tags`, names: ['admin-tags'] },
  { label: 'ガチャ設定', to: `/projects/${projectId.value}/admin/gacha`, names: ['admin-gacha'] },
  { label: 'ガチャ実行', to: `/projects/${projectId.value}/admin/gacha-run`, names: ['admin-gacha-run'] },
  { label: '履歴', to: `/projects/${projectId.value}/admin/gacha-history`, names: ['admin-gacha-history'] },
])

function isActive(names: string[]): boolean {
  return names.includes(String(route.name || ''))
}

async function loadProject() {
  if (!projectId.value) return
  try {
    loadError.value = ''
    const project = await projectsApi.get(projectId.value)
    projectName.value = project.name
    editProjectName.value = project.name
  } catch (e: any) {
    loadError.value = e.response?.data?.detail || 'プロジェクト情報の読み込みに失敗しました'
    projectName.value = `Project #${projectId.value}`
  }
}


function openProjectNameEdit() {
  editProjectName.value = projectName.value
  projectNameError.value = ''
  isEditingProjectName.value = true
}

function cancelProjectNameEdit() {
  editProjectName.value = projectName.value
  projectNameError.value = ''
  isEditingProjectName.value = false
}

async function saveProjectName() {
  const trimmedName = editProjectName.value.trim()
  if (!trimmedName) {
    projectNameError.value = 'プロジェクト名を入力してください'
    return
  }

  isSavingProjectName.value = true
  projectNameError.value = ''
  try {
    const updated = await projectsApi.update(projectId.value, { name: trimmedName })
    projectName.value = updated.name
    editProjectName.value = updated.name
    isEditingProjectName.value = false
    window.dispatchEvent(new CustomEvent('project-name-updated', {
      detail: { projectId: projectId.value, name: updated.name },
    }))
  } catch (e: any) {
    projectNameError.value = e.response?.data?.detail || 'プロジェクト名の更新に失敗しました'
  } finally {
    isSavingProjectName.value = false
  }
}

onMounted(() => {
  loadProject()
})
</script>

<template>
  <AppLayout>
    <div class="lg:flex lg:gap-8">
      <!-- Sidebar -->
      <aside class="mb-6 lg:mb-0 lg:w-64 lg:shrink-0">
        <div class="sticky top-20 space-y-4">
          <!-- Project Info Card -->
          <div class="card p-4">
            <router-link
              :to="`/projects/${projectId}`"
              class="inline-flex items-center gap-1 text-sm font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300 transition-colors"
            >
              <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M15.75 19.5L8.25 12l7.5-7.5" />
              </svg>
              プロジェクト詳細
            </router-link>
            <h1 class="mt-3 truncate text-base font-bold text-slate-900 dark:text-slate-100" :title="projectName">
              {{ projectName || 'プロジェクト管理' }}
            </h1>
            <div v-if="isEditingProjectName" class="mt-3 space-y-2">
              <input
                v-model="editProjectName"
                type="text"
                class="input w-full text-sm"
                maxlength="255"
                @keyup.enter="saveProjectName"
                @keyup.esc="cancelProjectNameEdit"
              />
              <div class="flex items-center gap-2">
                <button
                  type="button"
                  class="btn btn-primary btn-sm"
                  :disabled="isSavingProjectName || !editProjectName.trim()"
                  @click="saveProjectName"
                >
                  {{ isSavingProjectName ? '保存中...' : '保存' }}
                </button>
                <button type="button" class="btn btn-secondary btn-sm" @click="cancelProjectNameEdit">
                  キャンセル
                </button>
              </div>
              <p v-if="projectNameError" class="text-xs text-red-600 dark:text-red-400">{{ projectNameError }}</p>
            </div>
            <button
              v-else
              type="button"
              class="mt-2 text-xs font-medium text-slate-500 hover:text-indigo-600 dark:text-slate-400 dark:hover:text-indigo-300"
              @click="openProjectNameEdit"
            >
              名前を変更
            </button>
            <p v-if="loadError" class="mt-2 text-xs text-red-600">{{ loadError }}</p>
          </div>

          <!-- Navigation -->
          <nav class="card p-2 space-y-0.5">
            <router-link
              v-for="item in navItems"
              :key="item.to"
              :to="item.to"
              class="flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-all duration-150"
              :class="isActive(item.names)
                ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-900/20 dark:text-indigo-300'
                : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-700 dark:hover:text-slate-100'"
            >
              <span class="w-1.5 h-1.5 rounded-full transition-colors"
                :class="isActive(item.names) ? 'bg-indigo-500' : 'bg-slate-300 dark:bg-slate-600'"
              />
              {{ item.label }}
            </router-link>
          </nav>
        </div>
      </aside>

      <!-- Main Content -->
      <section class="min-w-0 flex-1">
        <router-view />
      </section>
    </div>
  </AppLayout>
</template>
