<script setup lang="ts">
import { computed, nextTick, onActivated, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { filesApi } from '@/api'
import { useToast } from '@/composables/useToast'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import Modal from '@/components/common/Modal.vue'
import StatCard from '@/components/common/StatCard.vue'
import Badge from '@/components/common/Badge.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import Pagination from '@/components/common/Pagination.vue'
import type { File as FileType, FileListSummary, FileListParams } from '@/types'

const route = useRoute()
const toast = useToast()
const projectId = Number(route.params.projectId)

const files = ref<FileType[]>([])
const summary = ref<FileListSummary | null>(null)
const isLoading = ref(true)
const error = ref('')
const uploadError = ref('')
const textEntryError = ref('')
const isUploading = ref(false)
const isAddingText = ref(false)
const showUploadModal = ref(false)
const showTextModal = ref(false)
const selectedFiles = ref<FileList | null>(null)
const deletingId = ref<number | null>(null)
const savingStockId = ref<number | null>(null)
const uploadStockInput = ref('')
const uploadProgress = ref<{ index: number; count: number; name: string; loaded: number; total: number } | null>(null)
let uploadAbort: AbortController | null = null
const stockInputs = ref<Record<number, string>>({})

const searchQuery = ref('')
const fileTypeFilter = ref<'file' | 'text' | ''>('')
const stockStatusFilter = ref<'all' | 'unlimited' | 'finite' | 'out_of_stock'>('all')
const sortBy = ref<'created_at' | 'original_name' | 'file_size' | 'stock_quantity'>('created_at')
const sortOrder = ref<'asc' | 'desc'>('desc')
const showFilters = ref(true)
const currentPage = ref(1)
const pageSize = ref(50)
const totalResults = ref(0)
const totalPages = ref(0)

// Delete confirmation
const showDeleteConfirm = ref(false)
const fileToDelete = ref<FileType | null>(null)

const textForm = ref({
  label: '',
  content: '',
  stockInput: '',
})

let searchTimer: ReturnType<typeof setTimeout> | null = null

const pageSizeOptions = [25, 50, 100, 200]

const hasAnyFiles = computed(() => (summary.value?.total_files || 0) > 0)
const hasFilterConditions = computed(() =>
  Boolean(searchQuery.value.trim()) || fileTypeFilter.value !== '' || stockStatusFilter.value !== 'all'
)
const activeFilterLabels = computed(() => {
  const labels: string[] = []

  if (searchQuery.value.trim()) {
    labels.push(`検索: ${searchQuery.value.trim()}`)
  }

  if (fileTypeFilter.value === 'file') labels.push('種別: ファイル')
  if (fileTypeFilter.value === 'text') labels.push('種別: テキスト/リンク')

  if (stockStatusFilter.value === 'unlimited') labels.push('在庫: 無限')
  if (stockStatusFilter.value === 'finite') labels.push('在庫: 有限')
  if (stockStatusFilter.value === 'out_of_stock') labels.push('在庫: 在庫切れ')

  return labels
})

function parseStockInput(value: string | number | null | undefined): number | null {
  if (value === null || value === undefined) return null

  if (typeof value === 'number') {
    if (!Number.isInteger(value) || value < 0) {
      throw new Error('在庫は0以上の整数で入力してください')
    }
    return value
  }

  const trimmed = String(value).trim()
  if (!trimmed) return null

  const parsed = Number(trimmed)
  if (!Number.isInteger(parsed) || parsed < 0) {
    throw new Error('在庫は0以上の整数で入力してください')
  }

  return parsed
}

function buildListParams(): FileListParams {
  return {
    search: searchQuery.value.trim() || undefined,
    file_type: fileTypeFilter.value || undefined,
    stock_status: stockStatusFilter.value,
    sort_by: sortBy.value,
    sort_order: sortOrder.value,
    page: currentPage.value,
    page_size: pageSize.value,
  }
}

async function loadFiles() {
  try {
    isLoading.value = true
    error.value = ''

    const response = await filesApi.list(projectId, buildListParams())

    if (response.items.length === 0 && response.total > 0 && currentPage.value > 1) {
      currentPage.value -= 1
      return await loadFiles()
    }

    files.value = response.items
    totalResults.value = response.total
    totalPages.value = response.pages
    summary.value = response.summary
    stockInputs.value = Object.fromEntries(
      response.items.map(file => [file.id, file.stock_quantity === null ? '' : String(file.stock_quantity)])
    )
  } catch (e: any) {
    error.value = e.response?.data?.detail || 'ファイルの読み込みに失敗しました'
  } finally {
    isLoading.value = false
  }
}

// 名前の変更（インライン編集）
const renamingId = ref<number | null>(null)
const renameInput = ref('')
const renameBase = ref('')
const renameError = ref('')
const isRenaming = ref(false)
const renameFieldRef = ref<HTMLInputElement | HTMLInputElement[] | null>(null)

// 実ファイルの拡張子（保存名 filename = UUID + 拡張子 から取る）。text 景品は ''。
function fileExtOf(file: FileType): string {
  if (file.file_type === 'text') return ''
  const name = file.filename || ''
  const dot = name.lastIndexOf('.')
  return dot > 0 ? name.slice(dot) : ''
}

// 編集欄に表示するのは拡張子を除いた部分。名前が拡張子を持たなければそのまま。
function nameStemOf(file: FileType): string {
  const ext = fileExtOf(file)
  const name = file.original_name
  return ext && name.toLowerCase().endsWith(ext.toLowerCase()) ? name.slice(0, -ext.length) : name
}

async function startRename(file: FileType) {
  renamingId.value = file.id
  renameInput.value = nameStemOf(file)
  renameBase.value = renameInput.value
  renameError.value = ''
  await nextTick()
  const el = Array.isArray(renameFieldRef.value) ? renameFieldRef.value[0] : renameFieldRef.value
  el?.focus()
  el?.select()
}

function cancelRename() {
  if (isRenaming.value) return
  renamingId.value = null
  renameError.value = ''
}

async function submitRename(file: FileType) {
  if (isRenaming.value || renamingId.value !== file.id) return
  const name = renameInput.value.trim()
  if (!name) {
    renameError.value = '名称を入力してください'
    return
  }
  if (name === renameBase.value) {
    cancelRename()
    return
  }
  isRenaming.value = true
  renameError.value = ''
  try {
    const updated = await filesApi.rename(projectId, file.id, name)
    const target = files.value.find(f => f.id === file.id)
    if (target) target.original_name = updated.original_name
    renamingId.value = null
    toast.success('名称を変更しました')
  } catch (e: any) {
    const detail = e.response?.data?.detail
    renameError.value = typeof detail === 'string' ? detail : '名称を変更できませんでした。255文字以内で、/ \\ や制御文字を含まない名前にしてください'
  } finally {
    isRenaming.value = false
  }
}

function handleRenameKeydown(e: KeyboardEvent, file: FileType) {
  if (e.isComposing) return
  if (e.key === 'Enter') {
    // Ctrl/Cmd+Enter もここで確定する（全体の確定ショートカットには渡さない）
    e.preventDefault()
    e.stopPropagation()
    submitRename(file)
  } else if (e.key === 'Escape') {
    e.preventDefault()
    e.stopPropagation()
    cancelRename()
  }
}

function handleFileSelect(event: Event) {
  const target = event.target as HTMLInputElement
  selectedFiles.value = target.files
}

async function handleUpload() {
  if (!selectedFiles.value || selectedFiles.value.length === 0) return

  isUploading.value = true
  uploadError.value = ''
  uploadAbort = new AbortController()
  const files = Array.from(selectedFiles.value)

  try {
    const stockQuantity = parseStockInput(uploadStockInput.value)
    for (let i = 0; i < files.length; i++) {
      const file = files[i]
      uploadProgress.value = { index: i + 1, count: files.length, name: file.name, loaded: 0, total: file.size }
      await filesApi.upload(projectId, file, stockQuantity, {
        signal: uploadAbort.signal,
        onProgress: (loaded, total) => {
          uploadProgress.value = { index: i + 1, count: files.length, name: file.name, loaded, total }
        },
      })
    }
    showUploadModal.value = false
    selectedFiles.value = null
    uploadStockInput.value = ''
    await loadFiles()
  } catch (e: any) {
    if (uploadAbort?.signal.aborted) {
      uploadError.value = 'アップロードを中止しました'
    } else {
      uploadError.value = e.response?.data?.detail || e.message || 'アップロードに失敗しました'
    }
    // Files finished before the failure are already registered
    await loadFiles()
  } finally {
    isUploading.value = false
    uploadProgress.value = null
    uploadAbort = null
  }
}

function cancelUpload() {
  if (isUploading.value) {
    uploadAbort?.abort()
  } else {
    showUploadModal.value = false
  }
}

const uploadPercent = computed(() => {
  const p = uploadProgress.value
  if (!p || p.total === 0) return 0
  return Math.min(100, Math.floor((p.loaded / p.total) * 100))
})

async function handleAddTextEntry() {
  if (!textForm.value.label.trim() || !textForm.value.content.trim()) {
    textEntryError.value = 'ラベルとテキスト内容は必須です'
    return
  }

  isAddingText.value = true
  textEntryError.value = ''

  try {
    const stockQuantity = parseStockInput(textForm.value.stockInput)
    await filesApi.createTextEntry(projectId, textForm.value.label, textForm.value.content, stockQuantity)
    showTextModal.value = false
    textForm.value = { label: '', content: '', stockInput: '' }
    await loadFiles()
  } catch (e: any) {
    textEntryError.value = e.response?.data?.detail || e.message || '登録に失敗しました'
  } finally {
    isAddingText.value = false
  }
}

async function handleSaveStock(fileId: number) {
  savingStockId.value = fileId
  error.value = ''

  try {
    const updated = await filesApi.updateStock(projectId, fileId, parseStockInput(stockInputs.value[fileId] || ''))
    const index = files.value.findIndex(file => file.id === fileId)
    if (index !== -1) {
      files.value[index] = updated
      stockInputs.value[fileId] = updated.stock_quantity === null ? '' : String(updated.stock_quantity)
    }
    await loadFiles()
  } catch (e: any) {
    error.value = e.response?.data?.detail || e.message || '在庫更新に失敗しました'
  } finally {
    savingStockId.value = null
  }
}

function confirmDelete(file: FileType) {
  fileToDelete.value = file
  showDeleteConfirm.value = true
}

async function handleDelete() {
  if (!fileToDelete.value) return
  deletingId.value = fileToDelete.value.id

  try {
    await filesApi.delete(projectId, fileToDelete.value.id)
    await loadFiles()
  } catch (e: any) {
    error.value = e.response?.data?.detail || '削除に失敗しました'
  } finally {
    deletingId.value = null
    showDeleteConfirm.value = false
    fileToDelete.value = null
  }
}

function formatFileSize(bytes: number) {
  if (bytes === 0) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function formatDate(dateStr: string) {
  return new Date(dateStr).toLocaleString('ja-JP')
}

function formatStock(stockQuantity: number | null) {
  return stockQuantity === null ? '無限' : `${stockQuantity}`
}

function getStockLabel(stockQuantity: number | null) {
  if (stockQuantity === null) return '無限'
  if (stockQuantity === 0) return '在庫切れ'
  return `残り ${stockQuantity}`
}

function getStockBadgeVariant(stockQuantity: number | null): 'success' | 'danger' | 'warning' {
  if (stockQuantity === null) return 'success'
  if (stockQuantity === 0) return 'danger'
  return 'warning'
}

function isUrl(text: string): boolean {
  return /^https?:\/\//i.test(text.trim())
}

function goToPage(page: number) {
  if (page < 1 || page > totalPages.value || page === currentPage.value) return
  currentPage.value = page
  void loadFiles()
}

function applyImmediateFilters() {
  currentPage.value = 1
  void loadFiles()
}

function handleSearchInput() {
  if (searchTimer) clearTimeout(searchTimer)
  currentPage.value = 1
  searchTimer = setTimeout(() => {
    void loadFiles()
  }, 250)
}

function clearFilters() {
  if (searchTimer) clearTimeout(searchTimer)
  searchQuery.value = ''
  fileTypeFilter.value = ''
  stockStatusFilter.value = 'all'
  sortBy.value = 'created_at'
  sortOrder.value = 'desc'
  pageSize.value = 50
  currentPage.value = 1
  void loadFiles()
}

onMounted(() => {
  void loadFiles()
})

onActivated(() => {
  void loadFiles()
})
</script>

<template>
  <div class="space-y-6">
    <!-- Page Header -->
    <div class="page-header flex-col !items-start gap-4 lg:flex-row lg:items-center">
      <div>
        <h1 class="page-title">ファイル管理</h1>
        <p class="page-subtitle">
          検索・絞り込み・並び替えで件数が増えても管理しやすい一覧です。
        </p>
      </div>
      <div class="flex flex-wrap gap-2">
        <button @click="showTextModal = true" class="btn btn-secondary">
          + テキスト/リンクを登録
        </button>
        <button @click="showUploadModal = true" class="btn btn-primary">
          + ファイルをアップロード
        </button>
      </div>
    </div>

    <!-- Stats Cards -->
    <div class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
      <StatCard
        label="総件数"
        :value="summary?.total_files || 0"
        icon="📁"
        variant="default"
      >
        <template #trend>
          <span class="text-xs text-slate-500 dark:text-slate-400">検索結果 {{ totalResults }} 件</span>
        </template>
      </StatCard>
      <StatCard
        label="種別内訳"
        :value="summary?.uploaded_file_count || 0"
        icon="📄"
        variant="primary"
      >
        <template #trend>
          <span class="text-xs text-slate-500 dark:text-slate-400">実ファイル / {{ summary?.text_entry_count || 0 }} テキスト</span>
        </template>
      </StatCard>
      <StatCard
        label="総容量"
        :value="formatFileSize(summary?.total_bytes || 0)"
        icon="💾"
        variant="accent"
      >
        <template #trend>
          <span class="text-xs text-slate-500 dark:text-slate-400">テキスト景品は容量対象外</span>
        </template>
      </StatCard>
      <StatCard
        label="在庫切れ"
        :value="summary?.out_of_stock_count || 0"
        icon="📦"
        :variant="(summary?.out_of_stock_count || 0) > 0 ? 'danger' : 'success'"
      >
        <template #trend>
          <span class="text-xs text-slate-500 dark:text-slate-400">無限 {{ summary?.unlimited_stock_count || 0 }} 件</span>
        </template>
      </StatCard>
    </div>

    <!-- Loading / Error -->
    <LoadingSpinner v-if="isLoading && !summary" size="lg" />
    <ErrorMessage v-else-if="error && !summary" :message="error" :on-retry="loadFiles" />

    <template v-else>
      <!-- Main Card -->
      <div class="card">
        <!-- Filter Header -->
        <div class="card-header">
          <div class="flex flex-col gap-4">
            <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <p class="text-sm font-medium text-slate-900 dark:text-slate-100">フィルター</p>
                <p class="mt-1 text-sm text-slate-500 dark:text-slate-400">
                  検索結果 {{ totalResults }} / {{ summary?.total_files || 0 }} 件
                </p>
              </div>
              <div class="flex items-center gap-2">
                <button
                  @click="showFilters = !showFilters"
                  class="btn btn-secondary btn-sm"
                >
                  {{ showFilters ? 'フィルターを閉じる' : 'フィルターを開く' }}
                </button>
                <button
                  v-if="hasFilterConditions"
                  @click="clearFilters"
                  class="btn btn-secondary btn-sm"
                >
                  クリア
                </button>
              </div>
            </div>

            <!-- Active Filter Badges (when filters collapsed) -->
            <div v-if="!showFilters && activeFilterLabels.length > 0" class="flex flex-wrap gap-2">
              <Badge
                v-for="label in activeFilterLabels"
                :key="label"
                variant="gray"
                size="sm"
              >
                {{ label }}
              </Badge>
            </div>

            <!-- Filter Controls -->
            <div v-if="showFilters" class="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-[minmax(0,2fr)_repeat(5,minmax(0,1fr))] xl:items-end">
              <div class="min-w-0 md:col-span-2 xl:col-span-1">
                <label class="form-label text-xs uppercase tracking-wide">
                  キーワード検索
                </label>
                <div class="relative">
                  <input
                    v-model="searchQuery"
                    type="text"
                    class="input w-full pr-10"
                    placeholder="ファイル名・ラベル・テキスト内容"
                    @input="handleSearchInput"
                    @keyup.enter="applyImmediateFilters"
                  />
                  <span class="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 dark:text-slate-500">🔍</span>
                </div>
              </div>

              <div class="min-w-0">
                <label class="form-label text-xs uppercase tracking-wide">種別</label>
                <select v-model="fileTypeFilter" class="input" @change="applyImmediateFilters">
                  <option value="">すべて</option>
                  <option value="file">ファイル</option>
                  <option value="text">テキスト/リンク</option>
                </select>
              </div>

              <div class="min-w-0">
                <label class="form-label text-xs uppercase tracking-wide">在庫</label>
                <select v-model="stockStatusFilter" class="input" @change="applyImmediateFilters">
                  <option value="all">すべて</option>
                  <option value="unlimited">無限</option>
                  <option value="finite">有限</option>
                  <option value="out_of_stock">在庫切れ</option>
                </select>
              </div>

              <div class="min-w-0">
                <label class="form-label text-xs uppercase tracking-wide">並び替え</label>
                <select v-model="sortBy" class="input" @change="applyImmediateFilters">
                  <option value="created_at">登録日</option>
                  <option value="original_name">名前</option>
                  <option value="file_size">サイズ</option>
                  <option value="stock_quantity">在庫</option>
                </select>
              </div>

              <div class="min-w-0">
                <label class="form-label text-xs uppercase tracking-wide">順序</label>
                <select v-model="sortOrder" class="input" @change="applyImmediateFilters">
                  <option value="desc">降順</option>
                  <option value="asc">昇順</option>
                </select>
              </div>

              <div class="min-w-0">
                <label class="form-label text-xs uppercase tracking-wide">表示件数</label>
                <select v-model="pageSize" class="input" @change="applyImmediateFilters">
                  <option v-for="size in pageSizeOptions" :key="size" :value="size">
                    {{ size }}件
                  </option>
                </select>
              </div>
            </div>

            <div v-if="error" class="flex justify-end">
              <span class="text-sm text-red-600 dark:text-red-400">{{ error }}</span>
            </div>
          </div>
        </div>

        <!-- Table Loading -->
        <div v-if="isLoading" class="card-body flex justify-center py-12">
          <LoadingSpinner size="lg" />
        </div>

        <!-- Empty: No files at all -->
        <EmptyState
          v-else-if="!hasAnyFiles"
          icon="📁"
          title="ファイルがありません"
          description="最初のファイルまたはテキスト景品を登録すると一覧に表示されます。"
        >
          <div class="mt-4 flex justify-center gap-4">
            <button @click="showUploadModal = true" class="btn btn-primary btn-sm">
              最初のファイルをアップロード
            </button>
            <button @click="showTextModal = true" class="btn btn-secondary btn-sm">
              テキスト/リンクを登録
            </button>
          </div>
        </EmptyState>

        <!-- Empty: No matching results -->
        <EmptyState
          v-else-if="files.length === 0"
          icon="🔍"
          title="条件に一致するファイルがありません"
          description="検索語やフィルタ条件を変更してください。"
        >
          <button @click="clearFilters" class="btn btn-secondary btn-sm mt-4">
            条件をクリア
          </button>
        </EmptyState>

        <!-- Data Table -->
        <template v-else>
          <div class="table-container !border-0 !rounded-none">
            <table class="table">
              <thead>
                <tr>
                  <th>種別</th>
                  <th>ラベル / ファイル名</th>
                  <th>内容 / サイズ</th>
                  <th>在庫</th>
                  <th>登録日</th>
                  <th class="text-right">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="file in files" :key="file.id" class="align-top">
                  <!-- Type Badge -->
                  <td>
                    <Badge :variant="file.file_type === 'text' ? 'primary' : 'gray'" dot>
                      {{ file.file_type === 'text' ? 'テキスト' : 'ファイル' }}
                    </Badge>
                  </td>
                  <!-- Name -->
                  <td>
                    <div class="max-w-xs">
                      <div v-if="renamingId === file.id">
                        <div class="flex items-center gap-1">
                          <input
                            ref="renameFieldRef"
                            v-model="renameInput"
                            type="text"
                            maxlength="255"
                            class="input w-full !px-3 !py-1.5 text-sm"
                            :disabled="isRenaming"
                            :aria-label="fileExtOf(file) ? '名称（拡張子を除く）' : '名称'"
                            @keydown="handleRenameKeydown($event, file)"
                            @blur="cancelRename"
                          />
                          <span
                            v-if="fileExtOf(file)"
                            class="shrink-0 text-sm font-medium text-slate-400 dark:text-slate-500"
                            :title="`拡張子 ${fileExtOf(file)} は自動で付きます`"
                          >{{ fileExtOf(file) }}</span>
                        </div>
                        <p v-if="renameError" class="mt-1 text-xs text-red-600 dark:text-red-400">{{ renameError }}</p>
                        <p v-else class="mt-1 text-xs text-slate-400 dark:text-slate-500">Enter で保存 / Esc でキャンセル</p>
                      </div>
                      <p v-else class="flex items-center gap-1.5 font-medium text-slate-900 dark:text-slate-100">
                        <span class="truncate" :title="file.original_name">{{ file.original_name }}</span>
                        <button
                          type="button"
                          class="shrink-0 text-xs font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300"
                          :aria-label="`「${file.original_name}」の名称を変更`"
                          @click="startRename(file)"
                        >
                          編集
                        </button>
                      </p>
                      <p v-if="file.mime_type" class="mt-1 text-xs text-slate-400 dark:text-slate-500">
                        {{ file.mime_type }}
                      </p>
                    </div>
                  </td>
                  <!-- Content / Size -->
                  <td>
                    <template v-if="file.file_type === 'text'">
                      <a
                        v-if="isUrl(file.text_content || '')"
                        :href="file.text_content || ''"
                        target="_blank"
                        rel="noopener noreferrer"
                        class="block max-w-sm truncate text-indigo-600 hover:underline dark:text-indigo-400 dark:hover:text-indigo-300"
                        :title="file.text_content || ''"
                      >
                        {{ file.text_content }}
                      </a>
                      <p v-else class="max-w-sm truncate text-slate-700 dark:text-slate-300" :title="file.text_content || ''">
                        {{ file.text_content || '-' }}
                      </p>
                    </template>
                    <template v-else>
                      <span class="font-medium text-slate-700 dark:text-slate-300">{{ formatFileSize(file.file_size) }}</span>
                    </template>
                  </td>
                  <!-- Stock -->
                  <td>
                    <div class="max-w-[220px]">
                      <Badge :variant="getStockBadgeVariant(file.stock_quantity)" dot>
                        {{ getStockLabel(file.stock_quantity) }}
                      </Badge>
                      <div class="mt-3 flex items-center gap-2">
                        <input
                          v-model="stockInputs[file.id]"
                          type="number"
                          min="0"
                          class="input w-24 !px-3 !py-1.5 text-sm"
                          :placeholder="formatStock(file.stock_quantity)"
                        />
                        <button
                          @click="handleSaveStock(file.id)"
                          :disabled="savingStockId === file.id"
                          class="text-sm font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300 disabled:opacity-50"
                        >
                          {{ savingStockId === file.id ? '更新中...' : '更新' }}
                        </button>
                      </div>
                      <p class="form-hint mt-1">空欄で無限</p>
                    </div>
                  </td>
                  <!-- Date -->
                  <td class="whitespace-nowrap text-slate-500 dark:text-slate-400">
                    {{ formatDate(file.created_at) }}
                  </td>
                  <!-- Actions -->
                  <td class="text-right">
                    <button
                      @click="confirmDelete(file)"
                      :disabled="deletingId === file.id"
                      class="text-sm font-medium text-red-600 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300 disabled:opacity-50"
                    >
                      {{ deletingId === file.id ? '削除中...' : '削除' }}
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Pagination -->
          <div class="border-t border-slate-200 dark:border-slate-700 px-4 py-3">
            <Pagination
              :current-page="currentPage"
              :total-pages="totalPages"
              :total-items="totalResults"
              :page-size="pageSize"
              @page-change="goToPage"
            />
          </div>
        </template>
      </div>
    </template>

    <!-- Upload Modal -->
    <Modal v-model:show="showUploadModal" title="ファイルをアップロード" size="md">
      <ErrorMessage v-if="uploadError" :message="uploadError" />

      <div class="space-y-4">
        <div class="form-group">
          <label class="form-label">ファイルを選択</label>
          <input
            type="file"
            multiple
            class="w-full text-sm text-slate-700 dark:text-slate-300 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-sm file:font-medium file:bg-indigo-50 file:text-indigo-700 dark:file:bg-indigo-900/30 dark:file:text-indigo-300 hover:file:bg-indigo-100 dark:hover:file:bg-indigo-900/50 file:cursor-pointer"
            @change="handleFileSelect"
          />
        </div>
        <div class="form-group">
          <label class="form-label">在庫</label>
          <input
            v-model="uploadStockInput"
            type="number"
            min="0"
            class="input w-full"
            placeholder="空欄で無限"
          />
          <p class="form-hint mt-1">空欄にすると無限在庫になります</p>
        </div>

        <div v-if="uploadProgress" class="space-y-1.5" data-testid="upload-progress">
          <div class="flex items-baseline justify-between gap-3 text-sm">
            <span class="min-w-0 truncate font-medium text-slate-700 dark:text-slate-200" :title="uploadProgress.name">
              {{ uploadProgress.name }}
            </span>
            <span class="shrink-0 tabular-nums text-slate-500 dark:text-slate-400">
              <template v-if="uploadProgress.count > 1">{{ uploadProgress.index }}/{{ uploadProgress.count }} · </template>{{ uploadPercent }}%
            </span>
          </div>
          <div class="h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
            <div
              class="h-full rounded-full bg-indigo-500 transition-[width] duration-300"
              :style="{ width: `${uploadPercent}%` }"
            />
          </div>
          <p class="text-xs tabular-nums text-slate-500 dark:text-slate-400">
            {{ formatFileSize(uploadProgress.loaded) }} / {{ formatFileSize(uploadProgress.total) }}
          </p>
        </div>

        <div class="flex justify-end gap-2">
          <button @click="cancelUpload" class="btn btn-secondary">
            {{ isUploading ? '中止' : 'キャンセル' }}
          </button>
          <button
            @click="handleUpload"
            :disabled="isUploading || !selectedFiles?.length"
            class="btn btn-primary"
          >
            {{ isUploading ? 'アップロード中...' : 'アップロード' }}
          </button>
        </div>
      </div>
    </Modal>

    <!-- Text Entry Modal -->
    <Modal v-model:show="showTextModal" title="テキスト/リンクを景品として登録" size="md">
      <p class="mb-4 text-sm text-slate-500 dark:text-slate-400">
        外部サービスのDLリンクなどを景品として登録できます。アップロード容量にはカウントされません。
      </p>
      <ErrorMessage v-if="textEntryError" :message="textEntryError" />

      <div class="space-y-4">
        <div class="form-group">
          <label class="form-label">
            ラベル（景品名） <span class="text-red-500">*</span>
          </label>
          <input
            v-model="textForm.label"
            type="text"
            class="input w-full"
            placeholder="例: Google Drive ファイル"
          />
        </div>
        <div class="form-group">
          <label class="form-label">
            テキスト内容（DLリンクなど） <span class="text-red-500">*</span>
          </label>
          <textarea
            v-model="textForm.content"
            rows="3"
            class="input w-full resize-y min-h-[80px]"
            placeholder="https://drive.google.com/..."
          />
          <p class="form-hint mt-1">URLを入力するとDLページでクリック可能なリンクになります</p>
        </div>
        <div class="form-group">
          <label class="form-label">在庫</label>
          <input
            v-model="textForm.stockInput"
            type="number"
            min="0"
            class="input w-full"
            placeholder="空欄で無限"
          />
        </div>

        <div class="flex justify-end gap-2">
          <button @click="showTextModal = false" class="btn btn-secondary">
            キャンセル
          </button>
          <button
            @click="handleAddTextEntry"
            :disabled="isAddingText"
            class="btn btn-primary"
          >
            {{ isAddingText ? '登録中...' : '登録' }}
          </button>
        </div>
      </div>
    </Modal>

    <!-- Delete Confirmation -->
    <ConfirmDialog
      :show="showDeleteConfirm"
      title="ファイルを削除"
      :message="`「${fileToDelete?.original_name ?? ''}」を削除しますか？この操作は取り消せません。`"
      confirm-label="削除する"
      variant="danger"
      @confirm="handleDelete"
      @cancel="showDeleteConfirm = false; fileToDelete = null"
    />
  </div>
</template>
