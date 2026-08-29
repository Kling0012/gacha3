<script setup lang="ts">
import { ref, computed, onMounted, onActivated } from 'vue'
import { useRoute } from 'vue-router'
import { gachaApi, filesApi } from '@/api'
import { useToast } from '@/composables/useToast'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import Modal from '@/components/common/Modal.vue'
import type { GachaSet, File as FileType, PrizeTag } from '@/types'

const toast = useToast()

const route = useRoute()
const projectId = Number(route.params.projectId)

const gachaSets = ref<GachaSet[]>([])
const files = ref<FileType[]>([])
const tags = ref<PrizeTag[]>([])
const isLoading = ref(true)
const loadError = ref('')
const actionError = ref('')

// Create Set Modal
const showCreateSetModal = ref(false)
const newSetName = ref('')
const newSetDescription = ref('')
const newSetDrawMode = ref<'exhaustible_set' | 'exhaustible_target' | 'repeatable'>('repeatable')
const newSetProbabilityMode = ref<'weight' | 'fixed'>('weight')
const newSetPityEnabled = ref(false)
const newSetPityCount = ref<number | null>(null)
const isCreatingSet = ref(false)

// Edit Set Modal
const showEditModal = ref(false)
const editingSet = ref<GachaSet | null>(null)
const editSetName = ref('')
const editSetDescription = ref('')
const editSetProbabilityMode = ref<'weight' | 'fixed'>('weight')
const editSetPityEnabled = ref(false)
const editSetPityCount = ref<number | null>(null)
const isUpdatingSet = ref(false)

// Copy Set Modal
const showCopyModal = ref(false)
const copyingSet = ref<GachaSet | null>(null)
const copySetName = ref('')
const copySetDrawMode = ref<'exhaustible_set' | 'exhaustible_target' | 'repeatable'>('repeatable')
const isCopying = ref(false)

// Add Prize Modal
const showAddPrizeModal = ref(false)
const selectedSet = ref<GachaSet | null>(null)
const newPrize = ref({
  name: '',
  description: '',
  weight: 1,
  file_id: null as number | null,
  is_lose: false,
  lose_message: '',
  tag_id: null as number | null,
})
const isAddingPrize = ref(false)

const canAddPrize = computed(() => {
  // はずれ景品は名前だけで登録可。非はずれはファイル必須
  // （名前のみの景品は受け取りページに表示されないため登録させない）
  if (newPrize.value.is_lose) return true
  return Boolean(newPrize.value.file_id)
})

// Sort toggles
const setSortMode = ref<'default' | 'newest'>('default')
const prizeSortMode = ref<Record<number, 'default' | 'name'>>({})

// Sorted gacha sets
const sortedGachaSets = computed(() => {
  if (setSortMode.value === 'newest') {
    return [...gachaSets.value].sort((a, b) =>
      new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    )
  }
  return gachaSets.value
})

// Helper: get sorted prizes for a set
function getSortedPrizes(set: GachaSet) {
  const prizes = set.prizes
  if (!prizes) return prizes
  if (prizeSortMode.value[set.id] === 'name') {
    return [...prizes].sort((a, b) => a.name.localeCompare(b.name, 'ja'))
  }
  return prizes
}

// Activate
const isActivating = ref(false)

async function loadData() {
  try {
    isLoading.value = true
    loadError.value = ''
    const [setsRes, filesRes] = await Promise.all([
      gachaApi.listSets(projectId),
      filesApi.listAll(projectId),
    ])
    gachaSets.value = setsRes.items
    files.value = filesRes
    // Load tags separately (non-blocking)
    gachaApi.listTags(projectId).then(t => { tags.value = t }).catch(() => {})
    // Validate fixed probability sets (non-blocking)
    setsRes.items.forEach(set => {
      if (set.probability_mode === 'fixed' && set.prizes && set.prizes.length > 0) {
        gachaApi.validateProbability(projectId, set.id)
          .then(v => {
            const idx = gachaSets.value.findIndex(s => s.id === set.id)
            if (idx !== -1) gachaSets.value[idx].probability_validation = v
          })
          .catch(() => {})
      }
    })
  } catch (e: any) {
    loadError.value = e.response?.data?.detail || 'データの読み込みに失敗しました'
  } finally {
    isLoading.value = false
  }
}

