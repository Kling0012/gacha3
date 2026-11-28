// 全部のイベントの履歴（GET /api/gacha-history/draws、2026-11-28 の新しいデザインの上のバーの「履歴」）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import type { DrawRow } from '../src/api/types.ts'

const store = new Map<string, string>()
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) },
  location: { origin: 'http://x', pathname: '/' },
})
const { mergeDraws } = await import('../src/domain/historyDraws.ts')
const { api } = await import('../src/api/mock.ts')
const { http } = await import('../src/api/http.ts')

const row = (key: string, at: string, rolls: number, pt: number): DrawRow => ({
  key, draw_ref: key, at, target_id: 1, target_name: 'A', gacha_set_id: 1, gacha_set_name: 'G', rolls, draw_rolls: null, pt, balance_used: 0, voided: false, items: [],
})

test('まとめる: イベントを付けて新しい順、合計は区切る前の全部から', () => {
  const r = mergeDraws([
    { project: { id: 1, name: '春' }, rows: [row('d1', '2026-11-01T10:00:00', 1, 100), row('d2', '2026-11-03T10:00:00', 10, 1000)] },
    { project: { id: 2, name: '秋' }, rows: [row('d3', '2026-11-02T10:00:00', 11, 1100)] },
  ], 1, 2)
  assert.deepEqual(r.items.map((x) => [x.key, x.project_id, x.project_name]), [['d2', 1, '春'], ['d3', 2, '秋']])
  assert.deepEqual([r.total, r.page, r.page_size, r.pages], [3, 1, 2, 2])
  assert.deepEqual(r.summary, { draw_count: 3, roll_count: 22, pt_total: 2200 })
  assert.deepEqual(mergeDraws([], 1, 50), { items: [], total: 0, page: 1, page_size: 50, pages: 0, summary: { draw_count: 0, roll_count: 0, pt_total: 0 } })
})

test('本物の口: /api/gacha-history/draws に絞り込みを付けて読む', async () => {
  const urls: string[] = []
  const orig = globalThis.fetch
  globalThis.fetch = (async (u: string) => { urls.push(u); return new Response('{"items":[],"total":0,"page":1,"page_size":50,"pages":0,"summary":{"draw_count":0,"roll_count":0,"pt_total":0}}', { status: 200 }) }) as typeof fetch
  try {
    await http.allHistoryDraws()
    await http.allHistoryDraws({ project_id: 3, q: 'サイン', state: 'live', page: 2, page_size: 50 })
  } finally { globalThis.fetch = orig }
  assert.deepEqual(urls, ['/api/gacha-history/draws', '/api/gacha-history/draws?project_id=3&q=%E3%82%B5%E3%82%A4%E3%83%B3&state=live&page=2&page_size=50'])
})

test('デモ: 自分のイベントの引きを全部まとめる（1 ページは 100 件まで）。イベントで絞り、知らないイベントは 404', async () => {
  await api.login({ email: 'demo@example.com', password: 'password1234' })
  const pid = (await api.myProjects())[0].id
  const one = await api.historyDraws(pid, { page_size: 100 })
  assert.ok(one.total > 0)
  const all = await api.allHistoryDraws({ page_size: 500 })
  assert.equal(all.page_size, 100)
  assert.equal(all.total, one.total)
  assert.equal(all.summary.draw_count, all.total)
  assert.equal(all.summary.roll_count, (await api.allHistoryDraws({ page_size: 100 })).items.reduce((s, r) => s + r.rolls, 0))
  assert.ok(all.items.every((r) => r.project_id === pid && r.project_name))
  assert.ok(all.items.every((r, i) => i === 0 || all.items[i - 1].at >= r.at))
  assert.equal((await api.allHistoryDraws({ project_id: pid })).total, one.total)
  await assert.rejects(api.allHistoryDraws({ project_id: 99999 }), /見つかりません/)
  assert.equal((await api.allHistoryDraws({ state: 'voided' })).total, 0)
})

test('デモ: アーカイブしたイベントは入れない（サーバーと同じ）', async () => {
  const pid = (await api.myProjects())[0].id
  await api.archiveProject(pid)
  assert.equal((await api.allHistoryDraws()).total, 0)
  await assert.rejects(api.allHistoryDraws({ project_id: pid }), /見つかりません/)
})

test('/history は配信者の枠の中のページ（ログインが要る）', () => {
  const r = readFileSync(new URL('../src/router.ts', import.meta.url), 'utf8')
  assert.match(r, /path: '\/history', component: \(\) => import\('\.\/views\/account\/AllHistory\.vue'\), meta: \{ auth: true, title: '履歴', global: true \}/)
})
