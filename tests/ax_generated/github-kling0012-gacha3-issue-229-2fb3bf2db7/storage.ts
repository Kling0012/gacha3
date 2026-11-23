// 端末モードの保存先（localStorage）の代わり。保存された中身と、保存した回数を数える。
export const KEY = 'gacha3-local:v1'

export interface FakeStorage {
  map: Map<string, string>
  /** KEY への setItem の回数（読み込み直後に保存されたかを見る） */
  writes: number
}

export function installStorage(): FakeStorage {
  const s: FakeStorage = { map: new Map(), writes: 0 }
  ;(globalThis as { localStorage?: unknown }).localStorage = {
    getItem: (k: string) => s.map.get(k) ?? null,
    setItem: (k: string, v: string) => {
      if (k === KEY) s.writes += 1
      s.map.set(k, String(v))
    },
    removeItem: (k: string) => void s.map.delete(k),
  }
  return s
}

/** 待つ。0 ミリ秒は「まとめ書きの 150 ミリ秒より前」の代わり。 */
export const tick = (ms = 0) => new Promise<void>((resolve) => setTimeout(resolve, ms))

/** 読み込む用の書き出しファイル。ガチャ 1 つと記録 1 件だけ。 */
export function importedWorkspace() {
  return {
    format: 'gacha3-local' as const,
    version: 1 as const,
    exported_at: '2026-11-23T00:00:00.000Z',
    name: '読み込む前の名前',
    tags: [],
    gachas: [{
      local_id: 'g-imported',
      name: '読み込んだガチャ',
      draw_mode: 'repeatable' as const,
      probability_mode: 'weight' as const,
      pity_count: null,
      pity_rules: [],
      pt: { pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: null },
      prizes: [{
        local_id: 'p-imported', name: '景品', tag_local_id: null, weight: 1,
        is_lose: false, lose_message: null, stock_quantity: null,
      }],
    }],
    listeners: [{ local_id: 'l-imported', name: '読み込んだ人' }],
    draws: [{
      local_id: 'd-imported',
      gacha_local_id: 'g-imported',
      listener_local_id: 'l-imported',
      kind: 'count' as const,
      pt_spent: 300,
      paid_rolls: 1,
      haipos_rolls: 0,
      at: '2026-11-23T00:00:00.000Z',
      results: [{ prize_local_id: 'p-imported', is_pity: false }],
    }],
    tallies: {},
  }
}