async function refreshSetValidation(setIndex: number) {
  const set = gachaSets.value[setIndex]
  if (set.probability_mode !== 'fixed') return
  if (!set.prizes || set.prizes.length === 0) {
    gachaSets.value[setIndex].probability_validation = null
    return
  }
  try {
    const v = await gachaApi.validateProbability(projectId, set.id)
    gachaSets.value[setIndex].probability_validation = v
  } catch {
    gachaSets.value[setIndex].probability_validation = null
  }
}

async function handleCreateSet() {
  if (!newSetName.value.trim()) return

  isCreatingSet.value = true
  actionError.value = ''
  try {
    const newSet = await gachaApi.createSet(projectId, {
      name: newSetName.value.trim(),
      description: newSetDescription.value.trim() || undefined,
      draw_mode: newSetDrawMode.value,
      probability_mode: newSetProbabilityMode.value,
      pity_enabled: newSetPityEnabled.value,
      pity_count: newSetPityEnabled.value ? newSetPityCount.value : null,
    })
    gachaSets.value.push(newSet)
    showCreateSetModal.value = false
    newSetName.value = ''
    newSetDescription.value = ''
    newSetDrawMode.value = 'repeatable'
    newSetProbabilityMode.value = 'weight'
    newSetPityEnabled.value = false
    newSetPityCount.value = null
  } catch (e: any) {
    actionError.value = e.response?.data?.detail || 'ガチャセットの作成に失敗しました'
  } finally {
    isCreatingSet.value = false
  }
}

function openEditModal(set: GachaSet) {
  // Only allow edit if no rolls
  if (set.roll_count && set.roll_count > 0) {
    toast.warning('既にガチャが実行されているため編集できません')
    return
  }
  editingSet.value = set
  editSetName.value = set.name
  editSetDescription.value = set.description || ''
  editSetProbabilityMode.value = set.probability_mode || 'weight'
  editSetPityEnabled.value = set.pity_enabled || false
  editSetPityCount.value = set.pity_count || null
  showEditModal.value = true
}

async function handleEditSet() {
  if (!editingSet.value || !editSetName.value.trim()) return

  isUpdatingSet.value = true
  actionError.value = ''
  try {
    const updated = await gachaApi.updateSet(projectId, editingSet.value.id, {
      name: editSetName.value.trim(),
      description: editSetDescription.value.trim() || undefined,
      probability_mode: editSetProbabilityMode.value,
      pity_enabled: editSetPityEnabled.value,
      pity_count: editSetPityEnabled.value ? editSetPityCount.value : null,
    })
    const index = gachaSets.value.findIndex(s => s.id === updated.id)
    if (index !== -1) {
      gachaSets.value[index] = updated
    }
    showEditModal.value = false
  } catch (e: any) {
    actionError.value = e.response?.data?.detail || 'ガチャセットの更新に失敗しました'
  } finally {
    isUpdatingSet.value = false
  }
}

function openCopyModal(set: GachaSet) {
  copyingSet.value = set
  copySetName.value = `${set.name} (コピー)`
  if (set.draw_mode === 'repeatable') {
    copySetDrawMode.value = 'repeatable'
  } else if (set.draw_mode === 'exhaustible_target') {
    copySetDrawMode.value = 'exhaustible_target'
  } else {
    copySetDrawMode.value = 'exhaustible_set'
  }
  showCopyModal.value = true
}

async function handleCopySet() {
  if (!copyingSet.value || !copySetName.value.trim()) return

  isCopying.value = true
  actionError.value = ''
  try {
    const newSet = await gachaApi.copySet(projectId, copyingSet.value.id, {
      name: copySetName.value.trim(),
      draw_mode: copySetDrawMode.value,
    })
    gachaSets.value.push(newSet)
    showCopyModal.value = false
  } catch (e: any) {
    actionError.value = e.response?.data?.detail || 'ガチャセットのコピーに失敗しました'
  } finally {
    isCopying.value = false
  }
}

function openAddPrizeModal(set: GachaSet) {
  selectedSet.value = set
  newPrize.value = {
    name: '',
    description: '',
    weight: 1,
    file_id: null,
    is_lose: false,
    lose_message: '',
    tag_id: null,
  }
  showAddPrizeModal.value = true
}

