<script setup lang="ts">
import { ref, onBeforeUnmount, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { filesApi, gachaApi, targetsApi, projectsApi } from '@/api'
import { useToast } from '@/composables/useToast'
import StatCard from '@/components/common/StatCard.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'

const toast = useToast()

const route = useRoute()
const router = useRouter()
const projectId = Number(route.params.projectId)

const stats = ref({
  targetCount: 0,
  fileCount: 0,
  gachaSetCount: 0,
  totalRolls: 0,
})

const isLoading = ref(true)
const error = ref('')
const isDeleting = ref(false)
const projectName = ref('')
const showDeleteConfirm = ref(false)

async function loadStats() {
  try {
    isLoading.value = true
    error.value = ''

    const [files, gachaSets, targets] = await Promise.all([
      filesApi.list(projectId),
      gachaApi.listSets(projectId),
      targetsApi.list(projectId, false),
    ])

    const totalRolls = gachaSets.items.reduce((sum, set) => sum + (set.roll_count || 0), 0)

    stats.value = {
      targetCount: targets.items.length,
      fileCount: files.total,
      gachaSetCount: gachaSets.items.length,
      totalRolls,
    }

    const project = await projectsApi.get(projectId)
    projectName.value = project.name
  } catch (e: any) {
    error.value = e.response?.data?.detail || 'データの読み込みに失敗しました'
  } finally {
    isLoading.value = false
  }
}


function handleProjectNameUpdated(event: Event) {
  const detail = (event as CustomEvent<{ projectId: number; name: string }>).detail
  if (detail?.projectId === projectId) {
    projectName.value = detail.name
  }
}

onMounted(() => {
  loadStats()
  window.addEventListener('project-name-updated', handleProjectNameUpdated)
})

onBeforeUnmount(() => {
  window.removeEventListener('project-name-updated', handleProjectNameUpdated)
})

async function deleteProject() {
  try {
    isDeleting.value = true
    await projectsApi.delete(projectId)
    router.push('/my-projects')
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'プロジェクトの削除に失敗しました')
  } finally {
    isDeleting.value = false
    showDeleteConfirm.value = false
  }
}
</script>

<template>
  <div>
    <div class="page-header">
      <div>
        <h1 class="page-title dark:text-slate-100">ダッシュボード</h1>
        <p class="page-subtitle dark:text-slate-400">{{ projectName }}</p>
      </div>
    </div>

    <!-- Loading -->
    <div v-if="isLoading" class="flex justify-center py-12">
      <div class="animate-spin w-8 h-8 rounded-full border-2 border-slate-300 border-t-indigo-500" />
    </div>

    <!-- Error -->
    <div v-else-if="error" class="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg p-4">
      <div class="flex items-center gap-3">
        <svg class="w-5 h-5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
        <span class="text-red-700 dark:text-red-400">{{ error }}</span>
      </div>
      <button @click="loadStats" class="mt-3 text-sm text-red-600 dark:text-red-400 hover:text-red-800 dark:hover:text-red-300 underline">再試行</button>
    </div>

    <div v-else class="space-y-6">
      <!-- Stats Grid -->
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="対象者"
          :value="stats.targetCount"
          icon="👥"
          variant="primary"
        />
        <StatCard
          label="ファイル"
          :value="stats.fileCount"
          icon="📁"
          variant="default"
        />
        <StatCard
          label="ガチャセット"
          :value="stats.gachaSetCount"
          icon="🎰"
          variant="accent"
        />
        <StatCard
          label="ガチャ実行回数"
          :value="stats.totalRolls"
          icon="🎲"
          variant="success"
        />
      </div>

      <!-- Quick Actions -->
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">クイックアクション</h2>
        </div>
        <div class="card-body">
          <div class="flex flex-wrap gap-3">
            <router-link :to="`/projects/${projectId}/admin/targets`" class="btn btn-secondary">
              👥 対象者を管理
            </router-link>
            <router-link :to="`/projects/${projectId}/admin/files`" class="btn btn-secondary">
              📁 ファイルをアップロード
            </router-link>
            <router-link :to="`/projects/${projectId}/admin/gacha`" class="btn btn-secondary">
              🎰 ガチャを作成
            </router-link>
            <router-link :to="`/projects/${projectId}/admin/gacha-run`" class="btn btn-primary">
              ▶️ ガチャを実行
            </router-link>
          </div>
        </div>
      </div>

      <!-- Usage Guide -->
      <div class="card">
        <div class="card-header">
          <h2 class="card-title">使い方</h2>
        </div>
        <div class="card-body">
          <ol class="list-decimal list-inside text-slate-700 dark:text-slate-300 space-y-2">
            <li><strong>対象者を追加</strong> — ガチャで当てる視聴者を名前で登録します</li>
            <li><strong>ファイルをアップロード</strong> — 配布するファイルをアップロードします</li>
            <li><strong>ガチャセットを作成</strong> — 賞品と確率を設定してガチャを作成します</li>
            <li><strong>ガチャを実行</strong> — 対象者を指定してガチャを回します</li>
            <li><strong>DLリンクを共有</strong> — 対象者にDLリンクを送ると、自分の当選ファイルを確認できます</li>
          </ol>
        </div>
      </div>

      <!-- Danger Zone -->
      <div class="card border-red-200 dark:border-red-900/50">
        <div class="card-header border-red-100 dark:border-red-900/30">
          <h2 class="text-base font-semibold text-red-700 dark:text-red-400">⚠️ 危険ゾーン</h2>
        </div>
        <div class="card-body">
          <p class="text-sm text-red-600 dark:text-red-400 mb-4">このプロジェクトを完全に削除します。すべての対象者・ファイル・ガチャデータが削除され、取り消せません。</p>
          <button
            @click="showDeleteConfirm = true"
            :disabled="isDeleting"
            class="btn btn-danger btn-sm"
          >
            {{ isDeleting ? '削除中...' : 'プロジェクトを削除' }}
          </button>
        </div>
      </div>
    </div>

    <ConfirmDialog
      v-model:show="showDeleteConfirm"
      title="プロジェクト削除の確認"
      :message="`「${projectName}」を完全に削除しますか？すべての対象者・ファイル・ガチャデータが失われ、この操作は取り消せません。`"
      confirm-label="削除する"
      cancel-label="キャンセル"
      variant="danger"
      @confirm="deleteProject"
      @cancel="showDeleteConfirm = false"
    />
  </div>
</template>
