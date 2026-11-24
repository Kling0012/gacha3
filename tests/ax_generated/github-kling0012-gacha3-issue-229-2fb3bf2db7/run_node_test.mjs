import assert from 'node:assert/strict'
import { register } from 'node:module'
import { test } from 'node:test'

register('./vue-stub-loader.mjs', import.meta.url)

test('importJson は debounce前に読み込んだガチャと記録を保存する', async (t) => {
  const storage = new Map()
  const savedValues = []
  const previousLocalStorage = globalThis.localStorage
  globalThis.localStorage = {
    getItem: (key) => storage.get(key) ?? null,
    key: (index) => [...storage.keys()][index] ?? null,
    get length() { return storage.size },
    removeItem: (key) => { storage.delete(key) },
    setItem: (key, value) => {
      storage.set(key, String(value))
      if (key === 'gacha3-local:v1') savedValues.push(String(value))
    },
    clear: () => { storage.clear() },
  }
  t.mock.timers.enable({ apis: ['setTimeout'] })

  try {
    const workspace = await import('../../../frontend/src/store/workspace.ts')
    await workspace.initWorkspace()

    const importedWorkspace = {
      format: 'gacha3-local',
      version: 1,
      exported_at: '2026-11-24T00:00:00.000Z',
      name: '読み込み用ワークスペース',
      tags: [{ local_id: 'example-tag', name: 'SSR', color: '#d97706', probability: 3, sort_order: 3 }],
      gachas: [{
        local_id: 'example-gacha',
        name: '読み込みガチャ',
        draw_mode: 'repeatable',
        probability_mode: 'weight',
        pity_count: null,
        pity_rules: [],
        pt: { pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: null },
        prizes: [],
      }],
      listeners: [{ local_id: 'example-listener', name: 'リスナー' }],
      draws: [{
        local_id: 'example-draw',
        gacha_local_id: 'example-gacha',
        listener_local_id: 'example-listener',
        kind: 'count',
        pt_spent: 300,
        paid_rolls: 1,
        haipos_rolls: 0,
        at: '2026-11-24T00:00:01.000Z',
        results: [{ prize_local_id: null, is_pity: false }],
      }],
      tallies: {},
    }

    assert.equal(workspace.importJson(JSON.stringify(importedWorkspace)), null)
    t.mock.timers.tick(1)

    assert.equal(savedValues.length, 1)
    const saved = JSON.parse(savedValues[0])
    assert.equal(saved.gachas.length, 1)
    assert.equal(saved.gachas[0].local_id, 'example-gacha')
    assert.equal(saved.gachas[0].name, '読み込みガチャ')
    assert.equal(saved.draws.length, 1)
    assert.equal(saved.draws[0].local_id, 'example-draw')
    assert.equal(saved.draws[0].gacha_local_id, 'example-gacha')
  } finally {
    t.mock.timers.reset()
    if (previousLocalStorage === undefined) delete globalThis.localStorage
    else globalThis.localStorage = previousLocalStorage
  }
})
