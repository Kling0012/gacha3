import type { Workspace } from '../domain/types.ts'

// docs/spec-p0.md 2 章「ブラウザの保存」
const DB = 'gacha3-local'
const STORE = 'workspace'
const KEY = 'default'
const LS_KEY = 'gacha3-local:v1'

export type Backend = 'indexeddb' | 'localstorage' | 'memory'

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1)
    req.onupgradeneeded = () => req.result.createObjectStore(STORE)
    req.onsuccess = () => {
      const db = req.result
      // 別のタブ・ページが DB を消す／版を上げるときは、こちらの接続を閉じて相手を待たせない
      // （閉じないと相手の open が保留のまま止まり、画面が空のままになる）。
      db.onversionchange = () => db.close()
      resolve(db)
    }
    req.onerror = () => reject(req.error)
  })
}

function lsOk(): boolean {
  try {
    localStorage.setItem(LS_KEY + ':probe', '1')
    localStorage.removeItem(LS_KEY + ':probe')
    return true
  } catch {
    return false
  }
}

export async function openStorage(): Promise<{ backend: Backend; load(): Promise<Workspace | null>; save(ws: Workspace): Promise<void> }> {
  try {
    if (typeof indexedDB === 'undefined') throw new Error('no idb')
    let db = await openDb()
    const live = async () => {
      try {
        db.transaction(STORE).abort()
      } catch {
        db = await openDb()
      }
      return db
    }
    return {
      backend: 'indexeddb',
      load: async () => {
        const d = await live()
        return new Promise((resolve, reject) => {
          const r = d.transaction(STORE).objectStore(STORE).get(KEY)
          r.onsuccess = () => resolve((r.result as Workspace) ?? null)
          r.onerror = () => reject(r.error)
        })
      },
      save: async (ws) => {
        const d = await live()
        return new Promise((resolve, reject) => {
          const tx = d.transaction(STORE, 'readwrite')
          tx.objectStore(STORE).put(ws, KEY)
          tx.oncomplete = () => resolve()
          tx.onerror = () => reject(tx.error)
        })
      },
    }
  } catch {
    if (lsOk()) {
      return {
        backend: 'localstorage',
        load: async () => {
          const s = localStorage.getItem(LS_KEY)
          return s ? (JSON.parse(s) as Workspace) : null
        },
        save: async (ws) => localStorage.setItem(LS_KEY, JSON.stringify(ws)),
      }
    }
    return { backend: 'memory', load: async () => null, save: async () => {} }
  }
}
