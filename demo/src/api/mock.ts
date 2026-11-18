// サーバーの代わり（デモ用）。中身は localStorage の 'gachabox-demo:server' に置く。
// 本物のサーバーの DB には何も送らない。
import type { Workspace } from '../domain/types.ts'
import { ApiError, type Api, type AuthUser, type MyLink, type ReceiveInfo, type ReceivePrize } from './types.ts'

interface ServerState {
  users: { id: number; email: string; password: string; username: string | null }[]
  session: number | null
  receives: Record<string, { info: ReceiveInfo; listener_local_id: string; opened_at: string | null }>
  links: (MyLink & { user_id: number; token: string })[]
  seq: number
}

const KEY = 'gachabox-demo:server'
const wait = (ms = 180) => new Promise((r) => setTimeout(r, ms)).then(() => { state = load() })

function load(): ServerState {
  try {
    const s = localStorage.getItem(KEY)
    if (s) return JSON.parse(s)
  } catch { /* 保存できない端末はメモリだけ */ }
  return { users: [], session: null, receives: {}, links: [], seq: 1 }
}
let state = load()
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(state)) } catch { /* 無視 */ }
}

const KINDS: ReceivePrize['kind'][] = ['voice', 'image', 'image', 'text']
function sample(): ReceiveInfo {
  const names = ['おはようボイス', 'ロック画面', 'サイン入り壁紙', 'アイコン', '限定ボイス', 'スタンプ', '待ち受け', 'おやすみボイス']
  const tags: [string, string][] = [['SSR', '#d97706'], ['SR', '#7c3aed'], ['R', '#2563eb'], ['N', '#64748b']]
  const prizes: ReceivePrize[] = Array.from({ length: 30 }, (_, i) => {
    const t = tags[[3, 2, 2, 1, 0, 3, 2, 3][i % 8]]
    return { id: `s${i}`, name: `${names[i % names.length]}${i >= 8 ? ` ${Math.floor(i / 8) + 1}` : ''}`, tag: t[0], color: t[1], kind: KINDS[i % 4] }
  })
  return { project_name: '11月の配信', streamer_name: 'みお', target_name: 'リスナーA', prizes }
}

function token(): string {
  const a = crypto.getRandomValues(new Uint8Array(12))
  return [...a].map((b) => b.toString(16).padStart(2, '0')).join('')
}

function current(): AuthUser | null {
  state = load()
  const u = state.users.find((x) => x.id === state.session)
  return u ? { id: u.id, email: u.email, username: u.username } : null
}

function parseToken(link: string): string {
  const m = link.trim().match(/dl\/([A-Za-z0-9_-]+)/)
  return m ? m[1] : link.trim()
}

export const api: Api = {
  async registration() { await wait(60); return { open: true } },
  async register({ email, password, username }) {
    await wait()
    if (password.length < 8 || password.length > 100) throw new ApiError(400, 'パスワードは 8〜100 文字です')
    if (state.users.some((u) => u.email === email)) throw new ApiError(400, 'このメールアドレスは既に使用されています')
    const u = { id: state.seq++, email, password, username: username || null }
    state.users.push(u)
    state.session = u.id
    save()
    return { id: u.id, email, username: u.username }
  },
  async login({ email, password }) {
    await wait()
    const u = state.users.find((x) => x.email === email && x.password === password)
    if (!u) throw new ApiError(401, 'メールアドレスかパスワードが違います')
    state.session = u.id
    save()
    return { id: u.id, email, username: u.username }
  },
  async logout() { state.session = null; save() },
  async me() { return current() },
  async importLocal(ws) {
    await wait(400)
    if (!current()) throw new ApiError(401, 'ログインしてください')
    const gacha_set_ids: Record<string, number> = {}
    const target_ids: Record<string, number> = {}
    ws.gachas.forEach((g) => (gacha_set_ids[g.local_id] = state.seq++))
    ws.listeners.forEach((l) => (target_ids[l.local_id] = state.seq++))
    const project_id = state.seq++
    save()
    return { project_id, gacha_set_ids, target_ids }
  },
  async publishDraw(ws: Workspace, gachaId, listenerId) {
    await wait(120)
    const me = current()
    if (!me) throw new ApiError(401, 'ログインしてください')
    const listener = ws.listeners.find((l) => l.local_id === listenerId)
    const tagOf = new Map(ws.tags.map((t) => [t.local_id, t]))
    const prizes: ReceivePrize[] = []
    for (const d of ws.draws) {
      if (d.listener_local_id !== listenerId) continue
      const g = ws.gachas.find((x) => x.local_id === d.gacha_local_id)
      d.results.forEach((r, i) => {
        const p = g?.prizes.find((x) => x.local_id === r.prize_local_id)
        if (!p || p.is_lose) return
        const t = p.tag_local_id ? tagOf.get(p.tag_local_id) : undefined
        prizes.push({ id: `${d.local_id}-${i}`, name: p.name, tag: t?.name ?? null, color: t?.color ?? null })
      })
    }
    let tok = Object.keys(state.receives).find((k) => state.receives[k].listener_local_id === listenerId)
    if (!tok) tok = token()
    const prev = state.receives[tok]
    state.receives[tok] = {
      listener_local_id: listenerId,
      opened_at: prev?.opened_at ?? null,
      info: { project_name: ws.gachas.find((g) => g.local_id === gachaId)?.name ?? '', streamer_name: me.username, target_name: listener?.name ?? '', prizes },
    }
    save()
    return { token: tok, dl_url: `${location.origin}${location.pathname}#/dl/${tok}` }
  },
  async downloadInfo(tok) {
    await wait(350)
    if (tok === 'demo') return sample()
    state = load()
    const r = state.receives[tok]
    if (!r) throw new ApiError(404, 'このリンクは無効です')
    r.opened_at = new Date().toISOString()
    save()
    return r.info
  },
  openedAt(listenerId) {
    state = load()
    const r = Object.values(state.receives).find((x) => x.listener_local_id === listenerId)
    return r?.opened_at ?? null
  },
  async addMyLink(link) {
    await wait()
    const me = current()
    if (!me) throw new ApiError(401, 'ログインしてください')
    const tok = parseToken(link)
    const info = tok === 'demo' ? sample() : state.receives[tok]?.info
    if (!info) throw new ApiError(404, 'このリンクは見つかりません')
    const dup = state.links.find((l) => l.user_id === me.id && l.token === tok)
    if (dup) return dup
    const row = {
      id: state.seq++, user_id: me.id, token: tok, project_name: info.project_name, streamer_name: info.streamer_name,
      target_name: info.target_name, file_count: info.prizes.length, dl_url: `#/dl/${tok}`, status: 'ok' as const,
    }
    state.links.unshift(row)
    save()
    return row
  },
  async myLinks() {
    await wait(120)
    const me = current()
    if (!me) throw new ApiError(401, 'ログインしてください')
    return state.links.filter((l) => l.user_id === me.id)
  },
  async removeMyLink(id) {
    const me = current()
    const i = state.links.findIndex((l) => l.id === id && l.user_id === me?.id)
    if (i < 0) throw new ApiError(404, '見つかりません')
    state.links.splice(i, 1)
    save()
  },
}
