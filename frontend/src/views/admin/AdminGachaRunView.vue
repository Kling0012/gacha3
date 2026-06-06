<script setup lang="ts">
import { computed, onMounted, onActivated, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { gachaApi, targetsApi } from '@/api'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import ErrorMessage from '@/components/common/ErrorMessage.vue'
import Modal from '@/components/common/Modal.vue'
import type { GachaSet, GachaRollResult, Target } from '@/types'

const route = useRoute()
const projectId = Number(route.params.projectId)

const isLoading = ref(true)
const loadError = ref('')
const runError = ref('')

const activeSets = ref<GachaSet[]>([])
const targets = ref<Target[]>([])

const selectedSetId = ref<number | null>(null)
const selectedTargetId = ref<number | null>(null)
const rollCount = ref(1)
const isRolling = ref(false)

const results = ref<GachaRollResult[]>([])
const remainingRolls = ref<number | null>(null)
const exhausted = ref(false)
const isPityTriggered = ref(false)
const isTestMode = ref(false)
const lastRunWasTestMode = ref(false)
const testModeRemainingRolls = ref<number | null>(null)
const testModeExhausted = ref(false)
const stockOutPrizeNames = ref<string[]>([])
const allPrizesOutOfStock = ref(false)
const showStockOutModal = ref(false)

const targetRollCount = ref<number | null>(null)
const isLoadingPity = ref(false)

const selectedSet = computed(() => activeSets.value.find(s => s.id === selectedSetId.value) || null)

// 天井残り回数（対象者ベース）
const pityRemainingRolls = computed(() => {
  if (!selectedSet.value?.pity_enabled || !selectedSet.value?.pity_count) return null
  if (targetRollCount.value === null) return null
  return Math.max(0, selectedSet.value.pity_count - targetRollCount.value)
})

// 今の回数設定で天井が発動するか
const pityWillTriggerOnNext = computed(() => {
  if (pityRemainingRolls.value === null) return false
  return pityRemainingRolls.value === 0 || rollCount.value >= pityRemainingRolls.value
})

const canExecute = computed(() => {
  if (!selectedSetId.value || !selectedTargetId.value || rollCount.value < 1 || rollCount.value > 1000) return false
  if (selectedSet.value?.draw_mode === 'repeatable') return true
  if (selectedSet.value?.draw_mode === 'exhaustible_target') return true
  if (effectiveRemainingRolls.value === null) return true
  // 天井発動で引切型のpoolが空でも引ける
  if (pityWillTriggerOnNext.value && effectiveRemainingRolls.value === 0) return true
  return effectiveRemainingRolls.value > 0 && rollCount.value <= effectiveRemainingRolls.value
})

const setRemainingRolls = computed(() => {
  if (!selectedSet.value) return null
  if (selectedSet.value.draw_mode !== 'exhaustible_set' && selectedSet.value.draw_mode !== 'exhaustible') return null
  return Math.max(0, (selectedSet.value.prizes?.length || 0) - (selectedSet.value.roll_count || 0))
})

const effectiveRemainingRolls = computed(() => {
  if (!selectedSet.value || selectedSet.value.draw_mode === 'repeatable') return null
  return remainingRolls.value ?? setRemainingRolls.value
})

const shouldShowTestProjection = computed(() => isTestMode.value && lastRunWasTestMode.value)

const displayedRemainingRolls = computed(() => {
  if (shouldShowTestProjection.value) return testModeRemainingRolls.value
  return effectiveRemainingRolls.value
})

const lastRunExhausted = computed(() => {
  if (lastRunWasTestMode.value) return testModeExhausted.value
  return exhausted.value
})

const maxRollCount = computed(() => {
  if (selectedSet.value?.draw_mode === 'repeatable') return 1000
  if (selectedSet.value?.draw_mode === 'exhaustible_target') return 1000
  if (effectiveRemainingRolls.value === null) return 100
  return Math.max(0, effectiveRemainingRolls.value)
})

function resetExecutionState() {
  results.value = []
  remainingRolls.value = null
  exhausted.value = false
  isPityTriggered.value = false
  lastRunWasTestMode.value = false
  testModeRemainingRolls.value = null
  testModeExhausted.value = false
  stockOutPrizeNames.value = []
  allPrizesOutOfStock.value = false
  showStockOutModal.value = false
  runError.value = ''
}

async function loadTargetRollCount() {
  if (!selectedSetId.value || !selectedTargetId.value || !selectedSet.value?.pity_enabled) {
    targetRollCount.value = null
    return
  }
  isLoadingPity.value = true
  try {
    const summary = await gachaApi.getTargetSummary(projectId, selectedTargetId.value, selectedSetId.value)
    targetRollCount.value = summary.total_rolls
  } catch {
    targetRollCount.value = null
  } finally {
    isLoadingPity.value = false
  }
}

watch([selectedSetId, selectedTargetId], () => {
  resetExecutionState()
  loadTargetRollCount()
})

function getDrawModeLabel(mode: string | undefined): string {
  if (mode === 'exhaustible_target') return '引切型（対象者ベース）'
  if (mode === 'exhaustible_set' || mode === 'exhaustible') return '引切型（ガチャセットベース）'
  return '反復型'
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

async function loadData() {
  isLoading.value = true
  loadError.value = ''
  resetExecutionState()
  try {
    const [setsRes, targetsRes] = await Promise.all([
      gachaApi.listSets(projectId),
      targetsApi.list(projectId, false),
    ])

    activeSets.value = setsRes.items.filter(s => s.status === 'active')
    targets.value = targetsRes.items

    const querySetId = Number(route.query.setId)
    if (querySetId && activeSets.value.some(s => s.id === querySetId)) {
      selectedSetId.value = querySetId
    } else if (!selectedSetId.value && activeSets.value.length > 0) {
      selectedSetId.value = activeSets.value[0].id
    }

    if (!selectedTargetId.value && targets.value.length > 0) {
      selectedTargetId.value = targets.value[0].id
    }

    // 天井情報を初期ロード
    await loadTargetRollCount()
  } catch (e: any) {
    loadError.value = e.response?.data?.detail || 'データの読み込みに失敗しました'
  } finally {
    isLoading.value = false
  }
}

async function executeRoll() {
  if (!canExecute.value || !selectedSetId.value || !selectedTargetId.value) return

  runError.value = ''
  isRolling.value = true

  try {
    const wasTestMode = isTestMode.value
    stockOutPrizeNames.value = []
    allPrizesOutOfStock.value = false
    showStockOutModal.value = false

    const rollFn = wasTestMode ? gachaApi.testRoll : gachaApi.roll
    const response = await rollFn(projectId, selectedSetId.value, {
      target_id: selectedTargetId.value,
      count: rollCount.value,
    })

    results.value = response.results
    lastRunWasTestMode.value = wasTestMode
    if (wasTestMode) {
      testModeRemainingRolls.value = response.remaining_rolls ?? null
      testModeExhausted.value = response.exhausted
    } else {
      remainingRolls.value = response.remaining_rolls ?? null
      exhausted.value = response.exhausted
      testModeRemainingRolls.value = null
      testModeExhausted.value = false
    }
    isPityTriggered.value = response.is_pity || false
    stockOutPrizeNames.value = response.stock_out_prize_names || []
    allPrizesOutOfStock.value = response.all_prizes_out_of_stock || false

    if (allPrizesOutOfStock.value) {
      const popupMessage = '当たり景品がすべて在庫切れです。在庫を補充してください。'
      runError.value = popupMessage
      showStockOutModal.value = true
    }

    // テストモードではDB上のカウントは変わらないので再取得しない
    if (!wasTestMode) {
      await loadTargetRollCount()
    }
  } catch (e: any) {
    runError.value = e.response?.data?.detail || 'ガチャ実行に失敗しました'
  } finally {
    isRolling.value = false
  }
}

// Group same prizes for aggregated display
interface AggregatedResult {
  prize_id: number
  prize_name: string
  is_lose: boolean
  lose_message: string | null
  is_new: boolean
  is_pity: boolean
  tag: { id: number; name: string; color: string } | null
  count: number
}

function getAggregatedResults(): AggregatedResult[] {
  const map = new Map<string, AggregatedResult>()
  for (const r of results.value) {
    const key = `${r.prize_id}_${r.is_lose}`
    const existing = map.get(key)
    if (existing) {
      existing.count++
    } else {
      map.set(key, {
        prize_id: r.prize_id,
        prize_name: r.prize_name,
        is_lose: r.is_lose,
        lose_message: r.lose_message,
        is_new: r.is_new,
        is_pity: r.is_pity,
        tag: r.tag,
        count: 1,
      })
    }
  }
  return Array.from(map.values())
}

// Group results by tag
interface TagGroup {
  tag: { id: number; name: string; color: string } | null
  items: AggregatedResult[]
}

function getTagGroupedResults(): TagGroup[] {
  const aggregated = getAggregatedResults()
  const groups = new Map<string, TagGroup>()

  for (const item of aggregated) {
    const key = item.tag ? String(item.tag.id) : '__none__'
    if (!groups.has(key)) {
      groups.set(key, { tag: item.tag, items: [] })
    }
    groups.get(key)!.items.push(item)
  }

  // Sort: tagged groups first (by tag name), untagged last
  return Array.from(groups.values()).sort((a, b) => {
    if (!a.tag && !b.tag) return 0
    if (!a.tag) return 1
    if (!b.tag) return -1
    return a.tag.name.localeCompare(b.tag.name)
  })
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
    <div class="flex items-center justify-between mb-6">
      <h1 class="text-2xl font-bold text-gray-900">ガチャ実行</h1>
      <router-link :to="`/projects/${projectId}/admin/gacha`" class="btn btn-secondary">
        ガチャ管理へ戻る
      </router-link>
    </div>

    <LoadingSpinner v-if="isLoading" size="lg" />
    <ErrorMessage v-else-if="loadError" :message="loadError" :on-retry="loadData" />

    <div v-else class="space-y-6">
      <div class="bg-white rounded-lg shadow p-6 space-y-4">
        <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700">有効ガチャセット</label>
            <select v-model.number="selectedSetId" class="mt-1 input w-full">
              <option :value="null">選択してください</option>
              <option v-for="set in activeSets" :key="set.id" :value="set.id">
                {{ set.name }}（{{ getDrawModeLabel(set.draw_mode) }}）
              </option>
            </select>
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700">対象者</label>
            <select v-model.number="selectedTargetId" class="mt-1 input w-full">
              <option :value="null">選択してください</option>
              <option v-for="target in targets" :key="target.id" :value="target.id">
                {{ target.name }}
              </option>
            </select>
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700">回数</label>
            <input
              v-model.number="rollCount"
              type="number"
              min="1"
              :max="maxRollCount"
              class="mt-1 input w-full"
            />
          </div>
        </div>

        <div
          v-if="(selectedSet?.draw_mode === 'exhaustible_set' || selectedSet?.draw_mode === 'exhaustible') && displayedRemainingRolls !== null"
          class="bg-yellow-50 border border-yellow-200 rounded p-3 text-sm text-yellow-800"
        >
          <span v-if="shouldShowTestProjection">
            テスト実行後の想定残り抽選可能回数: {{ displayedRemainingRolls }}回
          </span>
          <span v-else>
            引切型（ガチャセットベース）の残り抽選可能回数: {{ displayedRemainingRolls }}回
          </span>
        </div>

        <div
          v-else-if="selectedSet?.draw_mode === 'exhaustible_target'"
          class="bg-indigo-50 border border-indigo-200 rounded p-3 text-sm text-indigo-800"
        >
          引切型（対象者ベース）: 同じ対象者には同じ景品が再抽選されません。
        </div>

        <!-- 天井情報 -->
        <div
          v-if="selectedSet?.pity_enabled && selectedSet?.pity_count && selectedTargetId"
          :class="[
            'rounded p-3 text-sm flex items-center gap-2',
            pityRemainingRolls === 0
              ? 'bg-purple-100 border border-purple-300 text-purple-900 font-semibold'
              : 'bg-purple-50 border border-purple-200 text-purple-800'
          ]"
        >
          <span>🎰</span>
          <span v-if="isLoadingPity">天井: {{ selectedSet.pity_count }}回（読込中...）</span>
          <span v-else-if="pityRemainingRolls === 0">天井到達！次の実行で残り全景品が付与されます</span>
          <span v-else-if="pityRemainingRolls !== null">
            天井まであと <strong>{{ pityRemainingRolls }}</strong> 回
            <span class="text-xs text-purple-600 ml-1">（{{ targetRollCount }}/{{ selectedSet.pity_count }}回）</span>
          </span>
          <span v-else>天井: {{ selectedSet.pity_count }}回</span>
        </div>

        <div v-if="runError" class="bg-red-50 border border-red-200 rounded p-3 text-sm text-red-700">
          {{ runError }}
        </div>

        <div
          v-if="stockOutPrizeNames.length > 0"
          class="bg-orange-50 border border-orange-200 rounded p-3 text-sm text-orange-800"
        >
          在庫切れ景品: {{ stockOutPrizeNames.join('、') }}
        </div>

        <div class="flex items-center gap-4">
          <button
            @click="executeRoll"
            :disabled="isRolling || !canExecute"
            class="btn btn-primary"
          >
            {{ isRolling ? '実行中...' : (isTestMode ? 'テスト実行' : 'ガチャを実行') }}
          </button>
          <label class="flex items-center gap-2 text-sm">
            <input v-model="isTestMode" type="checkbox" class="w-4 h-4" />
            <span class="text-gray-700">テストモード</span>
            <span class="text-xs text-gray-400">（結果を保存しません）</span>
          </label>
        </div>

        <p v-if="activeSets.length === 0" class="text-sm text-gray-500">
          有効化されたガチャセットがありません。先にガチャ管理で有効化してください。
        </p>
      </div>

      <div v-if="results.length > 0" class="bg-white rounded-lg shadow p-6">
        <div class="flex items-center justify-between mb-3">
          <div class="flex items-center gap-2">
            <h2 class="text-lg font-semibold text-gray-900">実行結果</h2>
            <span v-if="lastRunWasTestMode" class="px-2 py-0.5 text-xs rounded bg-yellow-100 text-yellow-700">テスト</span>
            <span v-if="isPityTriggered" class="px-2 py-0.5 text-xs rounded bg-purple-100 text-purple-700">天井発動</span>
          </div>
          <span class="text-xs text-gray-500">{{ formatDate(new Date().toISOString()) }}</span>
        </div>

        <!-- Tag-grouped aggregated view -->
        <div class="space-y-4">
          <div v-for="group in getTagGroupedResults()" :key="group.tag?.id ?? 'none'" class="space-y-1">
            <div v-if="group.tag" class="flex items-center gap-2 mb-1">
              <span
                class="inline-flex items-center px-2 py-0.5 text-xs rounded-full text-white"
                :style="{ backgroundColor: group.tag.color }"
              >
                {{ group.tag.name }}
              </span>
            </div>
            <div
              v-for="item in group.items"
              :key="`${item.prize_id}-${item.is_lose}`"
              class="text-sm py-1 border-b last:border-b-0 flex items-center gap-2"
            >
              <span v-if="item.is_lose" class="text-gray-500">💀 ハズレ - {{ item.lose_message || '残念...' }}</span>
              <span v-else class="text-green-700">🎁 {{ item.prize_name }}</span>
              <span v-if="item.count > 1" class="text-xs bg-gray-100 text-gray-600 px-1.5 py-0.5 rounded">
                ×{{ item.count }}
              </span>
              <span v-if="!item.is_lose && item.is_new" class="text-xs bg-green-100 text-green-700 px-1.5 py-0.5 rounded">
                NEW
              </span>
              <span v-if="!item.is_lose && !item.is_new" class="text-xs bg-gray-100 text-gray-500 px-1.5 py-0.5 rounded">
                獲得済
              </span>
              <span v-if="item.is_pity" class="text-xs bg-purple-100 text-purple-700 px-1.5 py-0.5 rounded">
                天井
              </span>
            </div>
          </div>
        </div>

        <p v-if="lastRunExhausted" class="text-sm text-orange-700 mt-3">
          {{ lastRunWasTestMode ? 'テスト実行でこの引切型ガチャは引き切る想定です。' : 'この引切型ガチャは引き切りました。' }}
        </p>

        <p v-if="allPrizesOutOfStock" class="text-sm text-red-700 mt-2">
          当たり景品がすべて在庫切れです。
        </p>
      </div>

      <Modal v-model:show="showStockOutModal" title="在庫切れ" size="sm">
        <div class="space-y-4">
          <p class="text-sm text-gray-700">当たり景品がすべて在庫切れです。在庫を補充してください。</p>
          <div v-if="stockOutPrizeNames.length > 0" class="text-xs text-gray-500">
            在庫切れ景品: {{ stockOutPrizeNames.join('、') }}
          </div>
          <div class="flex justify-end">
            <button @click="showStockOutModal = false" class="btn btn-primary">OK</button>
          </div>
        </div>
      </Modal>
    </div>
  </div>
</template>
