<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { targetsApi } from '@/api'
import { useToast } from '@/composables/useToast'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import Modal from '@/components/common/Modal.vue'
import Badge from '@/components/common/Badge.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import type { Target, File } from '@/types'

const toast = useToast()

const route = useRoute()
const projectId = Number(route.params.projectId)

const loading = ref(false)
const loadError = ref('')
const targets = ref<Target[]>([])
const includeArchived = ref(false)
const searchQuery = ref('')

// 検索フィルタリング
const filteredTargets = computed(() => {
  if (!searchQuery.value.trim()) {
    return targets.value
  }
  const query = searchQuery.value.toLowerCase()
  return targets.value.filter(t =>
    t.name.toLowerCase().includes(query) ||
    (t.archived_name?.toLowerCase().includes(query) ?? false)
  )
})

// Add modal
const showAddModal = ref(false)
const newTargetName = ref('')
const creating = ref(false)

// Edit modal
const showEditModal = ref(false)
const editingTarget = ref<Target | null>(null)
const editingTargetName = ref('')
const updating = ref(false)

// File modal
const showFileModal = ref(false)
const fileModalTarget = ref<Target | null>(null)
const loadingFiles = ref(false)
const availableFiles = ref<File[]>([])
const selectedFileIds = ref<Set<number>>(new Set())
const addingFiles = ref(false)

// Confirm dialogs
const showArchiveConfirm = ref(false)
const archiveTargetRef = ref<Target | null>(null)

const showRotateConfirm = ref(false)
const rotateTargetId = ref<number | null>(null)

async function loadTargets() {
  loading.value = true
  loadError.value = ''
  try {
    const response = await targetsApi.list(projectId, includeArchived.value)
    targets.value = response.items
  } catch (e: any) {
    loadError.value = e.response?.data?.detail || '対象者の読み込みに失敗しました'
  } finally {
    loading.value = false
  }
}

async function createTarget() {
  creating.value = true
  try {
    await targetsApi.create(projectId, { name: newTargetName.value })
    showAddModal.value = false
    newTargetName.value = ''
    await loadTargets()
    toast.success('対象者を追加しました')
  } catch (e: any) {
    toast.error(e.response?.data?.detail || '追加に失敗しました')
  } finally {
    creating.value = false
  }
}

function openEditModal(target: Target) {
  editingTarget.value = target
  editingTargetName.value = target.name
  showEditModal.value = true
}

async function updateTargetName() {
  if (!editingTarget.value) return
  updating.value = true
  try {
    await targetsApi.update(projectId, editingTarget.value.id, { name: editingTargetName.value })
    showEditModal.value = false
    await loadTargets()
    toast.success('対象者名を更新しました')
  } catch (e: any) {
    toast.error(e.response?.data?.detail || '更新に失敗しました')
  } finally {
    updating.value = false
  }
}

function confirmArchive(target: Target) {
  archiveTargetRef.value = target
  showArchiveConfirm.value = true
}

async function handleArchive() {
  if (!archiveTargetRef.value) return
  try {
    await targetsApi.archive(projectId, archiveTargetRef.value.id)
    await loadTargets()
    toast.success('対象者をアーカイブしました')
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'アーカイブに失敗しました')
  } finally {
    showArchiveConfirm.value = false
    archiveTargetRef.value = null
  }
}

function confirmRotateToken(targetId: number) {
  rotateTargetId.value = targetId
  showRotateConfirm.value = true
}

async function handleRotateToken() {
  if (rotateTargetId.value == null) return
  try {
    await targetsApi.rotateToken(projectId, rotateTargetId.value)
    await loadTargets()
    toast.success('DLリンクを更新しました')
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'ローテーションに失敗しました')
  } finally {
    showRotateConfirm.value = false
    rotateTargetId.value = null
  }
}

function copyDLLink(target: Target) {
  const url = `${window.location.origin}${target.dl_url}`
  navigator.clipboard.writeText(url)
  toast.success('DLリンクをコピーしました')
}

