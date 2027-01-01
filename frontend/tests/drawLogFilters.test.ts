import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { buildActiveFilterChips, personOptionLabel, type FilterChipInput } from '../src/domain/drawLogFilters.ts'

const baseInput = (): FilterChipInput => ({
  scope: 'all',
  view: 'draws',
  q: '',
  ev: '',
  evLabel: '',
  who: '',
  whoLabel: '',
  mode: '',
  modeLabel: '',
  range: 'all',
  from: '',
  to: '',
  selectedSets: [],
  tagMin: '',
  st: 'all',
  noLose: false,
})

test('personOptionLabel: アーカイブ済み参加者に「アーカイブ」を付ける', () => {
  assert.equal(personOptionLabel({ name: 'メンバーA', is_archived: false }), 'メンバーA さん')
  assert.equal(personOptionLabel({ name: '前のメンバー', is_archived: true }), '前のメンバー さん · アーカイブ')
})

test('buildActiveFilterChips: 各絞り込みの解除チップを作り、集計モードでは状態を除外する', () => {
  assert.deepEqual(buildActiveFilterChips(baseInput()), [])

  const chips = buildActiveFilterChips({
    ...baseInput(),
    q: ' ボイス ',
    ev: '10',
    evLabel: '11月の配信',
    who: '73',
    whoLabel: '前のメンバー さん · アーカイブ',
    range: '7',
    selectedSets: [{ id: 50, name: 'デジタルガチャ' }, { id: 51, name: 'リアグガチャ' }],
    tagMin: 'SR',
    st: 'voided',
    noLose: true,
  })
  assert.deepEqual(
    chips.map((c) => [c.kind, c.label]),
    [
      ['q', '検索: ボイス'],
      ['ev', 'イベント: 11月の配信'],
      ['who', '参加者: 前のメンバー さん · アーカイブ'],
      ['range', '期間: 7 日'],
      ['set', 'ガチャ: デジタルガチャ'],
      ['set', 'ガチャ: リアグガチャ'],
      ['tagMin', '等級: SR 以上'],
      ['st', '状態: 取り消しだけ'],
      ['noLose', 'ハズレを除く'],
    ],
  )

  const sumChips = buildActiveFilterChips({
    ...baseInput(),
    range: 'custom',
    from: '2026-12-01',
    to: '2026-12-22',
    st: 'voided',
    view: 'sum',
  })
  assert.deepEqual(
    sumChips.map((c) => [c.kind, c.label]),
    [['range', '期間: 2026-12-01〜2026-12-22']],
  )
})

test('buildActiveFilterChips: イベント画面では引き方を含め、イベント自体は含めない', () => {
  const chips = buildActiveFilterChips({
    ...baseInput(),
    scope: 'event',
    ev: '10',
    evLabel: '11月の配信',
    mode: 'repeatable',
    modeLabel: '重複あり',
  })
  assert.deepEqual(chips.map((c) => c.label), ['引き方: 重複あり'])
})

test('DrawLog.vue: 初期折り畳み・aria属性・集計時の状態無効化と案内・アーカイブ参加者の取得', () => {
  const src = readFileSync(new URL('../src/components/account/DrawLog.vue', import.meta.url), 'utf8')
  assert.match(src, /const filtersOpen = ref\(false\)/)
  assert.match(src, /api\.listPeople\(true\)/)
  assert.match(src, /:aria-expanded="filtersOpen"/)
  assert.match(src, /:aria-controls="panelId"/)
  assert.match(src, /:disabled="view === 'sum'"/)
  assert.match(src, /集計は有効のみ/)
  assert.match(src, /v-if="st === 'voided'" class="pe-sum-notice"/)
  assert.match(src, /集計と CSV には、今の絞り込みに当てはまる有効な抽選だけが入ります/)
})
