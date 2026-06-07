<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useToast } from '@/composables/useToast'
import { targetsApi, filesApi } from '@/api'
import Modal from '@/components/common/Modal.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import Badge from '@/components/common/Badge.vue'
import type { Target, File, TargetDLFile, TargetDLTextEntry } from '@/types'

const route = useRoute()
const router = useRouter()
const toast = useToast()

const projectId = computed(() => Number(route.params.projectId))
const targetId = computed(() => Number(route.params.targetId))

const target = ref<Target | null>(null)
const loading = ref(true)
const saving = ref(false)

// Files
type DLEntry = TargetDLFile | TargetDLTextEntry
const gachaFiles = ref<DLEntry[]>([])  // Files won via gacha
const commonFiles = ref<DLEntry[]>([]) // Files added manually
const availableFiles = ref<File[]>([])
const loadingFiles = ref(false)

// Modals
const showAddModal = ref(false)
const selectedFileIds = ref<Set<number>>(new Set())
const searchQuery = ref('')

// Filtered available files
const filteredAvailableFiles = computed(() => {
  if (!searchQuery.value.trim()) return availableFiles.value
  const query = searchQuery.value.toLowerCase()
  return availableFiles.value.filter(f =>
    f.original_name.toLowerCase().includes(query)
  )
})

// DL origin
const dlOrigin = typeof window !== 'undefined' ? window.location.origin : ''

// Load target info
async function loadTarget() {
  try {
    const targets = await targetsApi.list(projectId.value, true)
    target.value = targets.items.find(t => t.id === targetId.value) || null
    if (!target.value) {
      toast.error('対象者が見つかりません')
      router.push(`/projects/${projectId.value}/admin/targets`)
    }
  } catch (e: any) {
    toast.error(e.response?.data?.detail || '対象者の取得に失敗しました')
  }
}

// Load files
async function loadFiles() {
  loading.value = true
  try {
    // Load target's DL page to get file list
    if (target.value) {
      const dlPage = await targetsApi.getDLPage(target.value.dl_token)
      // Combine regular files and text entries for gacha files
      gachaFiles.value = [
        ...(dlPage.files || []),
        ...(dlPage.text_entries || [])
      ]
      // Combine common files and common text entries
      commonFiles.value = [
        ...(dlPage.common_files || []),
        ...(dlPage.common_text_entries || [])
      ]
    }
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'ファイルの読み込みに失敗しました')
  } finally {
    loading.value = false
  }
}

// Load available files for adding
async function loadAvailableFiles() {
  loadingFiles.value = true
  try {
    const allFiles = await filesApi.listAll(projectId.value)
    // Filter out already added common files (including text entries)
    const commonFileIds = new Set([
      ...commonFiles.value.map(f => f.id),
      ...commonFiles.value.filter(f => 'text_content' in f).map(f => f.id)
    ])
    // Include both regular files and text prizes
    availableFiles.value = allFiles.filter((f: File) => !commonFileIds.has(f.id))
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'ファイルの読み込みに失敗しました')
  } finally {
    loadingFiles.value = false
  }
}

// Open add modal
async function openAddModal() {
  selectedFileIds.value = new Set()
  searchQuery.value = ''
  showAddModal.value = true
  await loadAvailableFiles()
}

// Toggle file selection
function toggleFileSelection(fileId: number) {
  const s = new Set(selectedFileIds.value)
  if (s.has(fileId)) s.delete(fileId)
  else s.add(fileId)
  selectedFileIds.value = s
}

// Add selected files as common files
async function addSelectedFiles() {
  if (selectedFileIds.value.size === 0) return

  saving.value = true
  try {
    for (const fileId of selectedFileIds.value) {
      await targetsApi.addCommonFile(projectId.value, targetId.value, fileId)
    }
    toast.success(`${selectedFileIds.value.size}個のファイルを追加しました`)
    showAddModal.value = false
    await loadFiles()
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'ファイルの追加に失敗しました')
  } finally {
    saving.value = false
  }
}

// Remove common file
async function removeCommonFile(fileId: number) {
  try {
    await targetsApi.removeCommonFile(projectId.value, targetId.value, fileId)
    toast.success('ファイルを削除しました')
    await loadFiles()
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'ファイルの削除に失敗しました')
  }
}

