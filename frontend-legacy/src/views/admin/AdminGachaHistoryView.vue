<template>
    <div>
      <!-- Header -->
      <div class="page-header">
        <h1 class="page-title">ガチャ履歴</h1>
        <div class="flex items-center gap-4">
          <!-- Tab Switcher -->
          <div class="inline-flex rounded-lg border border-slate-200 dark:border-slate-700 overflow-hidden">
            <button
              @click="activeTab = 'history'"
              class="px-4 py-1.5 text-sm font-medium transition-colors"
              :class="activeTab === 'history'
                ? 'bg-indigo-600 text-white'
                : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-700'"
            >履歴</button>
            <button
              @click="activeTab = 'summary'"
              class="px-4 py-1.5 text-sm font-medium transition-colors"
              :class="activeTab === 'summary'
                ? 'bg-indigo-600 text-white'
                : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-700'"
            >集計</button>
          </div>
          <span v-if="activeTab === 'history'" class="text-sm text-slate-500 dark:text-slate-400">{{ filteredSets.length }} / {{ historySets.length }} セット</span>
        </div>
      </div>

      <!-- Search & Filter Bar (shared) -->
      <div class="card mb-6">
        <div class="card-body flex flex-wrap gap-3 items-end">
          <div class="flex-1 min-w-[200px]">
            <label class="form-label text-xs">セット名・賞品名・対象者名で検索</label>
            <input
              v-model="searchQuery"
              type="text"
              placeholder="キーワードを入力..."
              class="input"
            />
          </div>
          <div>
            <label class="form-label text-xs">モード</label>
            <select
              v-model="filterMode"
              class="input"
            >
              <option value="">すべて</option>
              <option value="repeatable">反復型</option>
              <option value="exhaustible_set">引切型（ガチャセットベース）</option>
              <option value="exhaustible_target">引切型（対象者ベース）</option>
            </select>
          </div>
          <div>
            <label class="form-label text-xs">終了日（から）</label>
            <input
              v-model="filterDateFrom"
              type="date"
              class="input"
            />
          </div>
          <div>
            <label class="form-label text-xs">終了日（まで）</label>
            <input
              v-model="filterDateTo"
              type="date"
              class="input"
            />
          </div>
          <button
            @click="clearFilters"
            class="btn btn-secondary btn-sm"
          >
            クリア
          </button>
        </div>
      </div>

      <!-- ============ HISTORY TAB ============ -->
      <template v-if="activeTab === 'history'">
        <LoadingSpinner v-if="loading" size="lg" />
        <ErrorMessage v-else-if="error" :message="error" :on-retry="loadHistory" />
        <EmptyState
          v-else-if="historySets.length === 0"
          icon="🎰"
          title="履歴がありません"
          description="履歴のあるガチャセットはありません"
        />
        <EmptyState
          v-else-if="filteredSets.length === 0"
          icon="🔍"
          title="該当なし"
          description="条件に一致するガチャセットがありません"
        />
        <div v-else class="space-y-4">
          <div
            v-for="set in filteredSets"
            :key="set.id"
            class="card overflow-hidden"
          >
            <!-- Set Header (collapsible) -->
            <div class="px-5 py-4 border-b border-slate-200 dark:border-slate-700 flex items-start justify-between gap-3 cursor-pointer select-none hover:bg-slate-50/50 dark:hover:bg-slate-700/30 transition-colors" @click="toggleSet(set.id)">
              <div class="min-w-0">
                <h2 class="text-lg font-semibold text-slate-900 dark:text-slate-100 break-all flex items-center gap-2">
                  <span class="text-slate-400 dark:text-slate-500 text-xs transition-transform duration-150" :class="{ 'rotate-[-90deg]': collapsedSets.has(set.id) }">▼</span>
                  <span v-html="highlight(set.name, searchQuery)"></span>
                </h2>
                <p v-if="set.description" class="text-sm text-slate-500 dark:text-slate-400 mt-0.5 break-all">{{ set.description }}</p>
                <div class="flex items-center gap-3 mt-1">
                  <Badge variant="primary" size="sm">{{ getDrawModeLabel(set.draw_mode) }}</Badge>
                  <span class="text-xs text-slate-400 dark:text-slate-500">実行回数: {{ set.roll_count }}回</span>
                  <span v-if="set.distributed_at" class="text-xs text-slate-400 dark:text-slate-500">
                    終了: {{ formatDate(set.distributed_at) }}
                  </span>
                </div>
              </div>
              <Badge
                :variant="statusBadgeVariant(set.status)"
                size="sm"
              >
                {{ getStatusLabel(set.status) }}
              </Badge>
            </div>

            <!-- Rolls Table (hidden when collapsed) -->
            <div v-if="!collapsedSets.has(set.id)">
              <div v-if="filteredRolls(set).length > 0" class="card-body p-0">
                <div class="table-container border-0 rounded-none">
                  <table class="table">
                    <thead>
                      <tr>
                        <th>対象者</th>
                        <th>タグ</th>
                        <th>当選賞品</th>
                        <th class="text-right">回数</th>
                        <th class="text-right">実行日時</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="roll in groupedRolls(set)"
                        :key="roll.key"
                        :class="{ 'opacity-50': roll.is_lose }"
                      >
                        <td class="max-w-[10rem]">
                          <span class="block truncate" :title="roll.target_name" v-html="highlight(roll.target_name, searchQuery)"></span>
                        </td>
                        <td>
                          <TagBadge
                            v-if="roll.tag"
                            :name="roll.tag.name"
                            :color="roll.tag.color"
                          />
                          <span v-else class="text-slate-300 dark:text-slate-600 text-xs">-</span>
                        </td>
                        <td class="max-w-[12rem]">
                          <span v-if="roll.is_lose" class="text-slate-400 dark:text-slate-500">ハズレ</span>
                          <span v-else class="text-green-700 dark:text-green-400 flex items-center gap-1 min-w-0">
                            <span class="shrink-0">🎁</span>
                            <span class="truncate" :title="roll.prize_name" v-html="highlight(roll.prize_name, searchQuery)"></span>
                            <Badge v-if="roll.is_pity" variant="warning" size="sm">天井</Badge>
                          </span>
                        </td>
                        <td class="text-right whitespace-nowrap">
                          {{ roll.count }}回
                        </td>
                        <td class="text-right text-slate-400 dark:text-slate-500 whitespace-nowrap">
                          {{ roll.latest_rolled_at ? formatDate(roll.latest_rolled_at) : '-' }}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
              <div v-else-if="set.rolls.length === 0" class="p-5 text-sm text-slate-400 dark:text-slate-500">
                ロール履歴なし
              </div>
              <div v-else class="p-5 text-sm text-slate-400 dark:text-slate-500">
                検索条件に一致するロールなし
              </div>
            </div><!-- end collapsible -->
          </div>
        </div>
      </template>

      <!-- ============ SUMMARY TAB ============ -->
      <template v-if="activeTab === 'summary'">
        <LoadingSpinner v-if="loading" size="lg" />
        <ErrorMessage v-else-if="error" :message="error" :on-retry="loadHistory" />
        <EmptyState
          v-else-if="historySets.length === 0"
          icon="🎰"
          title="履歴がありません"
          description="履歴のあるガチャセットはありません"
        />
        <template v-else>
          <!-- Gacha Set Selector -->
          <div class="card mb-6">
            <div class="card-header flex items-center justify-between">
              <h3 class="text-sm font-semibold text-slate-700 dark:text-slate-300">集計対象ガチャセット（イベント）</h3>
              <div class="flex gap-2">
                <button @click="selectAllSets" class="text-xs text-indigo-600 dark:text-indigo-400 hover:text-indigo-800 dark:hover:text-indigo-300">全選択</button>
                <span class="text-slate-300 dark:text-slate-600">|</span>
                <button @click="deselectAllSets" class="text-xs text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-300">全解除</button>
              </div>
            </div>
            <div class="card-body">
              <!-- Apply mode/date/search filters too -->
              <div v-if="filteredSets.length === 0" class="text-sm text-slate-400 dark:text-slate-500">
                条件に一致するガチャセットがありません
              </div>
              <div v-else class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                <label
                  v-for="set in filteredSets"
                  :key="set.id"
                  class="flex items-start gap-2 p-2 rounded-lg border cursor-pointer transition-colors"
                  :class="selectedSetIds.has(set.id)
                    ? 'border-indigo-400 dark:border-indigo-500 bg-indigo-50 dark:bg-indigo-900/20'
                    : 'border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700/50'"
                >
                  <input
                    type="checkbox"
                    :checked="selectedSetIds.has(set.id)"
                    @change="toggleSetSelection(set.id)"
                    class="mt-0.5 rounded border-slate-300 dark:border-slate-600 text-indigo-600 focus:ring-indigo-500"
                  />
                  <div class="min-w-0">
                    <div class="text-sm font-medium text-slate-900 dark:text-slate-100 truncate">{{ set.name }}</div>
                    <div class="flex items-center gap-2 mt-0.5">
                      <span class="text-xs text-slate-400 dark:text-slate-500">{{ getDrawModeLabel(set.draw_mode) }}</span>
                      <span class="text-xs text-slate-400 dark:text-slate-500">({{ set.rolls.length }}回)</span>
                      <span v-if="set.distributed_at" class="text-xs text-slate-400 dark:text-slate-500">{{ formatDate(set.distributed_at) }}</span>
                    </div>
                  </div>
                </label>
              </div>
              <div class="mt-3 text-xs text-slate-500 dark:text-slate-400">
                選択中: {{ selectedSetIds.size }} セット /
                対象ロール数: {{ summaryRolls.length }}件（ハズレ除外後）
              </div>
            </div>
          </div>

          <!-- Summary Content -->
          <EmptyState
            v-if="selectedSetIds.size === 0"
            icon="📊"
            title="セットを選択"
            description="集計対象のガチャセットを選択してください"
          />
          <template v-else>
            <!-- Summary Filters -->
            <div class="card mb-6">
              <div class="card-header flex items-center justify-between">
                <h3 class="text-sm font-semibold text-slate-700 dark:text-slate-300">集計フィルター</h3>
                <button
                  @click="downloadCSV"
                  class="btn btn-accent btn-sm"
                >CSV ダウンロード</button>
              </div>
              <div class="card-body space-y-3">
                <div>
                  <label class="form-label text-xs">アイテム名で絞り込み</label>
                  <input
                    v-model="summaryPrizeFilter"
                    type="text"
                    placeholder="景品名で検索..."
                    class="input"
                  />
                </div>
                <div>
                  <div class="flex items-center justify-between mb-1">
                    <label class="form-label text-xs">タグ（レアリティ）で絞り込み</label>
                    <div class="flex gap-2">
                      <button @click="selectAllTags" class="text-xs text-indigo-600 dark:text-indigo-400 hover:text-indigo-800 dark:hover:text-indigo-300">全選択</button>
                      <span class="text-slate-300 dark:text-slate-600">|</span>
                      <button @click="deselectAllTags" class="text-xs text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-300">全解除</button>
                    </div>
                  </div>
                  <div v-if="allTags.length === 0 && summaryRolls.length === 0" class="text-xs text-slate-400 dark:text-slate-500 py-1">
                    集計対象のセットを選択するとタグ一覧が表示されます
                  </div>
                  <div v-else class="flex flex-wrap gap-2">
                    <label
                      v-for="tag in allTags"
                      :key="tag.id"
                      class="inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        :checked="selectedTagIds.has(tag.id)"
                        @change="toggleTagFilter(tag.id)"
                        class="rounded border-slate-300 dark:border-slate-600 text-indigo-600 focus:ring-indigo-500"
                      />
                      <TagBadge :name="tag.name" :color="tag.color" />
                    </label>
                    <label class="inline-flex items-center gap-1.5 cursor-pointer">
                      <input
                        type="checkbox"
                        :checked="selectedTagIds.has(0)"
                        @change="toggleTagFilter(0)"
                        class="rounded border-slate-300 dark:border-slate-600 text-indigo-600 focus:ring-indigo-500"
                      />
                      <span class="text-xs text-slate-400 dark:text-slate-500">タグなし</span>
                    </label>
                  </div>
                </div>
              </div>
            </div>

            <!-- Prize Totals (Global) -->
            <div class="card mb-6">
              <div class="card-header">
                <h3 class="text-sm font-semibold text-slate-700 dark:text-slate-300">景品別集計（全体）</h3>
              </div>
              <div class="card-body p-0">
                <div class="table-container border-0 rounded-none">
                  <table class="table">
                    <thead>
                      <tr>
                        <th>景品名</th>
                        <th>タグ</th>
                        <th class="text-right">総個数</th>
                        <th class="text-right">当選者数</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="prize in filteredPrizeTotals" :key="prize.prize_name">
                        <td class="font-medium text-slate-900 dark:text-slate-100">{{ prize.prize_name }}</td>
                        <td>
                          <TagBadge
                            v-if="prize.tag"
                            :name="prize.tag.name"
                            :color="prize.tag.color"
                          />
                          <span v-else class="text-slate-300 dark:text-slate-600 text-xs">-</span>
                        </td>
                        <td class="text-right font-bold text-indigo-700 dark:text-indigo-400">{{ prize.total_count }}</td>
                        <td class="text-right text-slate-600 dark:text-slate-400">{{ prize.winner_count }}人</td>
                      </tr>
                      <tr v-if="filteredPrizeTotals.length === 0">
                        <td colspan="4" class="text-center text-slate-400 dark:text-slate-500">当選データなし</td>
                      </tr>
                    </tbody>
                    <tfoot v-if="filteredPrizeTotals.length > 0">
                      <tr class="font-bold text-slate-700 dark:text-slate-200 border-t-2 border-slate-300 dark:border-slate-600">
                        <td class="pt-3">合計</td>
                        <td class="pt-3"></td>
                        <td class="pt-3 text-right text-indigo-700 dark:text-indigo-400">{{ filteredPrizeTotals.reduce((s, p) => s + p.total_count, 0) }}</td>
                        <td class="pt-3 text-right">{{ filteredUniqueWinnerCount }}人</td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </div>
            </div>

            <!-- Target-wise Aggregation -->
            <div class="card">
              <div class="card-header">
                <h3 class="text-sm font-semibold text-slate-700 dark:text-slate-300">対象者別集計（誰が何を何個当てたか）</h3>
              </div>
              <div class="card-body space-y-3">
                <div
                  v-for="target in filteredTargetAggregation"
                  :key="target.target_name"
                  class="border border-slate-200 dark:border-slate-700 rounded-lg overflow-hidden"
                >
                  <div class="bg-slate-50 dark:bg-slate-700/50 px-4 py-2 flex items-center justify-between">
                    <span class="font-semibold text-slate-900 dark:text-slate-100">{{ target.target_name }}</span>
                    <Badge variant="gray" size="sm">合計 {{ target.total_count }}個</Badge>
                  </div>
                  <table class="table">
                    <tbody>
                      <tr v-for="item in target.prizes" :key="item.prize_name">
                        <td>
                          <div class="flex items-center gap-2">
                            <TagBadge
                              v-if="item.tag"
                              :name="item.tag.name"
                              :color="item.tag.color"
                            />
                            <span class="text-slate-900 dark:text-slate-100">{{ item.prize_name }}</span>
                          </div>
                        </td>
                        <td class="text-right font-medium text-indigo-700 dark:text-indigo-400">{{ item.count }}個</td>
                      </tr>
                      <tr v-if="target.prizes.length === 0">
                        <td colspan="2" class="text-center text-slate-400 dark:text-slate-500">当選なし</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <div v-if="filteredTargetAggregation.length === 0" class="text-center text-slate-400 dark:text-slate-500 py-4">
                  当選データなし
                </div>
              </div>
            </div>
          </template>
        </template>
      </template>
    </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { gachaApi } from '@/api'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import Badge from '@/components/common/Badge.vue'
