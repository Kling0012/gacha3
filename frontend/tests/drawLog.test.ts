import { test } from 'node:test'
import assert from 'node:assert/strict'
import { drawLogText, maxOf } from '../src/domain/drawLog.ts'

const prize = (id: number) => ({ 1: 'アイコン', 2: '壁紙' } as Record<number, string>)[id] ?? '?'
const member = (id: number) => ({ 10: 'みかん', 11: 'そら' } as Record<number, string>)[id] ?? '?'
const g = (action: string, detail: Record<string, unknown> | null = null) => ({ action, detail, by: 'tester', at: null })

test('記録の文', () => {
  assert.equal(drawLogText(g('void'), prize, member), '取り消し')
  assert.equal(drawLogText(g('restore'), prize, member), '取り消しを戻した')
  assert.equal(drawLogText(g('adjust', { prize_id: 1, from: 3, to: 4 }), prize, member), 'アイコンを 3 → 4 個に')
  assert.equal(drawLogText(g('convert', { from_prize_id: 1, to_prize_id: 2, count: 1 }), prize, member), 'アイコンを壁紙に 1 個')
  assert.equal(drawLogText(g('transfer', { from_target_id: 10, to_target_id: 11, rolls: 5 }), prize, member), 'みかんからそらへ移した')
  assert.equal(drawLogText(g('transfer', { from_target_id: 10, to_target_id: 11, prize_id: 2, count: 2 }), prize, member), '壁紙 2 個をそらへ')
  assert.equal(drawLogText(g('resend'), prize, member), 'Discord に送り直した')
})

test('個数の上限', () => {
  assert.equal(maxOf([{ prize_id: 1, count: 3 }], 1), 3)
  assert.equal(maxOf([{ prize_id: 1, count: 3 }], 2), 0)
  assert.equal(maxOf([], null), 0)
})
