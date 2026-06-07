<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { gachaApi } from '@/api'
import { useToast } from '@/composables/useToast'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import Modal from '@/components/common/Modal.vue'
import TagBadge from '@/components/common/TagBadge.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import ConfirmDialog from '@/components/common/ConfirmDialog.vue'
import Badge from '@/components/common/Badge.vue'
import type { PrizeTag } from '@/types'

const toast = useToast()
const route = useRoute()
const projectId = Number(route.params.projectId)

const tags = ref<PrizeTag[]>([])
const isLoading = ref(true)
const loadError = ref('')

// Create/Edit
const showModal = ref(false)
const editingTag = ref<PrizeTag | null>(null)
const tagName = ref('')
const tagColor = ref('#3B82F6')
const tagSortOrder = ref(0)
const tagProbability = ref<number | null>(null)
const isSaving = ref(false)

const isInitializing = ref(false)

// Delete confirm
const showDeleteConfirm = ref(false)
const tagToDelete = ref<PrizeTag | null>(null)

const presetColors = [
  '#9CA3AF', '#3B82F6', '#A855F7', '#F59E0B', '#EF4444', '#EC4899',
  '#10B981', '#06B6D4', '#6366F1', '#F97316',
]

async function loadTags() {
  isLoading.value = true
  loadError.value = ''
  try {
    tags.value = await gachaApi.listTags(projectId)
  } catch (e: any) {
    loadError.value = e.response?.data?.detail || 'タグの読み込みに失敗しました'
  } finally {
    isLoading.value = false
  }
}

function openCreateModal() {
  editingTag.value = null
  tagName.value = ''
  tagColor.value = '#3B82F6'
  tagSortOrder.value = tags.value.length
  tagProbability.value = null
  showModal.value = true
}

function openEditModal(tag: PrizeTag) {
  editingTag.value = tag
  tagName.value = tag.name
  tagColor.value = tag.color
  tagSortOrder.value = tag.sort_order
  tagProbability.value = tag.probability
  showModal.value = true
}

async function handleSave() {
  if (!tagName.value.trim()) return

  isSaving.value = true
  try {
    if (editingTag.value) {
      const updated = await gachaApi.updateTag(projectId, editingTag.value.id, {
        name: tagName.value.trim(),
        color: tagColor.value,
        sort_order: tagSortOrder.value,
        probability: tagProbability.value,
      })
      const idx = tags.value.findIndex(t => t.id === updated.id)
      if (idx !== -1) tags.value[idx] = updated
      toast.success('タグを更新しました')
    } else {
      const created = await gachaApi.createTag(projectId, {
        name: tagName.value.trim(),
        color: tagColor.value,
        sort_order: tagSortOrder.value,
        probability: tagProbability.value,
      })
      tags.value.push(created)
      toast.success('タグを作成しました')
    }
    showModal.value = false
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'タグの保存に失敗しました')
  } finally {
    isSaving.value = false
  }
}

function confirmDelete(tag: PrizeTag) {
  tagToDelete.value = tag
  showDeleteConfirm.value = true
}

async function handleDelete() {
  if (!tagToDelete.value) return
  try {
    await gachaApi.deleteTag(projectId, tagToDelete.value.id)
    tags.value = tags.value.filter(t => t.id !== tagToDelete.value!.id)
    toast.success('タグを削除しました')
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'タグの削除に失敗しました')
  } finally {
    showDeleteConfirm.value = false
    tagToDelete.value = null
  }
}

async function handleInitDefaults() {
  if (tags.value.length > 0 && !confirm('デフォルトタグ (N/R/SR/SSR/UR/LR) を追加しますか？')) return

  isInitializing.value = true
  try {
    const newTags = await gachaApi.initDefaultTags(projectId)
    tags.value = newTags
    toast.success('デフォルトタグを追加しました')
  } catch (e: any) {
    toast.error(e.response?.data?.detail || 'デフォルトタグの追加に失敗しました')
  } finally {
    isInitializing.value = false
  }
}

onMounted(() => {
  loadTags()
})
</script>