import TagBadge from '@/components/common/TagBadge.vue'
import type { AdminGachaHistorySet, AdminGachaRollDetail } from '@/types'

interface GroupedRoll {
  key: string
  target_name: string
  prize_name: string
  is_lose: boolean
  is_pity: boolean
  tag: { id: number; name: string; color: string } | null
  count: number
  latest_rolled_at: string | null
}

const route = useRoute()
const projectId = Number(route.params.projectId)

const loading = ref(false)
const error = ref('')
const historySets = ref<AdminGachaHistorySet[]>([])

// Tab
const activeTab = ref<'history' | 'summary'>('history')

// Collapsed sets
const collapsedSets = ref<Set<number>>(new Set())
function toggleSet(setId: number) {
  const s = new Set(collapsedSets.value)
  if (s.has(setId)) s.delete(setId)
  else s.add(setId)
  collapsedSets.value = s
}

// History filters
const searchQuery = ref('')
const filterMode = ref('')
const filterDateFrom = ref('')
const filterDateTo = ref('')

function clearFilters() {
  searchQuery.value = ''
  filterMode.value = ''
  filterDateFrom.value = ''
  filterDateTo.value = ''
}

const filteredSets = computed(() => {
  return historySets.value.filter(set => {
    if (filterMode.value) {
      if (filterMode.value === 'exhaustible_set') {
        if (set.draw_mode !== 'exhaustible_set' && set.draw_mode !== 'exhaustible') return false
      } else if (set.draw_mode !== filterMode.value) {
        return false
      }
    }
    if (filterDateFrom.value && set.distributed_at) {
      if (set.distributed_at < filterDateFrom.value) return false
    }
    if (filterDateTo.value && set.distributed_at) {
      const toDate = new Date(filterDateTo.value)
      toDate.setDate(toDate.getDate() + 1)
      if (new Date(set.distributed_at) > toDate) return false
    }
    if (searchQuery.value.trim()) {
      const q = searchQuery.value.toLowerCase()
      const nameMatch = set.name.toLowerCase().includes(q)
      const rollMatch = set.rolls.some(
        r => r.target_name.toLowerCase().includes(q) || r.prize_name.toLowerCase().includes(q)
      )
      if (!nameMatch && !rollMatch) return false
    }
    return true
  })
})

