import { test } from 'node:test'
import assert from 'node:assert/strict'
import { dashSteps, nextStep } from '../src/domain/dashNext.ts'
import type { GachaSetSummary } from '../src/api/types.ts'

type SumSet = Pick<GachaSetSummary, 'id' | 'name' | 'status' | 'win_prize_count'>

const time = (iso: string) => iso

test('dashNext: 下書きの当たり景品なし→景品を追加、当たり景品あり→有効にする', () => {
  const loseOnly: SumSet[] = [{ id: 1, name: 'ハズレだけ', status: 'draft', win_prize_count: 0 }]
  const d0 = { listeners: 0, rolls_total: 0, unopened: 0 }
  assert.equal(nextStep(10, loseOnly, d0, null, time).title, '「ハズレだけ」に景品を追加')
  assert.deepEqual(dashSteps(loseOnly, d0).map((s) => s.done), [true, false, false, false, false])

  const withWin: SumSet[] = [{ id: 2, name: '本番ガチャ', status: 'draft', win_prize_count: 3 }]
  assert.equal(nextStep(10, withWin, d0, null, time).title, '「本番ガチャ」を有効にする')
  assert.deepEqual(dashSteps(withWin, d0).map((s) => s.done), [true, true, false, false, false])
})

test('dashNext: 有効なガチャあり→参加者登録・最初の抽選・配信中の実行', () => {
  const active: SumSet[] = [{ id: 5, name: 'イベントガチャ', status: 'active', win_prize_count: 4 }]
  assert.equal(nextStep(10, active, { listeners: 0, rolls_total: 0, unopened: 0 }, null, time).title, '参加者を登録する')
  assert.equal(nextStep(10, active, { listeners: 2, rolls_total: 0, unopened: 0 }, null, time).title, '最初の抽選をする')
  const running = nextStep(
    10,
    active,
    { listeners: 2, rolls_total: 10, unopened: 0 },
    { target_name: '太郎', rolls: 10, at: '2026-12-21T00:00:00Z', gacha_set_id: 5 },
    time,
  )
  assert.equal(running.title, '配信中の実行')
  assert.equal(running.to, '/p/10/g/5/run')
  assert.deepEqual(dashSteps(active, { listeners: 2, rolls_total: 10, unopened: 0 }).map((s) => s.done), [true, true, true, true, true])
})

test('dashNext: すべて終了または空ならガチャを作成する', () => {
  const d0 = { listeners: 0, rolls_total: 0, unopened: 0 }
  assert.equal(nextStep(10, [], d0, null, time).title, 'ガチャを作成する')
  const dist: SumSet[] = [{ id: 9, name: '旧ガチャ', status: 'distributed', win_prize_count: 2 }]
  assert.equal(nextStep(10, dist, d0, null, time).title, 'ガチャを作成する')
})