function formatDate(dateStr: string | null | undefined): string {
  if (!dateStr) return '-'
  return new Date(dateStr).toLocaleString('ja-JP', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatFileSize(bytes: number): string {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
}

function getFileIcon(mime: string | null): string {
  if (!mime) return '📄'
  if (mime.startsWith('image/')) return '🖼️'
  if (mime.startsWith('video/')) return '🎬'
  if (mime.startsWith('audio/')) return '🎵'
  if (mime.includes('pdf')) return '📕'
  if (mime.includes('zip') || mime.includes('compressed')) return '🗜️'
  return '📄'
}

function toggleFileSelection(fileId: number) {
  const s = new Set(selectedFileIds.value)
  if (s.has(fileId)) s.delete(fileId)
  else s.add(fileId)
  selectedFileIds.value = s
}

async function addSelectedFiles() {
  if (!fileModalTarget.value || selectedFileIds.value.size === 0) return

  addingFiles.value = true
  try {
    for (const fileId of selectedFileIds.value) {
      await targetsApi.addCommonFile(projectId, fileModalTarget.value.id, fileId)
    }
    toast.success(`${selectedFileIds.value.size}個のファイルを追加しました`)
    showFileModal.value = false
    await loadTargets()
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'ファイルの追加に失敗しました')
  } finally {
    addingFiles.value = false
  }
}

onMounted(() => {
  loadTargets()
})
</script>

<template>
  <div>
    <!-- Header -->
    <div class="page-header">
      <h1 class="page-title">対象者管理</h1>
      <button @click="showAddModal = true" class="btn btn-primary">
        + 対象者を追加
      </button>
    </div>

    <!-- Loading / Error -->
    <LoadingSpinner v-if="loading" size="lg" />
    <ErrorMessage v-else-if="loadError" :message="loadError" :on-retry="loadTargets" />

    <div v-else>
      <!-- Empty state when no targets at all -->
      <EmptyState
        v-if="targets.length === 0"
        icon="👥"
        title="対象者がいません"
        description="対象者を追加して、ファイルの配布先を設定しましょう。"
        action-label="対象者を追加"
        @action="showAddModal = true"
      />

      <!-- Target list card -->
      <div v-else class="card">
        <!-- Card header with search & filter -->
        <div class="card-header flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <h2 class="text-base font-semibold text-gray-900 dark:text-slate-100">対象者一覧</h2>
          <div class="flex items-center gap-3">
            <div class="relative">
              <input
                v-model="searchQuery"
                type="text"
                placeholder="名前で検索..."
                class="input pl-9 py-1.5 text-sm w-48"
              />
              <span class="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 dark:text-slate-500">🔍</span>
            </div>
            <label class="flex items-center text-sm text-gray-600 dark:text-slate-400 shrink-0 cursor-pointer">
              <input
                v-model="includeArchived"
                type="checkbox"
                class="mr-2 rounded border-gray-300 dark:border-slate-600 text-primary-600 focus:ring-primary-500"
                @change="loadTargets"
              />
              アーカイブ済みも表示
            </label>
          </div>
        </div>

        <!-- Empty search result -->
        <EmptyState
          v-if="filteredTargets.length === 0"
          icon="🔍"
          title="検索結果がありません"
          description="別のキーワードで検索してください。"
        />

        <!-- Table -->
        <div v-else class="table-container">
          <table class="table">
            <thead>
              <tr>
                <th>名前</th>
                <th>当選数</th>
                <th>DLリンク</th>
                <th>作成日</th>
                <th class="text-right w-px whitespace-nowrap">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="target in filteredTargets"
                :key="target.id"
                :class="{ 'opacity-50 bg-gray-50 dark:bg-slate-800/50': target.is_archived }"
              >
                <td class="max-w-xs">
                  <template v-if="target.is_archived">
                    <div class="flex flex-wrap items-center gap-1.5">
                      <span class="text-gray-400 dark:text-slate-500 line-through truncate" :title="target.archived_name ?? target.name">
                        {{ target.archived_name ?? target.name }}
                      </span>
                      <Badge variant="gray" size="sm">アーカイブ</Badge>
                    </div>
                    <div v-if="target.archived_at" class="text-xs text-gray-400 dark:text-slate-500 mt-0.5">
                      {{ formatDate(target.archived_at) }}
                    </div>
                  </template>
                  <template v-else>
                    <span class="block truncate font-medium text-gray-900 dark:text-slate-100" :title="target.name">{{ target.name }}</span>
                  </template>
                </td>
                <td class="whitespace-nowrap">
                  <div class="flex items-center gap-1.5">
                    <Badge variant="primary" size="sm">{{ target.file_count }}ファイル</Badge>
                    <span class="text-gray-400 dark:text-slate-500">/</span>
                    <Badge variant="success" size="sm">{{ target.prize_count }}回</Badge>
                  </div>
                </td>
                <td class="whitespace-nowrap">
                  <template v-if="!target.is_archived">
                    <button
                      @click="copyDLLink(target)"
                      class="text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300 mr-2 text-sm"
                    >
                      📋 コピー
                    </button>
                    <button
                      @click="confirmRotateToken(target.id)"
                      class="text-gray-500 hover:text-gray-700 dark:text-slate-400 dark:hover:text-slate-300 text-sm"
                      title="リンクをローテーション"
                    >
                      🔄
                    </button>
                  </template>
                  <span v-else class="text-gray-400 dark:text-slate-500">無効</span>
                </td>
                <td class="whitespace-nowrap text-gray-500 dark:text-slate-400">
                  {{ formatDate(target.created_at) }}
                </td>
                <td class="whitespace-nowrap text-right">
                  <template v-if="!target.is_archived">
                    <button
                      @click="openEditModal(target)"
                      class="text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300 text-sm mr-3"
                    >
                      編集
                    </button>
                    <router-link
                      :to="`/projects/${projectId}/admin/targets/${target.id}/files`"
                      class="text-green-600 hover:text-green-900 dark:text-green-400 dark:hover:text-green-300 text-sm mr-3"
                    >
                      管理
                    </router-link>
                    <button
                      @click="confirmArchive(target)"
                      class="text-orange-600 hover:text-orange-900 dark:text-amber-400 dark:hover:text-amber-300 text-sm"
                    >
                      アーカイブ
                    </button>
                  </template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Add Modal -->
    <Modal v-model:show="showAddModal" title="対象者を追加" size="sm">
      <form @submit.prevent="createTarget">
        <div class="form-group">
          <label class="form-label">名前</label>
          <input
            v-model="newTargetName"
            type="text"
            class="input"
            placeholder="視聴者名"
            required
          />
        </div>
        <div class="flex justify-end gap-2 pt-4">
          <button type="button" @click="showAddModal = false" class="btn btn-secondary">
            キャンセル
          </button>
          <button type="submit" :disabled="creating" class="btn btn-primary">
            {{ creating ? '追加中...' : '追加' }}
          </button>
        </div>
      </form>
    </Modal>

    <!-- Edit Modal -->
    <Modal v-model:show="showEditModal" title="対象者名を変更" size="sm">
      <form @submit.prevent="updateTargetName">
        <div class="form-group">
          <label class="form-label">名前</label>
          <input
            v-model="editingTargetName"
            type="text"
            class="input"
            required
          />
        </div>
        <div class="flex justify-end gap-2 pt-4">
          <button type="button" @click="showEditModal = false" class="btn btn-secondary">
            キャンセル
          </button>
          <button type="submit" :disabled="updating" class="btn btn-primary">
            {{ updating ? '更新中...' : '更新' }}
          </button>
        </div>
      </form>
    </Modal>

    <!-- File Selection Modal -->
    <Modal v-model:show="showFileModal" title="" size="lg">
      <div class="max-h-[60vh] overflow-hidden flex flex-col">
        <h3 class="text-lg font-semibold text-gray-900 dark:text-slate-100 mb-4">
          「{{ fileModalTarget?.name }}」にファイルを追加
          <span class="text-sm font-normal text-gray-500 dark:text-slate-400">（共通グループとして表示）</span>
        </h3>

        <!-- File list -->
        <div class="flex-1 overflow-y-auto mb-4 custom-scrollbar">
          <div v-if="loadingFiles" class="py-8 text-center">
            <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-primary-600 mx-auto"></div>
          </div>
          <EmptyState
            v-else-if="availableFiles.length === 0"
            icon="📁"
            title="追加可能なファイルがありません"
          />
          <div v-else class="space-y-2">
            <label
              v-for="file in availableFiles"
              :key="file.id"
              class="flex items-center p-3 border rounded-lg cursor-pointer transition-colors"
              :class="[
                selectedFileIds.has(file.id)
                  ? 'bg-primary-50 border-primary-300 dark:bg-primary-900/20 dark:border-primary-700'
                  : 'border-gray-200 hover:bg-gray-50 dark:border-slate-700 dark:hover:bg-slate-700/50'
              ]"
            >
              <input
                type="checkbox"
                :checked="selectedFileIds.has(file.id)"
                @change="toggleFileSelection(file.id)"
                class="mr-3 rounded border-gray-300 dark:border-slate-600 text-primary-600 focus:ring-primary-500"
              />
              <span class="text-2xl mr-3">{{ getFileIcon(file.mime_type) }}</span>
              <div class="flex-1 min-w-0">
                <p class="font-medium text-gray-900 dark:text-slate-100 truncate">{{ file.original_name }}</p>
                <p class="text-xs text-gray-500 dark:text-slate-400">{{ formatFileSize(file.file_size) }} · {{ formatDate(file.created_at) }}</p>
              </div>
            </label>
          </div>
        </div>

        <!-- Selected count & actions -->
        <div class="border-t border-gray-200 dark:border-slate-700 pt-4">
          <p class="text-sm text-gray-500 dark:text-slate-400 mb-4">
            {{ selectedFileIds.size }}個のファイルを選択中
          </p>
          <div class="flex justify-end gap-2">
            <button type="button" @click="showFileModal = false" class="btn btn-secondary">
              キャンセル
            </button>
            <button
              @click="addSelectedFiles"
              :disabled="selectedFileIds.size === 0 || addingFiles"
              class="btn btn-primary"
            >
              {{ addingFiles ? '追加中...' : `追加 (${selectedFileIds.size})` }}
            </button>
          </div>
        </div>
      </div>
    </Modal>

    <!-- Archive Confirmation -->
    <ConfirmDialog
      :show="showArchiveConfirm"
      title="対象者をアーカイブ"
      :message="`「${archiveTargetRef?.name ?? ''}」をアーカイブしますか？DLリンクは即座に無効化され、同じ名前は再利用可能になります。履歴は残ります。`"
      confirm-label="アーカイブする"
      variant="warning"
      @confirm="handleArchive"
      @cancel="showArchiveConfirm = false; archiveTargetRef = null"
    />

    <!-- Rotate Token Confirmation -->
    <ConfirmDialog
      :show="showRotateConfirm"
      title="DLリンクをローテーション"
      message="DLリンクをローテーションしますか？以前のリンクは無効になります。"
      confirm-label="ローテーションする"
      variant="warning"
      @confirm="handleRotateToken"
      @cancel="showRotateConfirm = false; rotateTargetId = null"
    />
  </div>
</template>