function filteredRolls(set: AdminGachaHistorySet): AdminGachaRollDetail[] {
  if (!searchQuery.value.trim()) return set.rolls
  const q = searchQuery.value.toLowerCase()
  if (set.name.toLowerCase().includes(q)) return set.rolls
  return set.rolls.filter(
    r => r.target_name.toLowerCase().includes(q) || r.prize_name.toLowerCase().includes(q)
  )
}

function groupedRolls(set: AdminGachaHistorySet): GroupedRoll[] {
  const groups = new Map<string, GroupedRoll>()
  for (const roll of filteredRolls(set)) {
    const key = `${roll.target_name}__${roll.is_lose ? 'LOSE' : roll.prize_name}`
    const existing = groups.get(key)
    if (!existing) {
      groups.set(key, {
        key,
        target_name: roll.target_name,
        prize_name: roll.prize_name,
        is_lose: roll.is_lose,
        is_pity: roll.is_pity || false,
        tag: roll.tag || null,
        count: 1,
        latest_rolled_at: roll.rolled_at,
      })
      continue
    }
    existing.count += 1
    if (
      roll.rolled_at &&
      (!existing.latest_rolled_at || new Date(roll.rolled_at) > new Date(existing.latest_rolled_at))
    ) {
      existing.latest_rolled_at = roll.rolled_at
    }
  }
  return Array.from(groups.values()).sort((a, b) => {
    if (!a.latest_rolled_at && !b.latest_rolled_at) return 0
    if (!a.latest_rolled_at) return 1
    if (!b.latest_rolled_at) return -1
    return new Date(b.latest_rolled_at).getTime() - new Date(a.latest_rolled_at).getTime()
  })
}