async function handleAddPrize() {
  if (!selectedSet.value || !canAddPrize.value) return

  isAddingPrize.value = true
  actionError.value = ''
  try {
    const normalizedName = newPrize.value.name.trim()

    const prize = await gachaApi.addPrize(projectId, selectedSet.value.id, {
      name: normalizedName || undefined,
      description: newPrize.value.description.trim() || undefined,
      weight: newPrize.value.weight,
      file_id: newPrize.value.is_lose ? undefined : (newPrize.value.file_id ?? undefined),
      is_lose: newPrize.value.is_lose,
      lose_message: newPrize.value.is_lose ? newPrize.value.lose_message : undefined,
      tag_id: newPrize.value.is_lose ? undefined : (newPrize.value.tag_id ?? undefined),
    })

    const setIndex = gachaSets.value.findIndex(s => s.id === selectedSet.value!.id)
    if (setIndex !== -1) {
      // 固定確率モードの場合はセットを再取得して全景品の確率を更新
      if (gachaSets.value[setIndex].probability_mode === 'fixed') {
        const refreshed = await gachaApi.getSet(projectId, selectedSet.value!.id)
        gachaSets.value[setIndex] = refreshed
        await refreshSetValidation(setIndex)
      } else {
        if (!gachaSets.value[setIndex].prizes) {
          gachaSets.value[setIndex].prizes = []
        }
        gachaSets.value[setIndex].prizes!.push(prize)
      }
    }

    showAddPrizeModal.value = false
  } catch (e: any) {
    actionError.value = e.response?.data?.detail || '賞品の追加に失敗しました'
  } finally {
    isAddingPrize.value = false
  }
}

async function handleRemovePrize(set: GachaSet, prizeId: number) {
  if (!confirm('この賞品を削除しますか？')) return

  actionError.value = ''
  try {
    await gachaApi.removePrize(projectId, set.id, prizeId)
    const setIndex = gachaSets.value.findIndex(s => s.id === set.id)
    if (setIndex !== -1) {
      // 固定確率モードの場合はセットを再取得して全景品の確率を更新
      if (gachaSets.value[setIndex].probability_mode === 'fixed') {
        const refreshed = await gachaApi.getSet(projectId, set.id)
        gachaSets.value[setIndex] = refreshed
        await refreshSetValidation(setIndex)
      } else {
        gachaSets.value[setIndex].prizes = gachaSets.value[setIndex].prizes?.filter(p => p.id !== prizeId)
      }
    }
  } catch (e: any) {
    actionError.value = e.response?.data?.detail || '賞品の削除に失敗しました'
  }
}

function getRunPageUrl(setId?: number): string {
  const base = `/projects/${projectId}/admin/gacha-run`
  return setId ? `${base}?setId=${setId}` : base
}

async function handleActivate(set: GachaSet) {
  if (!confirm(`${set.name}を有効化しますか？`)) return

  isActivating.value = true
  actionError.value = ''
  try {
    await gachaApi.activateSet(projectId, set.id)
    await loadData()
  } catch (e: any) {
    actionError.value = e.response?.data?.detail || '有効化に失敗しました'
  } finally {
    isActivating.value = false
  }
}

async function handleDeleteSet(set: GachaSet) {
  if (!confirm(`「${set.name}」を削除しますか？\nこの操作は元に戻せません。`)) return

  actionError.value = ''
  try {
    await gachaApi.deleteSet(projectId, set.id)
    await loadData()
  } catch (e: any) {
    actionError.value = e.response?.data?.detail || 'ガチャセットの削除に失敗しました'
  }
}

async function handleArchiveSet(set: GachaSet) {
  if (!confirm(`「${set.name}」を終了しますか？\n終了後は「履歴」ページで確認できます。`)) return

  actionError.value = ''
  try {
    await gachaApi.archiveSet(projectId, set.id)
    await loadData()
  } catch (e: any) {
    actionError.value = e.response?.data?.detail || 'ガチャセットの終了に失敗しました'
  }
}

function getFileName(fileId: number | null | undefined): string {
  if (!fileId) return '-'
  const file = files.value.find(f => f.id === fileId)
  return file?.original_name || '-'
}

function getDrawModeLabel(mode: string | undefined): string {
  if (mode === 'exhaustible_target') return '引切型（対象者ベース）'
  if (mode === 'exhaustible_set' || mode === 'exhaustible') return '引切型（ガチャセットベース）'
  return '反復型'
}

onMounted(() => {
  loadData()
})

onActivated(() => {
  loadData()
})
</script>

