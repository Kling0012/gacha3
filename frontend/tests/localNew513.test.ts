// 端末のガチャで、初めての景品に NEW が付く（今記録した回は「持っていた」に入れない、#513）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { roll, toDraw } from '../src/domain/draw.ts'
import { ownedBefore } from '../src/domain/tally.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha } from '../src/domain/types.ts'

const p = (id: string) => ({ local_id: id, name: id, tag_local_id: null, weight: 1, is_lose: false, lose_message: null, stock_quantity: null })
const gacha = (): Gacha => ({ local_id: 'g1', name: 'x', draw_mode: 'repeatable', probability_mode: 'weight', pity_count: null, pity_rules: [],
  pt: { pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: null }, prizes: [p('A'), p('B')] })

test('初めて引いた景品は「持っていた」に入らない', () => {
  const g = gacha()
  const ws = emptyWorkspace(); ws.gachas.push(g); ws.listeners.push({ local_id: 'l1', name: 'A' })
  const o = roll(ws, g, 'l1', { mode: 'count', count: 1 }, () => 0)
  ws.draws.unshift(toDraw(o, 'g1', 'l1', 'd1'))
  const at = new Date(Date.now() + 5).toISOString()
  assert.equal(ownedBefore(ws, 'g1', 'l1', 'd1', at).has('A'), false)
})

test('前の回で出た景品は「持っていた」に入る', () => {
  const g = gacha()
  const ws = emptyWorkspace(); ws.gachas.push(g); ws.listeners.push({ local_id: 'l1', name: 'A' })
  ws.draws.unshift(toDraw(roll(ws, g, 'l1', { mode: 'count', count: 1 }, () => 0), 'g1', 'l1', 'd1', new Date(Date.now() - 1000)))
  ws.draws.unshift(toDraw(roll(ws, g, 'l1', { mode: 'count', count: 1 }, () => 0), 'g1', 'l1', 'd2'))
  const at = new Date(Date.now() + 5).toISOString()
  assert.equal(ownedBefore(ws, 'g1', 'l1', 'd2', at).has('A'), true)
})

test('消えた分の累計（tallies）も「持っていた」に入る、ほかの人の分は入らない', () => {
  const ws = emptyWorkspace()
  ws.tallies = { g1: { l1: { rolls: 1, paid: 1, pt: 0, prizes: { B: 1 } }, l2: { rolls: 1, paid: 1, pt: 0, prizes: { A: 1 } } } } as never
  const owned = ownedBefore(ws, 'g1', 'l1', null, new Date().toISOString())
  assert.deepEqual([...owned], ['B'])
})

test('GachaRun は今記録した回の id を渡して NEW を決める', () => {
  const src = readFileSync(new URL('../src/views/GachaRun.vue', import.meta.url), 'utf8')
  assert.match(src, /ownedBefore\(ws, g\.value\.local_id, shown\.value\.listenerId, shown\.value\.drawId, shown\.value\.at\)/)
  assert.match(src, /addDraw\(toDraw\(o, g\.value\.local_id, l\.local_id, drawId\)\)/)
})
