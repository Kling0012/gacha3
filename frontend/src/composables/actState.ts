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