<template>
    <div>
      <div class="page-header">
        <h1 class="page-title">ガチャ管理</h1>
        <button @click="showCreateSetModal = true" class="btn btn-primary">
          + ガチャセットを作成
        </button>
      </div>

      <LoadingSpinner v-if="isLoading" size="lg" />
      <ErrorMessage v-else-if="loadError" :message="loadError" :on-retry="loadData" />

      <div v-else class="space-y-6">
        <div v-if="actionError" class="bg-red-50 border border-red-200 rounded-lg p-3 text-red-700 text-sm flex items-center justify-between dark:bg-red-900/20 dark:border-red-800 dark:text-red-400">
          <span>{{ actionError }}</span>
          <button class="text-red-500 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300" @click="actionError = ''">✕</button>
        </div>

        <div class="card p-4 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
          <p class="text-sm text-slate-600 dark:text-slate-400">ガチャ実行は専用ページで行います。対象者と有効化済みセットを選択して実行してください。</p>
          <router-link :to="getRunPageUrl()" class="btn btn-primary">ガチャ実行ページへ</router-link>
        </div>

        <!-- セット並べ替えボタン -->
        <div class="flex items-center gap-2">
          <span class="text-sm text-slate-500 dark:text-slate-400">セット表示順:</span>
          <button
            @click="setSortMode = setSortMode === 'default' ? 'newest' : 'default'"
            class="px-3 py-1 text-xs rounded-full border transition-colors"
            :class="setSortMode === 'newest' ? 'bg-indigo-100 text-indigo-700 border-indigo-300 dark:bg-indigo-900/30 dark:border-indigo-700 dark:text-indigo-300' : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50 dark:bg-slate-800 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-700'"
          >
            {{ setSortMode === 'newest' ? '新着順 ▼' : '登録順' }}
          </button>
        </div>

        <div
          v-for="set in sortedGachaSets"
          :key="set.id"
          class="card overflow-hidden"
        >
          <div class="px-4 py-3 bg-slate-50 border-b border-slate-200 dark:bg-slate-800/50 dark:border-slate-700">
            <div class="flex items-center justify-between">
              <div class="min-w-0 flex-1">
                <h3 class="font-semibold text-slate-900 truncate dark:text-slate-100" :title="set.name">{{ set.name }}</h3>
                <div class="flex items-center gap-2 text-sm text-slate-500 dark:text-slate-400">
                  <span>{{ set.description || '説明なし' }}</span>
                  <span class="text-slate-300 dark:text-slate-600">|</span>
                  <span
                    class="px-2 py-0.5 text-xs rounded"
                    :class="{
                      'bg-violet-100 text-violet-700 dark:bg-violet-900/30 dark:text-violet-300': set.draw_mode === 'exhaustible_set' || set.draw_mode === 'exhaustible',
                      'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-300': set.draw_mode === 'exhaustible_target',
                      'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300': set.draw_mode === 'repeatable',
                    }"
                  >
                    {{ getDrawModeLabel(set.draw_mode) }}
                  </span>
                  <span
                    class="px-2 py-0.5 text-xs rounded"
                    :class="set.probability_mode === 'fixed' ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300' : 'bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-300'"
                  >
                    {{ set.probability_mode === 'fixed' ? '固定確率' : 'ウェイト' }}
                  </span>
                  <template v-if="set.pity_enabled && set.pity_count">
                    <span class="text-slate-300 dark:text-slate-600">|</span>
                    <span class="px-2 py-0.5 text-xs rounded bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-300">
                      天井: {{ set.pity_count }}回
                    </span>
                  </template>
                </div>
              </div>
              <div class="flex items-center gap-2">
                <span
                  class="px-2 py-1 text-xs rounded-full"
                  :class="{
                    'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300': set.status === 'active',
                    'bg-slate-100 text-slate-700 dark:bg-slate-700 dark:text-slate-300': set.status === 'draft',
                  }"
                >
                  {{ set.status === 'active' ? '有効' : '下書き' }}
                </span>
              </div>
            </div>
            <div class="flex items-center gap-2 mt-2">
              <button
                @click="openEditModal(set)"
                class="text-sm text-indigo-600 hover:text-indigo-800 dark:text-indigo-400 dark:hover:text-indigo-300"
                :class="{ 'opacity-50 cursor-not-allowed': set.roll_count && set.roll_count > 0 }"
              >
                編集
              </button>
              <button
                @click="openCopyModal(set)"
                class="text-sm text-slate-600 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-300"
              >
                コピー
              </button>
              <template v-if="!set.roll_count || set.roll_count === 0">
                <span class="text-slate-300 dark:text-slate-600">|</span>
                <button
                  @click="handleDeleteSet(set)"
                  class="text-sm text-red-600 hover:text-red-800 dark:text-red-400 dark:hover:text-red-300"
                >
                  削除
                </button>
              </template>
              <span class="text-slate-300 dark:text-slate-600">|</span>
              <button
                @click="openAddPrizeModal(set)"
                class="text-sm text-emerald-600 hover:text-emerald-800 dark:text-emerald-400 dark:hover:text-emerald-300"
              >
                賞品追加
              </button>
              <template v-if="set.status === 'draft' && set.prizes && set.prizes.length > 0">
                <span class="text-slate-300 dark:text-slate-600">|</span>
                <button
                  @click="handleActivate(set)"
                  :disabled="isActivating || (set.probability_mode === 'fixed' && set.probability_validation != null && !set.probability_validation.is_valid)"
                  class="text-sm text-violet-600 hover:text-violet-800 dark:text-violet-400 dark:hover:text-violet-300 disabled:opacity-40 disabled:cursor-not-allowed"
                  :title="set.probability_mode === 'fixed' && set.probability_validation != null && !set.probability_validation.is_valid ? '確率設定にエラーがあります' : ''"
                >
                  有効化
                </button>
              </template>
              <template v-if="set.status === 'active'">
                <span class="text-slate-300 dark:text-slate-600">|</span>
                <button
                  @click="handleArchiveSet(set)"
                  class="text-sm text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-300"
                >
                  終了
                </button>
              </template>
              <span class="text-slate-300 dark:text-slate-600">|</span>
              <router-link
                v-if="set.status === 'active'"
                :to="getRunPageUrl(set.id)"
                class="text-sm text-orange-600 hover:text-orange-800 dark:text-orange-400 dark:hover:text-orange-300"
              >
                ガチャ実行
              </router-link>
              <span v-else class="text-sm text-slate-400 dark:text-slate-500">有効化後に実行</span>
            </div>
          </div>

          <!-- Probability validation messages (fixed mode only) -->
          <div
            v-if="set.probability_mode === 'fixed' && set.probability_validation"
            class="px-4 pb-3"
          >
            <div
              v-if="set.probability_validation.errors.length > 0"
              class="rounded-md bg-red-50 border border-red-200 px-3 py-2 dark:bg-red-900/20 dark:border-red-800"
            >
              <p class="text-xs font-semibold text-red-700 mb-1 dark:text-red-400">&#9888; 確率設定エラー（有効化不可）</p>
              <ul class="list-disc list-inside space-y-0.5">
                <li v-for="err in set.probability_validation.errors" :key="err" class="text-xs text-red-600 dark:text-red-400">{{ err }}</li>
              </ul>
            </div>
            <div
              v-else-if="set.probability_validation.warnings.length > 0"
              class="rounded-md bg-yellow-50 border border-yellow-200 px-3 py-2 dark:bg-yellow-900/20 dark:border-yellow-800"
            >
              <p class="text-xs font-semibold text-yellow-700 mb-1 dark:text-yellow-400">&#9888; 警告</p>
              <ul class="list-disc list-inside space-y-0.5">
                <li v-for="warn in set.probability_validation.warnings" :key="warn" class="text-xs text-yellow-700 dark:text-yellow-400">{{ warn }}</li>
              </ul>
            </div>
            <div
              v-else
              class="rounded-md bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-700 dark:bg-emerald-900/20 dark:border-emerald-800 dark:text-emerald-400"
            >
              &#10003; 確率設定は有効です（合計: {{ set.probability_validation.total_probability.toFixed(2) }}%）
            </div>
          </div>

          <div v-if="set.prizes && set.prizes.length > 0" class="p-4">
            <!-- 景品並べ替えボタン -->
            <div class="flex items-center gap-2 mb-2">
              <span class="text-sm text-slate-500 dark:text-slate-400">景品表示順:</span>
              <button
                @click="prizeSortMode[set.id] = prizeSortMode[set.id] === 'name' ? 'default' : 'name'"
                class="px-3 py-1 text-xs rounded-full border transition-colors"
                :class="prizeSortMode[set.id] === 'name' ? 'bg-indigo-100 text-indigo-700 border-indigo-300 dark:bg-indigo-900/30 dark:border-indigo-700 dark:text-indigo-300' : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50 dark:bg-slate-800 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-700'"
              >
                {{ prizeSortMode[set.id] === 'name' ? '名前順 (A-Z)' : '登録順' }}
              </button>
            </div>
            <table class="w-full">
              <thead>
                <tr class="text-sm text-slate-500 dark:text-slate-400">
                  <th class="text-left pb-2">賞品名</th>
                  <th class="text-left pb-2">タグ</th>
                  <th class="text-left pb-2">ファイル</th>
                  <th class="text-right pb-2">
                    {{ set.probability_mode === 'fixed' ? '確率(%)' : 'ウェイト' }}
                  </th>
                  <th class="text-right pb-2 w-16"></th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100 dark:divide-slate-700">
                <tr v-for="prize in getSortedPrizes(set)" :key="prize.id" class="text-sm">
                  <td class="py-2">
                    <span :class="{ 'text-slate-400 dark:text-slate-500': prize.is_lose }">
                      {{ prize.is_lose ? '💀 ハズレ' : prize.name }}
                    </span>
                    <p v-if="prize.is_lose && prize.lose_message" class="text-xs text-slate-400 dark:text-slate-500">
                      {{ prize.lose_message }}
                    </p>
                  </td>
                  <td class="py-2">
                    <span
                      v-if="prize.tag"
                      class="inline-flex items-center px-2 py-0.5 text-xs rounded-full text-white"
                      :style="{ backgroundColor: prize.tag.color }"
                    >
                      {{ prize.tag.name }}
                    </span>
                    <span v-else class="text-slate-300 dark:text-slate-600 text-xs">-</span>
                    <p
                      v-if="set.probability_mode === 'fixed' && prize.tag?.probability != null"
                      class="text-xs text-slate-400 dark:text-slate-500 mt-0.5"
                    >
                      タグ計: {{ prize.tag.probability }}%
                    </p>
                  </td>
                  <td class="py-2 text-slate-500 dark:text-slate-400">
                    {{ prize.is_lose ? '-' : getFileName(prize.file_id) }}
                  </td>
                  <td class="py-2 text-right text-slate-500 dark:text-slate-400">
                    <template v-if="set.probability_mode === 'fixed'">
                      <span v-if="prize.calculated_probability != null">
                        {{ prize.calculated_probability.toFixed(2) }}%
                      </span>
                      <span v-else class="text-slate-300 dark:text-slate-600">-</span>
                    </template>
                    <template v-else>
                      {{ prize.weight }}
                    </template>
                  </td>
                  <td class="py-2 text-right">
                    <button
                      v-if="!set.roll_count || set.roll_count === 0"
                      @click="handleRemovePrize(set, prize.id)"
                      class="text-red-500 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300 text-xs"
                    >
                      削除
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-else class="p-4 text-center text-slate-400 dark:text-slate-500">
            賞品がありません
          </div>

          <!-- Stats -->
          <div v-if="set.roll_count && set.roll_count > 0" class="px-4 py-2 bg-slate-50 text-sm text-slate-500 border-t border-slate-200 dark:bg-slate-800/50 dark:text-slate-400 dark:border-slate-700">
            実行回数: {{ set.roll_count }}回
          </div>
        </div>

        <div v-if="sortedGachaSets.length === 0" class="text-center py-12 text-slate-500 bg-white rounded-lg shadow dark:bg-slate-800 dark:text-slate-400">
          <p>ガチャセットがありません</p>
          <button @click="showCreateSetModal = true" class="text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300 mt-2">
            最初のガチャセットを作成
          </button>
        </div>
      </div>

      <!-- Create Set Modal -->
      <Modal v-model:show="showCreateSetModal" title="ガチャセットを作成" size="md">
        <div class="space-y-4">
          <div>
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">セット名</label>
            <input v-model="newSetName" type="text" class="mt-1 input w-full" />
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">説明</label>
            <textarea v-model="newSetDescription" rows="3" class="mt-1 input w-full" />
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">抽選モード</label>
            <div class="mt-2 space-y-2">
              <label class="flex items-start gap-2">
                <input
                  v-model="newSetDrawMode"
                  type="radio"
                  value="repeatable"
                  class="mt-1"
                />
                <div>
                  <span class="font-medium text-slate-900 dark:text-slate-100">反復型</span>
                  <p class="text-xs text-slate-500 dark:text-slate-400">同じ景品が何度も当たる可能性があります</p>
                </div>
              </label>
              <label class="flex items-start gap-2">
                <input
                  v-model="newSetDrawMode"
                  type="radio"
                  value="exhaustible_set"
                  class="mt-1"
                />
                <div>
                  <span class="font-medium text-slate-900 dark:text-slate-100">引切型（ガチャセットベース）</span>
                  <p class="text-xs text-slate-500 dark:text-slate-400">セット全体で同じ景品は再抽選されません</p>
                </div>
              </label>
              <label class="flex items-start gap-2">
                <input
                  v-model="newSetDrawMode"
                  type="radio"
                  value="exhaustible_target"
                  class="mt-1"
                />
                <div>
                  <span class="font-medium text-slate-900 dark:text-slate-100">引切型（対象者ベース）</span>
                  <p class="text-xs text-slate-500 dark:text-slate-400">各対象者ごとに同じ景品は再抽選されません</p>
                </div>
              </label>
            </div>
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">確率モード</label>
            <div class="mt-2 space-y-2">
              <label class="flex items-start gap-2">
                <input v-model="newSetProbabilityMode" type="radio" value="weight" class="mt-1" />
                <div>
                  <span class="font-medium text-slate-900 dark:text-slate-100">ウェイトモード</span>
                  <p class="text-xs text-slate-500 dark:text-slate-400">各景品のウェイト比率で抽選</p>
                </div>
              </label>
              <label class="flex items-start gap-2">
                <input v-model="newSetProbabilityMode" type="radio" value="fixed" class="mt-1" />
                <div>
                  <span class="font-medium text-slate-900 dark:text-slate-100">固定確率モード</span>
                  <p class="text-xs text-slate-500 dark:text-slate-400">タグに確率(%)を設定し、個別型固定確率も指定可能</p>
                </div>
              </label>
            </div>
          </div>
          <div>
            <label class="flex items-center gap-2">
              <input v-model="newSetPityEnabled" type="checkbox" class="w-4 h-4" />
              <span class="text-sm font-medium text-slate-700 dark:text-slate-300">天井（ピティ）を有効にする</span>
            </label>
            <div v-if="newSetPityEnabled" class="mt-2 ml-6">
              <label class="block text-sm text-slate-600 dark:text-slate-400">天井回数</label>
              <input v-model.number="newSetPityCount" type="number" min="1" class="mt-1 input w-32" placeholder="例: 10" />
              <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">指定回数に達すると未獲得の景品を全て獲得します</p>
            </div>
          </div>
          <div class="flex justify-end gap-2">
            <button @click="showCreateSetModal = false" class="btn btn-secondary">キャンセル</button>
            <button @click="handleCreateSet" :disabled="isCreatingSet || !newSetName.trim()" class="btn btn-primary">
              {{ isCreatingSet ? '作成中...' : '作成' }}
            </button>
          </div>
        </div>
      </Modal>

      <!-- Edit Set Modal -->
      <Modal v-model:show="showEditModal" title="ガチャセットを編集" size="md">
        <div class="space-y-4">
          <div>
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">セット名</label>
            <input v-model="editSetName" type="text" class="mt-1 input w-full" />
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">説明</label>
            <textarea v-model="editSetDescription" rows="3" class="mt-1 input w-full" />
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">確率モード</label>
            <div class="mt-2 space-y-2">
              <label class="flex items-start gap-2">
                <input v-model="editSetProbabilityMode" type="radio" value="weight" class="mt-1" />
                <div>
                  <span class="font-medium text-slate-900 dark:text-slate-100">ウェイトモード</span>
                  <p class="text-xs text-slate-500 dark:text-slate-400">各景品のウェイト比率で抗選</p>
                </div>
              </label>
              <label class="flex items-start gap-2">
                <input v-model="editSetProbabilityMode" type="radio" value="fixed" class="mt-1" />
                <div>
                  <span class="font-medium text-slate-900 dark:text-slate-100">固定確率モード</span>
                  <p class="text-xs text-slate-500 dark:text-slate-400">タグに確率(%)を設定し、個別型固定確率も指定可能</p>
                </div>
              </label>
            </div>
          </div>
          <div>
            <label class="flex items-center gap-2">
              <input v-model="editSetPityEnabled" type="checkbox" class="w-4 h-4" />
              <span class="text-sm font-medium text-slate-700 dark:text-slate-300">天井（ピティ）を有効にする</span>
            </label>
            <div v-if="editSetPityEnabled" class="mt-2 ml-6">
              <label class="block text-sm text-slate-600 dark:text-slate-400">天井回数</label>
              <input v-model.number="editSetPityCount" type="number" min="1" class="mt-1 input w-32" placeholder="例: 10" />
              <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">指定回数に達すると未獲得の景品を全て獲得します</p>
            </div>
          </div>
          <div class="flex justify-end gap-2">
            <button @click="showEditModal = false" class="btn btn-secondary">キャンセル</button>
            <button @click="handleEditSet" :disabled="isUpdatingSet || !editSetName.trim()" class="btn btn-primary">
              {{ isUpdatingSet ? '更新中...' : '更新' }}
            </button>
          </div>
        </div>
      </Modal>

      <!-- Copy Set Modal -->
      <Modal v-model:show="showCopyModal" title="ガチャセットをコピー" size="md">
        <div class="space-y-4">
          <p class="text-sm text-slate-600 dark:text-slate-400">
            「{{ copyingSet?.name }}」をコピーして新しいセットを作成します。
          </p>
          <div>
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">新しいセット名</label>
            <input v-model="copySetName" type="text" class="mt-1 input w-full" />
          </div>
          <div>
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">抽選モード</label>
            <div class="mt-2 space-y-2">
              <label class="flex items-start gap-2">
                <input
                  v-model="copySetDrawMode"
                  type="radio"
                  value="repeatable"
                  class="mt-1"
                />
                <div>
                  <span class="font-medium text-slate-900 dark:text-slate-100">反復型</span>
                  <p class="text-xs text-slate-500 dark:text-slate-400">同じ景品が何度も当たる可能性があります</p>
                </div>
              </label>
              <label class="flex items-start gap-2">
                <input
                  v-model="copySetDrawMode"
                  type="radio"
                  value="exhaustible_set"
                  class="mt-1"
                />
                <div>
                  <span class="font-medium text-slate-900 dark:text-slate-100">引切型（ガチャセットベース）</span>
                  <p class="text-xs text-slate-500 dark:text-slate-400">セット全体で同じ景品は再抽選されません</p>
                </div>
              </label>
              <label class="flex items-start gap-2">
                <input
                  v-model="copySetDrawMode"
                  type="radio"
                  value="exhaustible_target"
                  class="mt-1"
                />
                <div>
                  <span class="font-medium text-slate-900 dark:text-slate-100">引切型（対象者ベース）</span>
                  <p class="text-xs text-slate-500 dark:text-slate-400">各対象者ごとに同じ景品は再抽選されません</p>
                </div>
              </label>
            </div>
          </div>
          <div class="flex justify-end gap-2">
            <button @click="showCopyModal = false" class="btn btn-secondary">キャンセル</button>
            <button @click="handleCopySet" :disabled="isCopying || !copySetName.trim()" class="btn btn-primary">
              {{ isCopying ? 'コピー中...' : 'コピー' }}
            </button>
          </div>
        </div>
      </Modal>

      <!-- Add Prize Modal -->
      <Modal v-model:show="showAddPrizeModal" title="賞品を追加" size="md">
        <div class="space-y-4">
          <div>
            <label class="flex items-center gap-2">
              <input v-model="newPrize.is_lose" type="checkbox" class="w-4 h-4" />
              <span class="text-sm text-slate-700 dark:text-slate-300">ハズレにする</span>
            </label>
          </div>

          <div v-if="!newPrize.is_lose">
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">賞品名（任意）</label>
            <input v-model="newPrize.name" type="text" class="mt-1 input w-full" placeholder="未入力ならファイル名" />
          </div>

          <div v-if="newPrize.is_lose">
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">ハズレメッセージ</label>
            <input v-model="newPrize.lose_message" type="text" class="mt-1 input w-full" placeholder="残念..." />
          </div>

          <div v-if="!newPrize.is_lose">
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">ファイル</label>
            <select v-model="newPrize.file_id" class="mt-1 input w-full">
              <option :value="null">選択してください</option>
              <option v-for="file in files" :key="file.id" :value="file.id">
                {{ file.original_name }}
              </option>
            </select>
          </div>

          <div v-if="!newPrize.is_lose && tags.length > 0">
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">タグ</label>
            <select v-model="newPrize.tag_id" class="mt-1 input w-full">
              <option :value="null">なし</option>
              <option v-for="tag in tags" :key="tag.id" :value="tag.id">
                {{ tag.name }}
              </option>
            </select>
          </div>

          <div v-if="selectedSet?.probability_mode !== 'fixed'">
            <label class="block text-sm font-medium text-slate-700 dark:text-slate-300">確率ウェイト</label>
            <input v-model.number="newPrize.weight" type="number" min="1" class="mt-1 input w-full" />
            <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">数値が大きいほど当たりやすくなります</p>
          </div>

          <div class="flex justify-end gap-2">
            <button @click="showAddPrizeModal = false" class="btn btn-secondary">キャンセル</button>
            <button
              @click="handleAddPrize"
              :disabled="isAddingPrize || !canAddPrize"
              class="btn btn-primary"
            >
              {{ isAddingPrize ? '追加中...' : '追加' }}
            </button>
          </div>
        </div>
      </Modal>

    </div>
</template>