<template>
  <div>
    <div class="page-header">
      <h1 class="page-title">タグ管理</h1>
      <div class="flex items-center gap-2">
        <button @click="handleInitDefaults" :disabled="isInitializing" class="btn btn-secondary btn-sm">
          {{ isInitializing ? '追加中...' : 'デフォルトタグを追加' }}
        </button>
        <button @click="openCreateModal" class="btn btn-primary">
          + タグを作成
        </button>
      </div>
    </div>

    <LoadingSpinner v-if="isLoading" size="lg" />
    <ErrorMessage v-else-if="loadError" :message="loadError" :on-retry="loadTags" />

    <div v-else>
      <EmptyState
        v-if="tags.length === 0"
        icon="🏷️"
        title="タグがありません"
        description="タグは景品のレア度などを分類するためのラベルです。"
        action-label="デフォルトタグ (N/R/SR/SSR/UR/LR) を作成"
        @action="handleInitDefaults"
      />

      <div v-else class="card">
        <div class="table-container">
          <table class="table">
            <thead>
              <tr>
                <th>順序</th>
                <th>タグ名</th>
                <th>カラー</th>
                <th>プレビュー</th>
                <th class="text-right">確率(%)</th>
                <th class="text-right w-32">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="tag in tags" :key="tag.id">
                <td>
                  <Badge variant="gray" size="sm">{{ tag.sort_order }}</Badge>
                </td>
                <td class="font-medium text-slate-900 dark:text-slate-100">{{ tag.name }}</td>
                <td>
                  <div class="flex items-center gap-2">
                    <span class="w-4 h-4 rounded border border-slate-200 dark:border-slate-600" :style="{ backgroundColor: tag.color }"></span>
                    <span class="text-slate-500 dark:text-slate-400 text-xs font-mono">{{ tag.color }}</span>
                  </div>
                </td>
                <td>
                  <TagBadge :name="tag.name" :color="tag.color" />
                </td>
                <td class="text-right">
                  <Badge v-if="tag.probability != null" variant="primary">{{ tag.probability }}%</Badge>
                  <span v-else class="text-slate-300 dark:text-slate-600">-</span>
                </td>
                <td class="text-right">
                  <button @click="openEditModal(tag)" class="text-indigo-600 hover:text-indigo-800 dark:text-indigo-400 dark:hover:text-indigo-300 text-sm mr-3">
                    編集
                  </button>
                  <button @click="confirmDelete(tag)" class="text-red-600 hover:text-red-800 dark:text-red-400 dark:hover:text-red-300 text-sm">
                    削除
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Create/Edit Modal -->
    <Modal v-model:show="showModal" :title="editingTag ? 'タグを編集' : 'タグを作成'" size="sm">
      <div class="space-y-4">
        <div class="form-group">
          <label class="form-label">タグ名</label>
          <input v-model="tagName" type="text" class="input w-full" placeholder="例: SSR" />
        </div>
        <div class="form-group">
          <label class="form-label">カラー</label>
          <div class="mt-2 flex flex-wrap gap-2">
            <button
              v-for="color in presetColors"
              :key="color"
              @click="tagColor = color"
              class="w-8 h-8 rounded-full border-2 transition-all"
              :class="tagColor === color ? 'border-slate-800 dark:border-slate-200 scale-110' : 'border-transparent'"
              :style="{ backgroundColor: color }"
            />
          </div>
          <div class="mt-2 flex items-center gap-2">
            <input v-model="tagColor" type="color" class="w-8 h-8 rounded cursor-pointer" />
            <input v-model="tagColor" type="text" class="input w-28 text-sm" />
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">確率 (%) <span class="text-slate-400 dark:text-slate-500 font-normal">オプション</span></label>
          <input v-model.number="tagProbability" type="number" min="0" max="100" step="0.01" class="input w-32" placeholder="例: 20" />
          <p class="form-hint mt-1">固定確率モード時に使用。このタグ全体の当選確率(%)&thinsp;を設定します</p>
        </div>
        <div class="form-group">
          <label class="form-label">表示順序</label>
          <input v-model.number="tagSortOrder" type="number" min="0" class="input w-24" />
        </div>
        <div class="bg-slate-50 dark:bg-slate-700/50 rounded-lg p-3">
          <span class="text-xs text-slate-500 dark:text-slate-400 mr-2">プレビュー:</span>
          <TagBadge :name="tagName || 'タグ名'" :color="tagColor" />
        </div>
        <div class="flex justify-end gap-2">
          <button @click="showModal = false" class="btn btn-secondary">キャンセル</button>
          <button @click="handleSave" :disabled="isSaving || !tagName.trim()" class="btn btn-primary">
            {{ isSaving ? '保存中...' : (editingTag ? '更新' : '作成') }}
          </button>
        </div>
      </div>
    </Modal>

    <!-- Delete Confirmation -->
    <ConfirmDialog
      :show="showDeleteConfirm"
      title="タグを削除"
      :message="`タグ「${tagToDelete?.name ?? ''}」を削除しますか？景品からこのタグが外れます。`"
      confirm-label="削除する"
      variant="danger"
      @confirm="handleDelete"
      @cancel="showDeleteConfirm = false; tagToDelete = null"
    />
  </div>
</template>
