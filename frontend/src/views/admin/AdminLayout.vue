<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { projectsApi } from '@/api'
import AppLayout from '@/components/common/AppLayout.vue'

const route = useRoute()
const projectName = ref('')
const loadError = ref('')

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
  } catch (e: any) {
    loadError.value = e.response?.data?.detail || 'プロジェクト情報の読み込みに失敗しました'
    projectName.value = `Project #${projectId.value}`
  }
}

onMounted(() => {
  loadProject()
})
</script>

<template>
  <AppLayout>
    <div class="lg:flex lg:gap-6">
      <aside class="mb-6 lg:mb-0 lg:w-64 lg:shrink-0">
        <div class="sticky top-20 space-y-4">
          <div class="rounded-lg border border-gray-200 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-800">
            <router-link :to="`/projects/${projectId}`" class="text-sm text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300">
              ← プロジェクト詳細
            </router-link>
            <h1 class="mt-3 truncate text-base font-semibold text-gray-900 dark:text-slate-100" :title="projectName">
              {{ projectName || 'プロジェクト管理' }}
            </h1>
            <p v-if="loadError" class="mt-2 text-xs text-red-600">{{ loadError }}</p>
          </div>

          <nav class="rounded-lg border border-gray-200 bg-white p-2 shadow-sm dark:border-slate-700 dark:bg-slate-800">
            <router-link
              v-for="item in navItems"
              :key="item.to"
              :to="item.to"
              class="block rounded-md px-3 py-2 text-sm font-medium transition-colors"
              :class="isActive(item.names) ? 'bg-blue-50 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300' : 'text-gray-600 hover:bg-gray-50 hover:text-gray-900 dark:text-slate-300 dark:hover:bg-slate-700 dark:hover:text-slate-100'"
            >
              {{ item.label }}
            </router-link>
          </nav>
        </div>
      </aside>

      <section class="min-w-0 flex-1">
        <router-view />
      </section>
    </div>
  </AppLayout>
</template>
