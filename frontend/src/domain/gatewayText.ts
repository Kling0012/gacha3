// サイト管理の Discord の Bot の状態の 1 行（2026-11-22）
import type { DiscordGateway } from '../api/types.ts'

export function gatewayText(g: DiscordGateway | null | undefined, nowSec = Date.now() / 1000): { text: string; ok: boolean } {
  if (!g || nowSec - g.at > 150) return { text: 'Bot は止まっています', ok: false }
  switch (g.state) {
    case 'online': return { text: `${g.user ?? 'Bot'} が接続中 · サーバー ${g.guilds}`, ok: true }
    case 'connecting': return { text: '接続しています', ok: false }
    case 'no_token': return { text: 'トークンを入れると Bot が起動します', ok: false }
    case 'bad_token': return { text: 'トークンが正しくありません', ok: false }
    case 'bad_intents': return { text: 'Bot の Intents の設定が足りません', ok: false }
    default: return { text: 'Bot の設定を確かめてください', ok: false }
  }
}
