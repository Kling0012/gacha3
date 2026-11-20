<template>
  <div class="min-h-screen bg-gray-100">
    <!-- Hamburger Menu Button (Mobile) -->
    <button
      @click="showSidebar = !showSidebar"
      class="lg:hidden fixed top-4 left-4 z-50 p-2 bg-white rounded-lg shadow-md hover:bg-gray-50"
    >
      <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path v-if="!showSidebar" stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16"/>
        <path v-else stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/>
      </svg>
    </button>

    <!-- Sidebar Overlay (Mobile) -->
    <div
      v-if="showSidebar"
      @click="showSidebar = false"
      class="lg:hidden fixed inset-0 bg-black bg-opacity-50 z-30"
    ></div>

    <!-- Sidebar (TOC) -->
    <aside
      class="fixed top-0 left-0 h-full bg-white shadow-lg z-40 w-72 transform transition-transform duration-300 overflow-y-auto"
      :class="showSidebar ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'"
    >
      <div class="p-4 border-b border-gray-200">
        <h2 class="font-bold text-gray-900">📁 目次</h2>
      </div>
      <nav class="p-2">
        <!-- Files tab TOC -->
        <template v-if="activeTab === 'files'">
          <!-- Common Group Link -->
          <a
            v-if="hasCommonFiles"
            href="#common-group"
            @click.prevent="jumpTo('common-group')"
            class="flex items-center gap-2 px-3 py-2 rounded-lg hover:bg-gray-100 transition-colors"
            :class="activeSection === 'common-group' ? 'bg-blue-50 text-blue-700' : 'text-gray-700'"
            :aria-current="activeSection === 'common-group' ? 'location' : undefined"
          >
            <span class="text-lg">📦</span>
            <span class="font-medium">共通グループ</span>
            <span class="ml-auto text-xs text-gray-400">({{ commonFilesCount + commonTextCount }})</span>
          </a>

          <!-- Text Entries Link -->
          <a
            v-if="filteredTextEntries.length > 0"
            href="#text-entries"
            @click.prevent="jumpTo('text-entries')"
            class="flex items-center gap-2 px-3 py-2 rounded-lg hover:bg-gray-100 transition-colors"
            :class="activeSection === 'text-entries' ? 'bg-blue-50 text-blue-700' : 'text-gray-700'"
            :aria-current="activeSection === 'text-entries' ? 'location' : undefined"
          >
            <span class="text-lg">🔗</span>
            <span class="font-medium">テキスト景品</span>
            <span class="ml-auto text-xs text-gray-400">({{ filteredTextEntries.length }})</span>
          </a>

          <!-- Gacha Sets (follows search/set filter) -->
          <a
            v-for="gs in filteredGachaSets"
            :key="gs.id"
            :href="`#gacha-set-${gs.id}`"
            @click.prevent="jumpTo(`gacha-set-${gs.id}`)"
            class="flex items-center gap-2 px-3 py-2 rounded-lg hover:bg-gray-100 transition-colors"
            :class="activeSection === `gacha-set-${gs.id}` ? 'bg-blue-50 text-blue-700' : 'text-gray-700'"
            :aria-current="activeSection === `gacha-set-${gs.id}` ? 'location' : undefined"
          >
            <span class="text-lg">🎰</span>
            <span class="font-medium truncate">{{ gs.name }}</span>
            <span class="ml-auto text-xs text-gray-400">({{ gs.files.length }})</span>
          </a>

          <!-- Empty hint -->
          <p v-if="sectionIds.length === 0" class="px-3 py-2 text-xs text-gray-400">
            表示する景品がありません
          </p>
        </template>

        <!-- History tab TOC -->
        <template v-else>
          <!-- History Sets -->
          <a
            v-for="set in historyData?.sets ?? []"
            :key="set.gacha_set_id"
            :href="`#history-set-${set.gacha_set_id}`"
            @click.prevent="jumpTo(`history-set-${set.gacha_set_id}`)"
            class="flex items-center gap-2 px-3 py-2 rounded-lg hover:bg-gray-100 transition-colors"
            :class="activeSection === `history-set-${set.gacha_set_id}` ? 'bg-blue-50 text-blue-700' : 'text-gray-700'"
            :aria-current="activeSection === `history-set-${set.gacha_set_id}` ? 'location' : undefined"
          >
            <span class="text-lg">🎰</span>
            <span class="font-medium truncate">{{ set.gacha_set_name }}</span>
            <span class="ml-auto text-xs text-gray-400">({{ set.total_rolls }})</span>
          </a>

          <!-- Empty hint -->
          <p v-if="!historyData || historyData.sets.length === 0" class="px-3 py-2 text-xs text-gray-400">
            抽選履歴はありません
          </p>
        </template>
      </nav>
    </aside>

    <!-- Main Content -->
    <div class="lg:ml-72">
      <div class="max-w-4xl mx-auto py-8 px-4">
        <!-- Loading -->
        <div v-if="loading" class="flex justify-center items-center py-20">
          <div class="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
        </div>

        <!-- Error -->
        <div v-else-if="error" class="bg-white rounded-lg shadow p-8 text-center">
          <div class="text-red-500 text-6xl mb-4">⚠️</div>
          <h1 class="text-xl font-bold text-gray-900 mb-2">エラーが発生しました</h1>
          <p class="text-gray-600">{{ error }}</p>
        </div>

        <!-- Archived -->
        <div v-else-if="dlPage?.is_archived" class="bg-white rounded-lg shadow p-8 text-center">
          <div class="text-yellow-500 text-6xl mb-4">📦</div>
          <h1 class="text-xl font-bold text-gray-900 mb-2">このリンクは無効化されています</h1>
          <p class="text-gray-600 break-all">{{ dlPage.target_name }}</p>
        </div>

        <!-- Main View -->
        <div v-else-if="dlPage" class="space-y-6">

          <!-- Header -->
          <div class="bg-white rounded-lg shadow p-6">
            <h1 class="text-2xl font-bold text-gray-900 mb-1 break-all">
              {{ dlPage.target_name }} さんのページ
            </h1>
            <p class="text-gray-500 text-sm">
              ファイル景品: {{ dlPage.total_files }}個 ({{ formatFileSize(dlPage.total_size) }})
              <span v-if="dlPage.text_entries?.length || dlPage.common_text_entries?.length" class="ml-2">
                · テキスト景品: {{ (dlPage.text_entries?.length || 0) + (dlPage.common_text_entries?.length || 0) }}件
              </span>
            </p>
          </div>

          <!-- Tabs -->
          <div class="bg-white rounded-lg shadow">
            <div class="flex border-b border-gray-200">
              <button
                @click="activeTab = 'files'"
                class="flex-1 px-4 py-3 text-sm font-medium transition-colors"
                :class="activeTab === 'files' ? 'text-blue-600 border-b-2 border-blue-600 bg-blue-50' : 'text-gray-500 hover:text-gray-700'"
              >
                📦 当選景品
              </button>
              <button
                @click="activeTab = 'history'"
                class="flex-1 px-4 py-3 text-sm font-medium transition-colors"
                :class="activeTab === 'history' ? 'text-blue-600 border-b-2 border-blue-600 bg-blue-50' : 'text-gray-500 hover:text-gray-700'"
              >
                🎰 抽選履歴
              </button>
            </div>
          </div>

          <!-- History Tab Content -->
          <div v-if="activeTab === 'history'" class="space-y-4">
            <!-- Loading -->
            <div v-if="historyLoading" class="flex justify-center items-center py-20 bg-white rounded-lg shadow">
              <div class="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
            </div>
            
            <!-- No history -->
            <div v-else-if="!historyData || historyData.sets.length === 0" class="bg-white rounded-lg shadow p-8 text-center text-gray-500">
              <div class="text-4xl mb-2">🎰</div>
              まだ抽選履歴はありません
            </div>
            
            <!-- History List -->
            <div v-else v-for="set in historyData.sets" :key="set.gacha_set_id" :id="`history-set-${set.gacha_set_id}`" tabindex="-1" class="bg-white rounded-lg shadow overflow-hidden scroll-mt-2">
              <!-- Set Header (collapsible) -->
              <div
                @click="toggleHistorySet(set.gacha_set_id)"
                class="px-4 py-3 border-b border-gray-200 bg-gray-50 flex items-center justify-between gap-3 cursor-pointer select-none hover:bg-gray-100 transition-colors"
              >
                <div class="min-w-0 flex items-center gap-2">
                  <span class="text-gray-400 text-xs transition-transform duration-150" :class="{ 'rotate-[-90deg]': collapsedHistorySets.has(set.gacha_set_id) }">▼</span>
                  <div class="min-w-0">
                    <h3 class="font-semibold text-gray-900 truncate">🎰 {{ set.gacha_set_name }}</h3>
                    <p class="text-xs text-gray-500 mt-0.5">
                      全{{ set.total_rolls }}回 · 
                      <span class="text-green-600">当たり{{ set.wins }}</span> / 
                      <span class="text-red-500">ハズレ{{ set.loses }}</span>
                      <span v-if="set.pity_count > 0" class="text-yellow-600 ml-1">· 天井{{ set.pity_count }}</span>
                    </p>
                  </div>
                </div>
              </div>
              
              <!-- Roll List (collapsible) -->
              <ul v-if="!collapsedHistorySets.has(set.gacha_set_id)" class="divide-y divide-gray-100">
                <li v-for="roll in set.rolls" :key="roll.roll_number" class="px-4 py-2 flex items-center justify-between">
                  <div class="flex items-center gap-3">
                    <span class="text-xs text-gray-400 w-8">#{{ roll.roll_number }}</span>
                    <span v-if="roll.is_pity" class="text-lg" title="天井">⭐</span>
                    <span v-else-if="roll.is_lose" class="text-lg" title="ハズレ">❌</span>
                    <span v-else class="text-lg" title="当たり">✅</span>
                    <span class="text-sm" :class="roll.is_lose ? 'text-gray-500' : 'text-gray-900 font-medium'">
                      {{ roll.prize_name }}
                    </span>
                  </div>
                  <span class="text-xs text-gray-400">{{ formatDateTime(roll.rolled_at) }}</span>
                </li>
              </ul>
            </div>
          </div>

          <!-- Files Tab Content -->
          <template v-if="activeTab === 'files'">

        <!-- Search & Filter Bar -->
        <div v-if="dlPage.files.length > 0" class="bg-white rounded-lg shadow p-4 flex flex-col sm:flex-row gap-3">
          <div class="relative flex-1">
            <span class="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400">🔍</span>
            <input
              v-model="searchQuery"
              type="text"
              placeholder="ファイル名で検索..."
              class="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          <select
            v-model="filterSetId"
            class="py-2 px-3 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white"
          >
            <option value="">すべてのガチャセット</option>
            <option v-for="gs in gachaSets" :key="gs.id" :value="gs.id">
              {{ gs.name }}
            </option>
          </select>
          <button
            @click="triggerDownload()"
            :disabled="downloadingId === 'all'"
            class="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-sm font-semibold rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap"
          >
            <svg v-if="downloadingId === 'all'" class="animate-spin h-4 w-4" fill="none" viewBox="0 0 24 24">
              <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
              <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
            </svg>
            <span>⬇ 全てDL (ZIP)</span>
          </button>
        </div>

        <!-- Common Files Group (not from gacha) -->
        <div
          v-if="hasCommonFiles"
          id="common-group"
          tabindex="-1"
          class="bg-white rounded-lg shadow overflow-hidden border-2 border-green-200 scroll-mt-2"
        >
          <!-- Set Header -->
          <div class="px-4 py-3 border-b border-green-200 bg-green-50 flex items-center justify-between gap-3">
            <div class="min-w-0 flex items-center gap-2">
              <span class="text-green-600 text-xs">▼</span>
              <div class="min-w-0">
                <h3 class="font-semibold text-gray-900 truncate">📦 共通グループ</h3>
                <p class="text-xs text-gray-500 mt-0.5">{{ commonFilesCount + commonTextCount }}アイテム · {{ formatFileSize(commonTotalSize) }}</p>
              </div>
            </div>
            <button
              v-if="commonFilesCount > 0"
              @click.stop="triggerDownload()"
              :disabled="downloadingId === 'all'"
              class="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-green-50 text-green-700 rounded-lg hover:bg-green-100 disabled:opacity-50 disabled:cursor-not-allowed border border-green-200 flex-shrink-0"
            >
              <svg v-if="downloadingId === 'all'" class="animate-spin h-3 w-3" fill="none" viewBox="0 0 24 24">
                <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
                <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
              </svg>
              <span>⬇ DL (ZIP)</span>
            </button>
          </div>

          <!-- Common Text Entries -->
          <div v-if="dlPage.common_text_entries && dlPage.common_text_entries.length > 0">
            <table class="w-full text-sm">
              <thead class="bg-gray-50">
                <tr>
                  <th class="px-4 py-2 text-left font-medium text-gray-500">景品名</th>
                  <th class="px-4 py-2 text-left font-medium text-gray-500">内容</th>
                  <th class="px-4 py-2 text-left font-medium text-gray-500 hidden sm:table-cell">追加日</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-gray-100">
                <tr v-for="entry in dlPage.common_text_entries" :key="entry.id" class="hover:bg-gray-50">
                  <td class="px-4 py-3 font-medium text-gray-900 max-w-xs"><span class="block truncate" :title="entry.original_name">{{ entry.original_name }}</span></td>
                  <td class="px-4 py-3 max-w-xs">
                    <a
                      v-if="/^https?:\/\//i.test(entry.text_content)"
                      :href="entry.text_content"
                      target="_blank"
                      rel="noopener noreferrer"
                      class="text-blue-600 hover:underline break-all"
                    >{{ entry.text_content }}</a>
                    <span v-else class="text-gray-700 break-all">{{ entry.text_content }}</span>
                  </td>
                  <td class="px-4 py-3 text-gray-500 hidden sm:table-cell">{{ formatDateTime(entry.added_at || entry.won_at) }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Common Files List -->
          <ul class="divide-y divide-gray-100">
            <li
              v-for="file in dlPage.common_files"
              :key="file.id"
              class="px-4 py-3 hover:bg-gray-50 flex items-center justify-between gap-3"
            >
              <div class="min-w-0">
                <p class="font-medium text-gray-900 truncate">{{ file.original_name }}</p>
                <p class="text-xs text-gray-400 mt-0.5">{{ formatFileSize(file.file_size) }} · 追加日: {{ formatDateTime(file.added_at) }}</p>
              </div>
              <div class="flex items-center gap-2 flex-shrink-0">
                <span class="text-xl">{{ fileIcon(file.mime_type) }}</span>
                <a
                  :href="singleFileUrl(file.id)"
                  class="inline-flex items-center px-2 py-1 text-xs font-medium text-blue-700 bg-blue-50 rounded hover:bg-blue-100 border border-blue-200"
                  download
                >⬇</a>
              </div>
            </li>
          </ul>
        </div>

        <!-- Text Entries (shown always, not in ZIP) -->
        <div v-if="filteredTextEntries.length > 0" id="text-entries" tabindex="-1" class="bg-white rounded-lg shadow overflow-hidden scroll-mt-2">
          <div class="px-4 py-3 border-b border-gray-200 flex items-center justify-between">
            <div class="flex items-center gap-2">
              <span class="text-lg">🔗</span>
              <h2 class="font-semibold text-gray-900">テキスト景品</h2>
              <span class="text-xs bg-gray-100 text-gray-500 px-2 py-0.5 rounded-full">ZIPには含まれません</span>
            </div>
            <span class="text-sm text-gray-500">{{ filteredTextEntries.length }}件</span>
          </div>
          <table class="w-full text-sm">
            <thead class="bg-gray-50">
              <tr>
                <th class="px-4 py-2 text-left font-medium text-gray-500">景品名</th>
                <th class="px-4 py-2 text-left font-medium text-gray-500">内容</th>
                <th class="px-4 py-2 text-left font-medium text-gray-500 hidden sm:table-cell">ガチャセット</th>
                <th class="px-4 py-2 text-left font-medium text-gray-500 hidden sm:table-cell">当選日</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100">
              <tr v-for="entry in filteredTextEntries" :key="entry.id" class="hover:bg-gray-50">
                <td class="px-4 py-3 font-medium text-gray-900 max-w-xs"><span class="block truncate" :title="entry.original_name">{{ entry.original_name }}</span></td>
                <td class="px-4 py-3 max-w-xs">
                  <a
                    v-if="entry.text_content && /^https?:\/\//i.test(entry.text_content)"
                    :href="entry.text_content"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="text-blue-600 hover:underline break-all"
                  >{{ entry.text_content }}</a>
                  <span v-else class="text-gray-700 break-all">{{ entry.text_content }}</span>
                </td>
                <td class="px-4 py-3 text-gray-500 hidden sm:table-cell max-w-xs"><span class="block truncate" :title="entry.gacha_set_name ?? undefined">{{ entry.gacha_set_name }}</span></td>
                <td class="px-4 py-3 text-gray-500 hidden sm:table-cell">{{ formatDate(entry.won_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- No files after filter -->
        <div v-if="dlPage.files.length === 0" class="bg-white rounded-lg shadow p-8 text-center text-gray-500">
          まだ当選したファイルはありません
        </div>
        <div v-else-if="filteredGachaSets.length === 0" class="bg-white rounded-lg shadow p-8 text-center text-gray-500">
          条件に一致するファイルがありません
        </div>

        <!-- Files grouped by gacha set -->
        <div
          v-for="gs in filteredGachaSets"
          :key="gs.id"
          :id="`gacha-set-${gs.id}`"
          tabindex="-1"
          class="bg-white rounded-lg shadow overflow-hidden scroll-mt-2"
        >
          <!-- Set Header (collapsible) -->
          <div
            class="px-4 py-3 border-b border-gray-200 bg-gray-50 flex items-center justify-between gap-3 cursor-pointer select-none"
            @click="toggleSet(gs.id)"
          >
            <div class="min-w-0 flex items-center gap-2">
              <span class="text-gray-400 text-xs transition-transform duration-150" :class="{ 'rotate-[-90deg]': collapsedSets.has(gs.id) }">▼</span>
              <div class="min-w-0">
                <h3 class="font-semibold text-gray-900 truncate" :title="gs.name ?? undefined">🎰 {{ gs.name }}</h3>
                <p class="text-xs text-gray-500 mt-0.5">{{ gs.files.length }}ファイル · {{ formatFileSize(gs.totalSize) }}</p>
              </div>
            </div>
            <button
              @click.stop="triggerDownload(gs.id)"
              :disabled="downloadingId === gs.id"
              class="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-blue-50 text-blue-700 rounded-lg hover:bg-blue-100 disabled:opacity-50 disabled:cursor-not-allowed border border-blue-200 flex-shrink-0"
            >
              <svg v-if="downloadingId === gs.id" class="animate-spin h-3 w-3" fill="none" viewBox="0 0 24 24">
                <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"/>
                <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
              </svg>
              <span>⬇ このセットをDL</span>
            </button>
          </div>

          <!-- Collapsed content -->
          <div v-if="!collapsedSets.has(gs.id)">
            <!-- Per-tag groups -->
            <div v-for="tg in gs.tags" :key="tg.id ?? 'no-tag'">
              <!-- Tag header (only show if multiple tags exist) -->
              <div
                v-if="gs.tags.length > 1"
                class="px-4 py-1.5 bg-gray-50 border-b border-gray-100 flex items-center gap-2"
              >
                <span
                  v-if="tg.name"
                  class="text-xs font-medium px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-700"
                >
                  {{ tg.name }}
                </span>
                <span v-else class="text-xs text-gray-400">タグなし</span>
                <span class="text-xs text-gray-400">{{ tg.files.length }}件</span>
              </div>
              <!-- File list for this tag -->
              <ul class="divide-y divide-gray-100">
                <li
                  v-for="file in tg.files"
                  :key="file.id"
                  class="px-4 py-3 hover:bg-gray-50 flex items-center justify-between gap-3"
                >
                  <div class="min-w-0">
                    <p class="font-medium text-gray-900 truncate">{{ file.original_name }}</p>
                    <p class="text-xs text-gray-400 mt-0.5">{{ formatFileSize(file.file_size) }} · {{ formatDate(file.won_at) }}</p>
                  </div>
                  <div class="flex items-center gap-2 flex-shrink-0">
                    <span class="text-xl">{{ fileIcon(file.mime_type) }}</span>
                    <a
                      :href="singleFileUrl(file.id)"
                      class="inline-flex items-center px-2 py-1 text-xs font-medium text-blue-700 bg-blue-50 rounded hover:bg-blue-100 border border-blue-200"
                      download
                    >⬇</a>
                  </div>
                </li>
              </ul>
            </div>
          </div>
        </div>
          </template>

      </div>
    </div>
  </div>
</div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { targetsApi } from '@/api'
import type { TargetDLPage, TargetDLFile, TargetDLTextEntry, GachaHistoryResponse } from '@/types'

const route = useRoute()
const dlToken = route.params.dlToken as string

const loading = ref(true)
const error = ref<string | null>(null)
const showSidebar = ref(false)
const downloadingId = ref<number | 'all' | null>(null)
const dlPage = ref<TargetDLPage | null>(null)

// Tab state
const activeTab = ref<'files' | 'history'>('files')
const historyLoading = ref(false)
const historyData = ref<GachaHistoryResponse | null>(null)

const searchQuery = ref('')
const filterSetId = ref<number | ''>('')

// Collapsed gacha sets (for files tab)
const collapsedSets = ref<Set<number>>(new Set())
function toggleSet(setId: number) {
  const s = new Set(collapsedSets.value)
  if (s.has(setId)) s.delete(setId)
  else s.add(setId)
  collapsedSets.value = s
}

// Collapsed history sets (for history tab)
const collapsedHistorySets = ref<Set<number>>(new Set())
function toggleHistorySet(setId: number) {
  const s = new Set(collapsedHistorySets.value)
  if (s.has(setId)) s.delete(setId)
  else s.add(setId)
  collapsedHistorySets.value = s
}

// ---------- Derived: unique gacha sets ----------
interface TagGroup {
  id: number | null
  name: string | null
  files: TargetDLFile[]
}

interface GachaSetGroup {
  id: number
  name: string | null
  files: TargetDLFile[]
  totalSize: number
  tags: TagGroup[]
}

const gachaSets = computed<GachaSetGroup[]>(() => {
  if (!dlPage.value) return []
  const map = new Map<number | null, GachaSetGroup>()
  // Only process TargetDLFile (text entries don't have file_size)
  const filesOnly = dlPage.value.files.filter((f): f is TargetDLFile => 'file_size' in f)
  for (const f of filesOnly) {
    if (!map.has(f.gacha_set_id)) {
      map.set(f.gacha_set_id, { id: f.gacha_set_id ?? 0, name: f.gacha_set_name ?? 'Unknown', files: [], totalSize: 0, tags: [] })
    }
    const gs = map.get(f.gacha_set_id)!
    gs.files.push(f)
  }
  // Build tag groups within each gacha set
  for (const gs of map.values()) {
    // セット欄の合計はセット内でユニークなファイル基準にする（セット別zipの実サイズと
    // 一致させる。同一ファイルを別タグで獲得してもzipには1回しか入らないため）
    gs.totalSize = [...new Map(gs.files.map((f) => [f.id, f.file_size])).values()]
      .reduce((sum, size) => sum + size, 0)

    const tagMap = new Map<number | null, TagGroup>()
    for (const f of gs.files) {
      const key = f.tag_id ?? null
      if (!tagMap.has(key)) {
        tagMap.set(key, { id: f.tag_id, name: f.tag_name, files: [] })
      }
      tagMap.get(key)!.files.push(f)
    }
    // Sort: tags with id first (sorted by id), then null tag last
    gs.tags = Array.from(tagMap.values()).sort((a, b) => {
      if (a.id === null) return 1
      if (b.id === null) return -1
      return a.id! - b.id!
    })
  }
  return Array.from(map.values())
})

// Common files computed
const hasCommonFiles = computed(() => {
  if (!dlPage.value) return false
  return (dlPage.value.common_files?.length > 0) || (dlPage.value.common_text_entries?.length > 0)
})

const commonFilesCount = computed(() => dlPage.value?.common_files?.length || 0)
const commonTextCount = computed(() => dlPage.value?.common_text_entries?.length || 0)
const commonTotalSize = computed(() => {
  if (!dlPage.value?.common_files) return 0
  return dlPage.value.common_files.reduce((sum, f) => sum + f.file_size, 0)
})

// gacha sets filtered by search/set filter (for file section)
const filteredGachaSets = computed<GachaSetGroup[]>(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return gachaSets.value
    .filter(gs => filterSetId.value === '' || gs.id === filterSetId.value)
    .map(gs => {
      const filteredFiles = gs.files.filter(f => !q || f.original_name.toLowerCase().includes(q))
      // Re-compute tag groups based on filtered files
      const tagMap = new Map<number | null, TagGroup>()
      for (const f of filteredFiles) {
        const key = f.tag_id ?? null
        if (!tagMap.has(key)) tagMap.set(key, { id: f.tag_id, name: f.tag_name, files: [] })
        tagMap.get(key)!.files.push(f)
      }
      const tags = Array.from(tagMap.values()).sort((a, b) => {
        if (a.id === null) return 1
        if (b.id === null) return -1
        return a.id - b.id
      })
      return { ...gs, files: filteredFiles, tags }
    })
    .filter(gs => gs.files.length > 0)
})

// text entries filtered by set filter
const filteredTextEntries = computed<TargetDLTextEntry[]>(() => {
  if (!dlPage.value?.text_entries) return []
  return dlPage.value.text_entries.filter(
    t => filterSetId.value === '' || t.gacha_set_id === filterSetId.value
  )
})

// Anchor ids the TOC sidebar exposes for the current tab. Single source of
// truth shared with the scrollspy observer so the TOC never links to an
// off-screen/empty section.
const sectionIds = computed<string[]>(() => {
  if (activeTab.value !== 'files') {
    return historyData.value?.sets.map(s => `history-set-${s.gacha_set_id}`) ?? []
  }
  const ids: string[] = []
  if (hasCommonFiles.value) ids.push('common-group')
  if (filteredTextEntries.value.length > 0) ids.push('text-entries')
  ids.push(...filteredGachaSets.value.map(gs => `gacha-set-${gs.id}`))
  return ids
})

// Active section highlighted by the scrollspy observer.
const activeSection = ref<string | null>(null)

let observer: IntersectionObserver | null = null
// Suppresses scrollspy updates during a programmatic smooth scroll so the
// destination highlight isn't briefly overwritten by sections passed en route.
let jumpLock = false
let unlockTimer = 0

// Choose the section nearest the viewport's top edge. Falls back to the last
// section scrolled past, so short/collapsed sections and the very bottom of
// the page still highlight (not only sections sitting in the top band).
function pickActive(): string | null {
  let best: { id: string; top: number } | null = null
  for (const id of sectionIds.value) {
    const el = document.getElementById(id)
    if (!el) continue
    const top = el.getBoundingClientRect().top
    if (best === null) {
      best = { id, top }
    } else if (top >= 0) {
      // Prefer the topmost section at/below the top edge.
      if (best.top < 0 || top < best.top) best = { id, top }
    } else if (best.top < 0 && top > best.top) {
      // Everything scrolled past — keep the closest one above the edge.
      best = { id, top }
    }
  }
  return best ? best.id : null
}

// (Re)build the IntersectionObserver over the current tab's sections.
// Idempotent — disconnect first so tab/filter/data changes never double-observe.
function rebuildObserver() {
  observer?.disconnect()
  if (sectionIds.value.length === 0) {
    activeSection.value = null
    observer = null
    return
  }
  observer = new IntersectionObserver(
    () => {
      if (jumpLock) return
      activeSection.value = pickActive()
    },
    { rootMargin: '0px 0px -60% 0px', threshold: 0 },
  )
  for (const id of sectionIds.value) {
    const el = document.getElementById(id)
    if (el) observer.observe(el)
  }
  // Resolve the initial highlight without waiting for the first scroll.
  activeSection.value = pickActive()
}

// Jump to a section from the TOC: move focus for keyboard/SR users, smooth
// scroll, close the mobile sidebar, highlight now, then briefly hold that
// highlight against scrollspy updates fired while passing other sections.
function jumpTo(id: string) {
  const el = document.getElementById(id) as HTMLElement | null
  if (!el) return
  el.focus({ preventScroll: true })
  el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  showSidebar.value = false
  activeSection.value = id
  jumpLock = true
  window.clearTimeout(unlockTimer)
  unlockTimer = window.setTimeout(() => {
    jumpLock = false
  }, 700)
}

// ---------- Data load ----------
async function loadData() {
  try {
    loading.value = true
    error.value = null
    dlPage.value = await targetsApi.getDLPage(dlToken)
  } catch (e: any) {
    error.value = e.response?.data?.detail || 'データの読み込みに失敗しました'
  } finally {
    loading.value = false
  }
}

// ---------- History load ----------
async function loadHistory() {
  if (historyData.value) return // already loaded
  try {
    historyLoading.value = true
    historyData.value = await targetsApi.getGachaHistory(dlToken)
  } catch (e: any) {
    console.error('Failed to load gacha history:', e)
  } finally {
    historyLoading.value = false
  }
}

// Load history when tab switches, then refresh the scrollspy for the new tab
watch(activeTab, async (newTab) => {
  if (newTab === 'history') {
    await loadHistory()
  }
  activeSection.value = null
  await nextTick()
  rebuildObserver()
})

// Rebuild the observer whenever the visible sections change (filter/search/data load)
watch(sectionIds, rebuildObserver, { flush: 'post' })

// ---------- Download ----------
async function triggerDownload(gachaSetId?: number) {
  const id = gachaSetId ?? 'all'
  downloadingId.value = id
  try {
    const url = targetsApi.getDownloadUrl(dlToken, gachaSetId)
    const link = document.createElement('a')
    link.href = url
    const baseName = dlPage.value?.target_name || 'download'
    link.download = gachaSetId
      ? `${baseName}_set${gachaSetId}_prizes.zip`
      : `${baseName}_prizes.zip`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
  } finally {
    downloadingId.value = null
  }
}

// ---------- Helpers ----------
function formatFileSize(bytes: number): string {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
}

function formatDate(dateStr: string | null): string {
  if (!dateStr) return '-'
  return new Date(dateStr).toLocaleDateString('ja-JP', { year: 'numeric', month: 'short', day: 'numeric' })
}

function formatDateTime(dateStr: string | null): string {
  if (!dateStr) return '-'
  return new Date(dateStr).toLocaleString('ja-JP', { 
    year: 'numeric', 
    month: 'short', 
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}

function fileIcon(mime: string | null): string {
  if (!mime) return '📄'
  if (mime.startsWith('image/')) return '🖼️'
  if (mime.startsWith('video/')) return '🎬'
  if (mime.startsWith('audio/')) return '🎵'
  if (mime.includes('pdf')) return '📕'
  if (mime.includes('zip') || mime.includes('compressed')) return '🗜️'
  return '📄'
}

function singleFileUrl(fileId: number): string {
  return `/api/download/${dlToken}/file/${fileId}`
}

onMounted(() => {
  loadData().finally(() => nextTick(rebuildObserver))
})

onUnmounted(() => {
  observer?.disconnect()
  window.clearTimeout(unlockTimer)
})
</script>
