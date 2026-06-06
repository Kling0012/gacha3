<script setup lang="ts">
import { ref, onMounted, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { projectsApi, targetsApi } from '@/api'
import AppLayout from '@/components/common/AppLayout.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import type { Project, Target, GachaHistoryItem, GachaSetFilterItem, TargetFilterItem } from '@/types'

const route = useRoute()
const router = useRouter()

const projectId = Number(route.params.id)
const project = ref<Project | null>(null)
const targets = ref<Target[]>([])
const isLoading = ref(true)
const error = ref('')

// Gacha history state
const gachaHistory = ref<GachaHistoryItem[]>([])
const gachaSets = ref<GachaSetFilterItem[]>([])
const targetsWithRolls = ref<TargetFilterItem[]>([])
const historyLoading = ref(false)
const historyError = ref('')

// Filter state
const selectedTargetId = ref<number | undefined>(undefined)
const selectedGachaSetId = ref<number | undefined>(undefined)
const targetNameSearch = ref('')
const currentPage = ref(1)
const totalPages = ref(0)
const totalHistory = ref(0)

// Tab state
const activeTab = ref<'info' | 'history'>('info')

const isOwner = computed(() => project.value?.is_owner)

// Show history tab only for non-owners
const showHistoryTab = computed(() => !isOwner.value)

async function loadProject() {
  try {
    isLoading.value = true
    error.value = ''
    project.value = await projectsApi.get(projectId)

    if (project.value.is_owner) {
      // Owner: load targets for management display
      const targetsRes = await targetsApi.list(projectId, false)
      targets.value = targetsRes.items
    } else {
      // Non-owner: load gacha history data
      await loadGachaSetsForFilter()
      await loadTargetsForFilter()
      await loadGachaHistory()
      activeTab.value = 'history'
    }
  } catch (e: any) {
    error.value = e.response?.data?.detail || 'プロジェクトの読み込みに失敗しました'
  } finally {
    isLoading.value = false
  }
}

async function loadGachaSetsForFilter() {
  try {
    const response = await projectsApi.getGachaSetsForFilter(projectId)
    gachaSets.value = response.items
  } catch (e) {
    console.error('Failed to load gacha sets for filter', e)
  }
}

async function loadTargetsForFilter() {
  try {
    const response = await projectsApi.getTargetsForFilter(projectId)
    targetsWithRolls.value = response.items
  } catch (e) {
    console.error('Failed to load targets for filter', e)
  }
}

async function loadGachaHistory() {
  if (isOwner.value) return

  try {
    historyLoading.value = true
    historyError.value = ''

    const response = await projectsApi.getGachaHistory(projectId, {
      target_id: selectedTargetId.value,
      gacha_set_id: selectedGachaSetId.value,
      target_name: targetNameSearch.value || undefined,
      page: currentPage.value,
      page_size: 50
    })

    gachaHistory.value = response.items
    totalHistory.value = response.total
    totalPages.value = response.pages
  } catch (e: any) {
    historyError.value = e.response?.data?.detail || '抽選履歴の読み込みに失敗しました'
  } finally {
    historyLoading.value = false
  }
}

function applyFilters() {
  currentPage.value = 1
  loadGachaHistory()
}

function clearFilters() {
  selectedTargetId.value = undefined
  selectedGachaSetId.value = undefined
  targetNameSearch.value = ''
  currentPage.value = 1
  loadGachaHistory()
}

function goToPage(page: number) {
  currentPage.value = page
  loadGachaHistory()
}

function goToAdmin() {
  router.push(`/projects/${projectId}/admin`)
}

function formatDate(dateStr: string): string {
  return new Date(dateStr).toLocaleDateString('ja-JP')
}

function formatDateTime(dateStr: string): string {
  return new Date(dateStr).toLocaleString('ja-JP')
}

// Watch for filter changes
watch([selectedTargetId, selectedGachaSetId], () => {
  // Don't auto-reload, let user click apply
})

onMounted(() => {
  loadProject()
})
</script>

<template>
  <AppLayout>
    <div class="max-w-4xl mx-auto">
      <!-- Loading -->
      <LoadingSpinner v-if="isLoading" size="lg" />

      <!-- Error -->
      <ErrorMessage
        v-else-if="error"
        :message="error"
        :on-retry="loadProject"
      />

      <template v-else-if="project">
        <!-- Header -->
        <div class="flex items-start justify-between mb-6">
          <div>
            <h1 class="text-2xl font-bold text-gray-900">{{ project.name }}</h1>
            <p class="text-gray-600 mt-1">{{ project.description || '説明なし' }}</p>
          </div>
          <button v-if="isOwner" @click="goToAdmin" class="btn btn-primary">
            管理画面
          </button>
        </div>

        <!-- Stats -->
        <div class="grid grid-cols-3 gap-4 mb-6">
          <div class="bg-white rounded-lg shadow p-4 text-center">
            <div class="text-2xl font-bold text-gray-900">{{ targets.length }}</div>
            <div class="text-sm text-gray-500">対象者</div>
          </div>
          <div class="bg-white rounded-lg shadow p-4 text-center">
            <div class="text-2xl font-bold text-gray-900">{{ project.file_count || 0 }}</div>
            <div class="text-sm text-gray-500">ファイル</div>
          </div>
          <div class="bg-white rounded-lg shadow p-4 text-center">
            <div class="text-2xl font-bold text-gray-900">{{ project.gacha_set_count || 0 }}</div>
            <div class="text-sm text-gray-500">ガチャセット</div>
          </div>
        </div>

        <!-- Tabs for non-owners -->
        <div v-if="showHistoryTab" class="mb-6">
          <div class="border-b border-gray-200">
            <nav class="-mb-px flex space-x-8">
              <button
                @click="activeTab = 'history'"
                :class="[
                  activeTab === 'history'
                    ? 'border-primary-500 text-primary-600'
                    : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300',
                  'whitespace-nowrap py-4 px-1 border-b-2 font-medium text-sm'
                ]"
              >
                抽選履歴
              </button>
              <button
                @click="activeTab = 'info'"
                :class="[
                  activeTab === 'info'
                    ? 'border-primary-500 text-primary-600'
                    : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300',
                  'whitespace-nowrap py-4 px-1 border-b-2 font-medium text-sm'
                ]"
              >
                プロジェクト情報
              </button>
            </nav>
          </div>
        </div>

        <!-- History Tab Content (for non-owners) -->
        <div v-if="showHistoryTab && activeTab === 'history'">
          <!-- Filters -->
          <div class="bg-white rounded-lg shadow p-4 mb-4">
            <div class="grid grid-cols-1 md:grid-cols-4 gap-4">
              <!-- Target Name Search -->
              <div>
                <label class="block text-sm font-medium text-gray-700 mb-1">対象者名で検索</label>
                <input
                  v-model="targetNameSearch"
                  type="text"
                  class="input w-full"
                  placeholder="名前を入力..."
                  @keyup.enter="applyFilters"
                />
              </div>

              <!-- Target Filter -->
              <div>
                <label class="block text-sm font-medium text-gray-700 mb-1">対象者でフィルタ</label>
                <select v-model="selectedTargetId" class="input w-full">
                  <option :value="undefined">すべて</option>
                  <option
                    v-for="target in targetsWithRolls"
                    :key="target.id"
                    :value="target.id"
                  >
                    {{ target.name }}
                  </option>
                </select>
              </div>

              <!-- Gacha Set Filter -->
              <div>
                <label class="block text-sm font-medium text-gray-700 mb-1">ガチャセットでフィルタ</label>
                <select v-model="selectedGachaSetId" class="input w-full">
                  <option :value="undefined">すべて</option>
                  <option
                    v-for="gs in gachaSets"
                    :key="gs.id"
                    :value="gs.id"
                  >
                    {{ gs.name }}
                  </option>
                </select>
              </div>

              <!-- Buttons -->
              <div class="flex items-end gap-2">
                <button @click="applyFilters" class="btn btn-primary flex-1">
                  適用
                </button>
                <button @click="clearFilters" class="btn btn-secondary">
                  クリア
                </button>
              </div>
            </div>
          </div>

          <!-- History Loading -->
          <LoadingSpinner v-if="historyLoading" size="md" />

          <!-- History Error -->
          <ErrorMessage
            v-else-if="historyError"
            :message="historyError"
            :on-retry="loadGachaHistory"
          />

          <!-- History List -->
          <div v-else class="bg-white rounded-lg shadow">
            <div class="px-4 py-3 border-b flex items-center justify-between">
              <h2 class="font-semibold text-gray-900">抽選履歴</h2>
              <span class="text-sm text-gray-500">全{{ totalHistory }}件</span>
            </div>

            <div v-if="gachaHistory.length > 0" class="overflow-x-auto">
              <table class="min-w-full divide-y divide-gray-200">
                <thead class="bg-gray-50">
                  <tr>
                    <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">日時</th>
                    <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">対象者</th>
                    <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">ガチャセット</th>
                    <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">結果</th>
                    <th class="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">回数</th>
                  </tr>
                </thead>
                <tbody class="bg-white divide-y divide-gray-200">
                  <tr v-for="roll in gachaHistory" :key="roll.id" class="hover:bg-gray-50">
                    <td class="px-4 py-3 whitespace-nowrap text-sm text-gray-500">
                      {{ formatDateTime(roll.rolled_at) }}
                    </td>
                    <td class="px-4 py-3 whitespace-nowrap text-sm font-medium text-gray-900">
                      {{ roll.target_name }}
                    </td>
                    <td class="px-4 py-3 whitespace-nowrap text-sm text-gray-500">
                      {{ roll.gacha_set_name }}
                    </td>
                    <td class="px-4 py-3 whitespace-nowrap">
                      <span
                        v-if="roll.is_lose"
                        class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-800"
                      >
                        はずれ
                      </span>
                      <span
                        v-else
                        class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800"
                      >
                        {{ roll.prize_name }}
                      </span>
                    </td>
                    <td class="px-4 py-3 whitespace-nowrap text-sm text-gray-500">
                      #{{ roll.roll_number }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div v-else class="p-8 text-center text-gray-500">
              抽選履歴がありません
            </div>

            <!-- Pagination -->
            <div v-if="totalPages > 1" class="px-4 py-3 border-t flex items-center justify-between">
              <div class="text-sm text-gray-500">
                {{ currentPage }} / {{ totalPages }} ページ
              </div>
              <div class="flex gap-2">
                <button
                  @click="goToPage(currentPage - 1)"
                  :disabled="currentPage === 1"
                  class="btn btn-secondary text-sm"
                  :class="{ 'opacity-50 cursor-not-allowed': currentPage === 1 }"
                >
                  前へ
                </button>
                <button
                  @click="goToPage(currentPage + 1)"
                  :disabled="currentPage === totalPages"
                  class="btn btn-secondary text-sm"
                  :class="{ 'opacity-50 cursor-not-allowed': currentPage === totalPages }"
                >
                  次へ
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- Info Tab Content (for non-owners) or Owner View -->
        <div v-if="!showHistoryTab || activeTab === 'info'">
          <!-- Targets -->
          <div class="bg-white rounded-lg shadow">
            <div class="px-4 py-3 border-b">
              <h2 class="font-semibold text-gray-900">対象者一覧</h2>
            </div>
            <div v-if="targets.length > 0" class="divide-y">
              <div
                v-for="target in targets"
                :key="target.id"
                class="px-4 py-3 flex items-center justify-between"
              >
                <div class="min-w-0 flex-1">
                  <p class="font-medium text-gray-900 truncate" :title="target.name">{{ target.name }}</p>
                  <p class="text-sm text-gray-500">
                    当選: {{ target.file_count }}ファイル / {{ target.prize_count }}回
                  </p>
                </div>
                <span class="text-sm text-gray-400 flex-shrink-0 ml-4">
                  {{ formatDate(target.created_at) }}
                </span>
              </div>
            </div>
            <div v-else class="p-8 text-center text-gray-500">
              対象者がいません
            </div>
          </div>
        </div>
      </template>
    </div>
  </AppLayout>
</template>
