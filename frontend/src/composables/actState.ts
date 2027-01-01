// 押した場所に結果を返す（skill 版）: 保存・コピーはトーストでなくボタン自身が「保存中」→「✓ 保存済み」になる
import { reactive } from 'vue'
export function useActState(holdMs = 2000) {
  const st = reactive<Record<string, 'busy' | 'done'>>({})
  async function act(key: string, fn: () => Promise<boolean | void>) {
    if (st[key] === 'busy') return
    st[key] = 'busy'
    try {
      const ok = await fn()
      if (ok === false) { delete st[key]; return }
      st[key] = 'done'; setTimeout(() => { if (st[key] === 'done') delete st[key] }, holdMs)
    } catch (e) { delete st[key]; throw e }
  }
  return { st, act }
}

/** 連打防止: key ごとに実行中を持ち、終わるまで同じ key の再実行を止める */
export function useBusyGuard() {
  const busy = reactive<Record<string, boolean>>({})
  const isBusy = (key: string) => !!busy[key]
  async function guard<T>(key: string, fn: () => Promise<T>): Promise<T | undefined> {
    if (busy[key]) return undefined
    busy[key] = true
    try {
      return await fn()
    } finally {
      delete busy[key]
    }
  }
  return { busy, isBusy, guard }
}
