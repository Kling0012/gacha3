import { test } from 'node:test'
import assert from 'node:assert/strict'
import type { Workspace } from '../../../frontend/src/domain/types.ts'

let saved: Workspace | null = null

const request = (setup: (request: Record<string, any>) => void) => {
  const request: Record<string, any> = {}
  setup(request)
  queueMicrotask(() => request.onsuccess?.())
  return request
}

const transaction = () => ({
  abort() {},
  objectStore: () => ({
    put(value: Workspace) {
      saved = JSON.parse(JSON.stringify(value))
    },
    get() {
      return request((getRequest) => {
        getRequest.result = saved
      })
    },
  }),
})

globalThis.indexedDB = {
  open() {
    return request((openRequest) => {
      openRequest.result = { transaction }
    })
  },
} as IDBFactory

const { initWorkspace, importJson } = await import('../../../frontend/src/store/workspace.ts')

test('importJson: 読み込み直後にガチャと記録が保存へ渡る', async () => {
  await initWorkspace()
  const gacha = {
    local_id: 'imported-gacha',
    name: '読み込みガチャ',
    draw_mode: 'repeatable',
    probability_mode: 'weight',
    pity_count: null,
    pity_rules: [],
    pt: { pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: null },
    prizes: [],
  } satisfies Workspace['gachas'][number]
  const draw = {
    local_id: 'imported-draw',
    gacha_local_id: gacha.local_id,
    listener_local_id: 'imported-listener',
    kind: 'count',
    pt_spent: 0,
    paid_rolls: 1,
    haipos_rolls: 0,
    at: '2026-11-24T00:00:00.000Z',
    results: [{ prize_local_id: null, is_pity: false }],
  } as const
  const imported: Workspace = {
    format: 'gacha3-local',
    version: 1,
    exported_at: '2026-11-24T00:00:00.000Z',
    name: '読み込み',
    tags: [
      { local_id: 't-ssr', name: 'SSR', color: '#d97706', probability: 3, sort_order: 3 },
      { local_id: 't-sr', name: 'SR', color: '#7c3aed', probability: 12, sort_order: 2 },
      { local_id: 't-r', name: 'R', color: '#2563eb', probability: 35, sort_order: 1 },
      { local_id: 't-n', name: 'N', color: '#64748b', probability: 50, sort_order: 0 },
      { local_id: 't-lose', name: 'ハズレ', color: '#9ca3af', probability: 0, sort_order: 0 },
    ],
    gachas: [gacha],
    listeners: [{ local_id: 'imported-listener', name: 'example-listener' }],
    draws: [draw],
    tallies: {},
  }

  assert.equal(importJson(JSON.stringify(imported)), null)
  await new Promise((resolve) => setTimeout(resolve, 0))

  assert.equal(saved?.format, 'gacha3-local')
  assert.deepEqual(saved?.gachas.map((gacha) => gacha.local_id), ['imported-gacha'])
  assert.deepEqual(saved?.draws.map((draw) => draw.local_id), ['imported-draw'])
})
