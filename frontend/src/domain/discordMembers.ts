// Discord のページの送り先の一覧（2026-11-22）: 絞り込みと、行の状態の 1 語
import type { DiscordMember } from '../api/types.ts'
import { nameKey } from './names.ts'

export type MemberFilter = 'all' | 'none' | 'failed'
export function filterMembers(items: DiscordMember[], f: MemberFilter, q: string): DiscordMember[] {
  const k = nameKey(q)
  return items.filter((m) => (f === 'all' || (f === 'none' ? !m.channel_id : !!m.channel_id && !!m.last_error)) && (!k || nameKey(m.name).includes(k)))
}
export function memberState(m: DiscordMember): 'none' | 'failed' | 'ok' | 'unsent' {
  if (!m.channel_id) return 'none'
  if (m.last_error) return 'failed'
  return m.last_sent_at ? 'ok' : 'unsent'
}
export function counts(items: DiscordMember[]): Record<MemberFilter, number> {
  return { all: items.length, none: items.filter((m) => !m.channel_id).length, failed: items.filter((m) => m.channel_id && m.last_error).length }
}
