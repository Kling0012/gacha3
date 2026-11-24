import test from 'node:test'
import assert from 'node:assert/strict'

import { ws, snapshot, initWorkspace, importJson } from '../../../frontend/src/store/workspace.ts'
import { emptyWorkspace } from '../../../frontend/src/domain/templates.ts'

type Save = Record<string, unknown>

function useMemoryStorage() {
  const saved: Save[] = []
  const store = new Map<string, Save>()

  const request = (value?: unknown) => {
    const req = {
      result: value,
      onsuccess: null as (() => void) | null,
      onerror: null as (() => void) | null,
      onupgradeneeded: null as (() => void) | null,
    }
    queueMicrotask(() => req.onsuccess?.())
    return req
  }
  const database = {
    close() {},
    onversionchange: null,
    createObjectStore() {
      return {}
    },
    transaction(_name: string, mode?: string) {
      const objectStore = {
        get(key: string) {
          return request(store.get(key))
        },
        put(value: Save, key: string) {
          if (mode !== 'readwrite') throw new Error('read-only transaction')
          store.set(key, value)
          saved.push(value)
          return request()
        },
      }
      const transaction = {
        objectStore: () => objectStore,
        abort() {},
        oncomplete: null as (() => void) | null,
        onerror: null,
        onabort: null,
      }
      if (mode === 'readwrite') queueMicrotask(() => transaction.oncomplete?.())
      return transaction
    },
  }

  globalThis.indexedDB = {
    open() {
      const req = request(database)
      queueMicrotask(() => req.onupgradeneeded?.())
      return req
    },
  }
  return saved
}

async function resetWorkspace() {
  Object.assign(ws, emptyWorkspace())
  await initWorkspace()
  Object.assign(ws, emptyWorkspace())
}

function workspaceFile() {
  const data = emptyWorkspace()
  data.name = 'example-imported-workspace'
  data.gachas.push({
    local_id: 'example-gacha',
    name: '取り込むガチャ',
    draw_mode: 'repeatable',
    probability_mode: 'weight',
    pity_count: null,
    pity_rules: [],
    pt: { pt_per_roll: 100, bundles: [], comp_pt: null, haipos_free_rolls: null },
    prizes: [],
  })
  data.draws.push({
    local_id: 'example-draw',
    gacha_local_id: 'example-gacha',
    listener_local_id: 'example-listener',
    kind: 'count',
    pt_spent: 100,
    paid_rolls: 1,
    haipos_rolls: 0,
    at: '2026-01-01T00:00:00.000Z',
    results: [],
  })
  data.listeners.push({ local_id: 'example-listener', name: 'example.com の人' })
  return JSON.stringify(data)
}

test('importJson の直後に読み込んだガチャと記録を保存する', async () => {
  const saved = useMemoryStorage()
  await resetWorkspace()

  let saveTimer: (() => void) | undefined
  const originalSetTimeout = globalThis.setTimeout
  globalThis.setTimeout = ((callback: () => void) => {
    saveTimer = callback
    return 1 as ReturnType<typeof setTimeout>
  }) as typeof setTimeout
  try {
    assert.equal(importJson(workspaceFile()), null)
    assert.ok(saveTimer, 'importJson は保存を即座に予約すること')
    saveTimer?.()
    await new Promise((resolve) => setImmediate(resolve))
  } finally {
    globalThis.setTimeout = originalSetTimeout
  }

  assert.equal(saved.length, 1)
  const persisted = snapshot()
  assert.equal(saved[0]!.name, persisted.name)
  assert.ok((saved[0]!.gachas as Array<{ local_id: string }>).some((g) => g.local_id === 'example-gacha'))
  assert.ok((saved[0]!.draws as Array<{ local_id: string }>).some((d) => d.local_id === 'example-draw'))
})

test('importJson が拒否した入力は即座に保存しない', async () => {
  useMemoryStorage()
  await resetWorkspace()

  let saveTimer: (() => void) | undefined
  const originalSetTimeout = globalThis.setTimeout
  globalThis.setTimeout = ((callback: () => void) => {
    saveTimer = callback
    return 1 as ReturnType<typeof setTimeout>
  }) as typeof setTimeout
  try {
    assert.notEqual(importJson('{}'), null)
    assert.equal(saveTimer, undefined)
  } finally {
    globalThis.setTimeout = originalSetTimeout
  }
})