// Format file size
function formatSize(bytes: number): string {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

// Copy DL link
function copyDLLink() {
  if (!target.value) return
  const url = `${dlOrigin}/dl/${target.value.dl_token}`
  navigator.clipboard.writeText(url)
  toast.success('DLリンクをコピーしました')
}

// Check if a DLEntry is a text entry
function isTextEntry(file: DLEntry): boolean {
  return 'text_content' in file
}

onMounted(async () => {
  await loadTarget()
  if (target.value) {
    await loadFiles()
  }
})
</script>

<template>
  <div>
    <!-- Page Header -->
    <div class="page-header">
      <div>
        <router-link
          :to="`/projects/${projectId}/admin/targets`"
          class="text-sm text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-300 mb-2 inline-block transition-colors"
        >
          ← 対象者一覧に戻る
        </router-link>
        <h1 class="page-title">
          {{ target?.name }} のファイル管理
        </h1>
      </div>
      <div class="flex gap-2">
        <button @click="copyDLLink" class="btn btn-secondary">
          📋 DLリンクをコピー
        </button>
        <button @click="openAddModal" class="btn btn-primary">
          + ファイルを追加
        </button>
      </div>
    </div>

    <!-- Info Card -->
    <div v-if="target" class="card mb-6">
      <div class="card-body">
        <div class="text-sm text-indigo-800 dark:text-indigo-300 space-y-1">
          <p>
            <strong class="text-slate-700 dark:text-slate-300">DLリンク:</strong>
            <span class="font-mono text-xs select-all ml-1">{{ `${dlOrigin}/dl/${target.dl_token}` }}</span>
          </p>
          <p class="flex flex-wrap items-center gap-2">
            <span class="text-slate-700 dark:text-slate-300"><strong>ガチャ獲得ファイル:</strong></span>
            <Badge variant="primary">{{ gachaFiles.length }}個</Badge>
            <span class="text-slate-700 dark:text-slate-300"><strong>追加ファイル:</strong></span>
            <Badge variant="success">{{ commonFiles.length }}個</Badge>
          </p>
        </div>
      </div>
    </div>

    <!-- Loading -->
    <LoadingSpinner v-if="loading" size="lg" />

    <!-- Files Section -->
    <div v-else class="space-y-6">
      <!-- Gacha Files (Won via gacha) -->
      <div class="card">
        <div class="card-header">
          <div class="flex items-center gap-2">
            <span>🎁</span>
            <h2 class="text-lg font-semibold text-slate-900 dark:text-slate-100">ガチャで獲得したファイル</h2>
          </div>
          <p class="text-sm text-slate-500 dark:text-slate-400 mt-1">
            ガチャで獲得した景品ファイル・テキスト景品（ダウンロードページに自動で表示されます）
          </p>
        </div>

        <div v-if="gachaFiles.length === 0" class="p-8 text-center text-slate-500 dark:text-slate-400">
          まだガチャで獲得したファイルはありません
        </div>

        <div v-else class="table-container border-0 rounded-none">
          <table class="table">
            <thead>
              <tr>
                <th>ファイル名</th>
                <th>タイプ</th>
                <th>サイズ</th>
                <th>ガチャセット</th>
                <th>タグ</th>
                <th class="text-right">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="file in gachaFiles" :key="file.id">
                <td class="font-medium text-slate-900 dark:text-slate-100 whitespace-nowrap">
                  {{ file.original_name }}
                </td>
                <td>
                  <Badge v-if="isTextEntry(file)" variant="primary">テキスト景品</Badge>
                  <Badge v-else variant="gray">ファイル</Badge>
                </td>
                <td class="text-slate-500 dark:text-slate-400 whitespace-nowrap">
                  {{ 'file_size' in file && file.file_size ? formatSize(file.file_size) : '-' }}
                </td>
                <td class="text-slate-500 dark:text-slate-400 whitespace-nowrap">
                  {{ file.gacha_set_name || '-' }}
                </td>
                <td>
                  <Badge v-if="file.tag_name" variant="warning">{{ file.tag_name }}</Badge>
                  <span v-else class="text-slate-300 dark:text-slate-600">-</span>
                </td>
                <td class="text-right whitespace-nowrap">
                  <span class="text-slate-400 dark:text-slate-500 text-sm">（自動追加）</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Common Files (Added manually) -->
      <div class="card">
        <div class="card-header">
          <div class="flex items-center gap-2">
            <span>📎</span>
            <h2 class="text-lg font-semibold text-slate-900 dark:text-slate-100">追加したファイル</h2>
          </div>
          <p class="text-sm text-slate-500 dark:text-slate-400 mt-1">
            手動で追加したファイル・テキスト景品（DLページに表示 / 削除可能）
          </p>
        </div>

        <div v-if="commonFiles.length === 0" class="p-8 text-center text-slate-500 dark:text-slate-400">
          追加されたファイルはありません。「ファイルを追加」ボタンで追加してください
        </div>

        <div v-else class="table-container border-0 rounded-none">
          <table class="table">
            <thead>
              <tr>
                <th>ファイル名</th>
                <th>タイプ</th>
                <th>サイズ</th>
                <th class="text-right">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="file in commonFiles" :key="file.id">
                <td class="font-medium text-slate-900 dark:text-slate-100 whitespace-nowrap">
                  {{ file.original_name }}
                </td>
                <td>
                  <Badge v-if="isTextEntry(file)" variant="primary">テキスト景品</Badge>
                  <Badge v-else variant="gray">ファイル</Badge>
                </td>
                <td class="text-slate-500 dark:text-slate-400 whitespace-nowrap">
                  {{ 'file_size' in file && file.file_size ? formatSize(file.file_size) : '-' }}
                </td>
                <td class="text-right whitespace-nowrap">
                  <button
                    @click="removeCommonFile(file.id)"
                    class="text-red-600 hover:text-red-800 dark:text-red-400 dark:hover:text-red-300 text-sm font-medium transition-colors"
                  >
                    削除
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Add File Modal -->
    <Modal v-model:show="showAddModal" title="ファイルを追加" size="lg">
      <div class="space-y-4">
        <LoadingSpinner v-if="loadingFiles" size="md" />

        <div v-else-if="availableFiles.length === 0" class="py-8 text-center text-slate-500 dark:text-slate-400">
          追加できるファイルがありません。先にファイルをアップロードしてください。
        </div>

        <template v-else>
          <!-- Search -->
          <div>
            <input
              v-model="searchQuery"
              type="text"
              placeholder="🔍 ファイル名で検索..."
              class="input w-full"
            />
          </div>

          <div v-if="filteredAvailableFiles.length === 0" class="py-8 text-center text-slate-500 dark:text-slate-400">
            検索結果がありません
          </div>

          <div v-else class="overflow-y-auto max-h-[50vh] custom-scrollbar">
            <table class="table">
              <thead>
                <tr>
                  <th class="w-10"></th>
                  <th>ファイル名</th>
                  <th>タイプ</th>
                  <th>サイズ</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="file in filteredAvailableFiles"
                  :key="file.id"
                  @click="toggleFileSelection(file.id)"
                  class="cursor-pointer"
                  :class="{ '!bg-indigo-50 dark:!bg-indigo-900/20': selectedFileIds.has(file.id) }"
                >
                  <td>
                    <input
                      type="checkbox"
                      :checked="selectedFileIds.has(file.id)"
                      @click.stop
                      @change="toggleFileSelection(file.id)"
                      class="rounded"
                    />
                  </td>
                  <td class="font-medium text-slate-900 dark:text-slate-100">{{ file.original_name }}</td>
                  <td>
                    <Badge v-if="file.file_type === 'text'" variant="primary">テキスト景品</Badge>
                    <Badge v-else variant="gray">ファイル</Badge>
                  </td>
                  <td class="text-slate-500 dark:text-slate-400">{{ formatSize(file.file_size) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>

        <div class="flex justify-between items-center pt-4 border-t border-slate-200 dark:border-slate-700">
          <span class="text-sm text-slate-500 dark:text-slate-400">{{ selectedFileIds.size }}個選択中</span>
          <div class="flex gap-3">
            <button
              type="button"
              @click="showAddModal = false"
              class="btn btn-secondary btn-sm"
            >
              キャンセル
            </button>
            <button
              @click="addSelectedFiles"
              :disabled="selectedFileIds.size === 0 || saving"
              class="btn btn-primary btn-sm"
            >
              {{ saving ? '追加中...' : '追加' }}
            </button>
          </div>
        </div>
      </div>
    </Modal>
  </div>
</template>