function highlight(text: string, query: string): string {
  if (!query.trim()) return escapeHtml(text)
  const escaped = escapeHtml(text)
  const escapedQ = escapeHtml(query).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return escaped.replace(new RegExp(`(${escapedQ})`, 'gi'), '<mark class="bg-yellow-200 dark:bg-yellow-800 rounded px-0.5">$1</mark>')
}

function escapeHtml(str: string): string {
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

async function loadHistory() {
  loading.value = true
  error.value = ''
  try {
    const response = await gachaApi.getHistory(projectId)
    historySets.value = response.items
  } catch (e: any) {
    error.value = e.response?.data?.detail || '履歴の読み込みに失敗しました'
  } finally {
    loading.value = false
  }
}

function getDrawModeLabel(mode: string): string {
  if (mode === 'exhaustible_target') return '引切型（対象者ベース）'
  if (mode === 'exhaustible_set' || mode === 'exhaustible') return '引切型（ガチャセットベース）'
  return '反復型'
}

function getStatusLabel(status: string): string {
  if (status === 'distributed') return '終了済み'
  if (status === 'active') return '有効'
  if (status === 'draft') return '下書き'
  return status
}

function statusBadgeVariant(status: string): 'gray' | 'success' | 'warning' {
  if (status === 'distributed') return 'gray'
  if (status === 'active') return 'success'
  if (status === 'draft') return 'warning'
  return 'gray'
}

function formatDate(dateStr: string): string {
  return new Date(dateStr).toLocaleString('ja-JP', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

// ============ SUMMARY TAB STATE ============

// Set selection
const selectedSetIds = ref<Set<number>>(new Set())

function toggleSetSelection(setId: number) {
  const s = new Set(selectedSetIds.value)
  if (s.has(setId)) s.delete(setId)
  else s.add(setId)
  selectedSetIds.value = s
}

function selectAllSets() {
  selectedSetIds.value = new Set(filteredSets.value.map(s => s.id))
}

function deselectAllSets() {
  selectedSetIds.value = new Set()
}

// Summary filters
const summaryPrizeFilter = ref('')
const selectedTagIds = ref<Set<number>>(new Set()) // id=0 means "no tag"

function toggleTagFilter(tagId: number) {
  const s = new Set(selectedTagIds.value)
  if (s.has(tagId)) s.delete(tagId)
  else s.add(tagId)
  selectedTagIds.value = s
}

function selectAllTags() {
  const ids = new Set(allTags.value.map(t => t.id))
  ids.add(0)
  selectedTagIds.value = ids
}

function deselectAllTags() {
  selectedTagIds.value = new Set()
}

// All unique tags from summary rolls
const allTags = computed(() => {
  const map = new Map<number, { id: number; name: string; color: string }>()
  for (const roll of summaryRolls.value) {
    if (roll.tag && !map.has(roll.tag.id)) {
      map.set(roll.tag.id, roll.tag)
    }
  }
  return Array.from(map.values()).sort((a, b) => a.name.localeCompare(b.name))
})

// Summary: rolls from selected sets, excluding loses
const summaryRolls = computed(() => {
  const rolls: AdminGachaRollDetail[] = []
  for (const set of filteredSets.value) {
    if (!selectedSetIds.value.has(set.id)) continue
    for (const roll of set.rolls) {
      if (roll.is_lose) continue
      rolls.push(roll)
    }
  }
  return rolls
})

// Filter predicate for summary
function matchesSummaryFilters(roll: { prize_name: string; tag: { id: number } | null }): boolean {
  if (summaryPrizeFilter.value.trim()) {
    if (!roll.prize_name.toLowerCase().includes(summaryPrizeFilter.value.toLowerCase())) return false
  }
  if (selectedTagIds.value.size > 0) {
    const tagId = roll.tag?.id ?? 0
    if (!selectedTagIds.value.has(tagId)) return false
  }
  return true
}

// Prize totals (unfiltered)
interface PrizeTotal {
  prize_name: string
  tag: { id: number; name: string; color: string } | null
  total_count: number
  winner_count: number
}

const prizeTotals = computed<PrizeTotal[]>(() => {
  const map = new Map<string, { count: number; targets: Set<string>; tag: PrizeTotal['tag'] }>()
  for (const roll of summaryRolls.value) {
    const existing = map.get(roll.prize_name)
    if (existing) {
      existing.count++
      existing.targets.add(roll.target_name)
    } else {
      map.set(roll.prize_name, { count: 1, targets: new Set([roll.target_name]), tag: roll.tag || null })
    }
  }
  return Array.from(map.entries())
    .map(([prize_name, data]) => ({
      prize_name,
      tag: data.tag,
      total_count: data.count,
      winner_count: data.targets.size,
    }))
    .sort((a, b) => b.total_count - a.total_count)
})

// Filtered prize totals
const filteredPrizeTotals = computed(() =>
  prizeTotals.value.filter(p => matchesSummaryFilters(p))
)

// Unique winner count (filtered)
const filteredUniqueWinnerCount = computed(() => {
  const names = new Set<string>()
  for (const roll of summaryRolls.value) {
    if (matchesSummaryFilters(roll)) names.add(roll.target_name)
  }
  return names.size
})

// Target aggregation (unfiltered)
interface TargetPrize {
  prize_name: string
  tag: { id: number; name: string; color: string } | null
  count: number
}

interface TargetAgg {
  target_name: string
  total_count: number
  prizes: TargetPrize[]
}

const targetAggregation = computed<TargetAgg[]>(() => {
  const targetMap = new Map<string, Map<string, { count: number; tag: TargetPrize['tag'] }>>()
  for (const roll of summaryRolls.value) {
    if (!matchesSummaryFilters(roll)) continue
    let prizeMap = targetMap.get(roll.target_name)
    if (!prizeMap) {
      prizeMap = new Map()
      targetMap.set(roll.target_name, prizeMap)
    }
    const existing = prizeMap.get(roll.prize_name)
    if (existing) {
      existing.count++
    } else {
      prizeMap.set(roll.prize_name, { count: 1, tag: roll.tag || null })
    }
  }
  return Array.from(targetMap.entries())
    .map(([target_name, prizeMap]) => {
      const prizes = Array.from(prizeMap.entries())
        .map(([prize_name, data]) => ({ prize_name, tag: data.tag, count: data.count }))
        .sort((a, b) => b.count - a.count)
      return {
        target_name,
        total_count: prizes.reduce((s, p) => s + p.count, 0),
        prizes,
      }
    })
    .sort((a, b) => a.target_name.localeCompare(b.target_name, 'ja'))
})

// Alias for template
const filteredTargetAggregation = targetAggregation

// CSV download with target-wise detail + prize totals
function downloadCSV() {
  const rows: string[] = []

  // Section 1: Target-wise detail
  rows.push('--- 対象者別明細 ---')
  rows.push('対象者,景品名,タグ,個数')
  for (const target of filteredTargetAggregation.value) {
    for (const prize of target.prizes) {
      const tagLabel = prize.tag?.name ?? ''
      rows.push(`"${target.target_name}","${prize.prize_name}","${tagLabel}",${prize.count}`)
    }
  }

  rows.push('')

  // Section 2: Prize totals
  rows.push('--- 景品別集計 ---')
  rows.push('景品名,タグ,総個数,当選者数')
  for (const prize of filteredPrizeTotals.value) {
    const tagLabel = prize.tag?.name ?? ''
    rows.push(`"${prize.prize_name}","${tagLabel}",${prize.total_count},${prize.winner_count}`)
  }

  const bom = '\uFEFF'
  const blob = new Blob([bom + rows.join('\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `gacha_summary_${new Date().toISOString().slice(0, 10)}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(() => {
  loadHistory()
})
</script>
