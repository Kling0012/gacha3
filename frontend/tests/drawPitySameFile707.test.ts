// #707 「残り全部確定」（pity_count）が、もう持っているファイルの景品をもう一度渡していた。
// サーバーの _collect_pity_prizes は「持っている」を景品とファイルの両方で見る: そのガチャで持っているファイルと、
// この回にもう渡したファイルの景品は外し、同じ回の中でも同じファイルは 1 つだけ渡す。
// 端末の景品は stock_key が無い（null）ので、端末の動きは変わらない。
import { beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import { roll } from '../src/domain/draw.ts'
import { emptyWorkspace } from '../src/domain/templates.ts'
import type { Gacha, Prize } from '../src/domain/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { api } = await import('../src/api/mock.ts')

beforeEach(async () => { store.clear(); await api.login({ email: 'demo@example.com', password: 'password1234' }) })

const names = (r: { items: { prize_name: string; count: number }[] }) => r.items.flatMap((x) => Array(x.count).fill(x.prize_name)).sort()

test('デモ: 同じ回に出たファイルの景品は、残り全部確定で渡さない', async () => {
  const f = await api.createTextFile(10, { label: '同じファイル', content: 'x' })
  const s = await api.createSet(10, { name: '同じファイル', draw_mode: 'repeatable', pity_enabled: true, pity_count: 1 })
  await api.addPrize(10, s.id, { name: 'A', weight: 1, file_id: f.id })
  await api.addPrize(10, s.id, { name: 'B', weight: 0, file_id: f.id })
  const t = await api.createTarget(10, '試す人')
  const r = await api.roll(10, s.id, { target_id: t.id, count: 1 })
  assert.deepEqual(names(r), ['A'])
})

test('デモ: 前の回に持ったファイルの景品も渡さず、まだ無いファイルは同じ回に 1 つだけ渡す', async () => {
  const f = await api.createTextFile(10, { label: 'f', content: 'x' })
  const g = await api.createTextFile(10, { label: 'g', content: 'y' })
  const s = await api.createSet(10, { name: '2 回目で届く', draw_mode: 'repeatable', pity_enabled: true, pity_count: 2 })
  await api.addPrize(10, s.id, { name: 'A', weight: 1, file_id: f.id })
  await api.addPrize(10, s.id, { name: 'B', weight: 0, file_id: f.id }) // A と同じファイル
  await api.addPrize(10, s.id, { name: 'C', weight: 0, file_id: g.id })
  await api.addPrize(10, s.id, { name: 'D', weight: 0, file_id: g.id }) // C と同じファイル
  await api.addPrize(10, s.id, { name: 'E', weight: 0 }) // ファイルの無い当たりは景品で見る
  const t = await api.createTarget(10, '試す人')
  assert.deepEqual(names(await api.roll(10, s.id, { target_id: t.id, count: 1 })), ['A'])
  // 2 連目で累計 2 に届く。A（f）は持っているので B は渡さない。g は C だけ。E はファイルが無いので渡す
  assert.deepEqual(names(await api.roll(10, s.id, { target_id: t.id, count: 1 })), ['A', 'C', 'E'])
})

test('端末: stock_key の無い景品（端末のガチャ）は今まで通り景品ごとに渡す', () => {
  const p = (id: string, weight: number, stock_key: string | null = null): Prize => ({ local_id: id, name: id, tag_local_id: null, weight, is_lose: false, lose_message: null, stock_quantity: null, stock_key })
  const g = { local_id: 'g1', name: 'G', draw_mode: 'repeatable', probability_mode: 'weight', pity_count: 1, pity_rules: [],
    pt: { pt_per_roll: null, bundles: [], comp_pt: null, haipos_free_rolls: null }, prizes: [p('A', 1), p('B', 0)] } as Gacha
  const ws = emptyWorkspace()
  ws.listeners.push({ local_id: 'l1', name: 'L' })
  assert.deepEqual(roll(ws, g, 'l1', { mode: 'count', count: 1 }).results.map((r) => r.prize_local_id), ['A', 'B'])
  const same = { ...g, prizes: [p('A', 1, 'f1'), p('B', 0, 'f1')] }
  assert.deepEqual(roll(ws, same, 'l1', { mode: 'count', count: 1 }).results.map((r) => r.prize_local_id), ['A'])
})
