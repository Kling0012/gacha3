// 本物のサーバーの口。types.ts の Api を fetch で実装する（同じオリジンの /api、ログインは HttpOnly の cookie）。
// サーバーとデモの形の違い（天井の決まり・コンプ/配ポスの名前・状態・名前だけの景品）はここで吸収する。
import type { Bundle, Workspace } from '../domain/types.ts'
import { chunkPlan, retryable, type Session } from '../domain/chunks.ts'
import { retryAfterOf } from '../domain/rollRetry.ts'
import { authFetch } from './authFetch.ts'
import { tagsForServer } from '../domain/tags.ts'
import { importRecords } from '../domain/tally.ts'
import { uniquePrizeIds } from '../domain/templates.ts'
import {
  ApiError, type Api, type AuthUser, type DLPage, type DLTagColor, type FileItem, type GachaPrize, type GachaSet, type GachaSetPatch, type ImportSource,
  type MyLink, type PityGrant, type PrizeOverride, type PrizeTag, type Project, type PublicProject, type RollBody, type RollResponse, type ServerPityRule, type Target, type Person, type PersonDetail, type PtEntry, type Dashboard,
  type Occurrence, type Schedule,
} from './types.ts'
import type { RollItem, UiTour } from './types.ts'

type Json = Record<string, unknown>

function message(status: number, body: unknown): string {
  const d = (body as { detail?: unknown })?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x) => (x as { msg?: string }).msg ?? '').filter(Boolean).join(' / ') || '入力を確かめてください'
  if (d && typeof d === 'object') return (d as { reason?: string }).reason ?? '入力を確かめてください'
  const errs = (body as { errors?: { message?: string }[] })?.errors
  if (Array.isArray(errs) && errs.length) return errs.map((e) => e.message).join(' / ')
  if (status === 401) return 'ログインしてください'
  if (status === 404) return '見つかりません'
  if (status >= 500) return 'サーバーで問題が起きました。少し待ってからもう一度お試しください'
  return '処理できませんでした'
}

async function req<T>(method: string, path: string, body?: unknown, opts: { raw?: boolean; form?: FormData; blob?: Blob } = {}): Promise<T> {
  const init: RequestInit = { method, credentials: 'same-origin', headers: {} }
  if (opts.form) init.body = opts.form
  else if (opts.blob) { init.body = opts.blob; (init.headers as Record<string, string>)['Content-Type'] = 'application/octet-stream' }
  else if (body !== undefined) { init.body = JSON.stringify(body); (init.headers as Record<string, string>)['Content-Type'] = 'application/json' }
  let r: Response
  try { r = await authFetch(path, init) } catch { throw new ApiError(0, '通信できませんでした。電波の良い所でもう一度お試しください') }
  if (!r.ok) {
    let b: unknown = null
    try { b = await r.json() } catch { /* 本文なし */ }
    throw new ApiError(r.status, message(r.status, b), retryAfterOf(r.headers.get('Retry-After')))
  }
  if (opts.raw) return r as unknown as T
  if (r.status === 204) return undefined as T
  const text = await r.text()
  return (text ? JSON.parse(text) : undefined) as T
}
const get = <T>(p: string) => req<T>('GET', p)
const post = <T>(p: string, b?: unknown) => req<T>('POST', p, b ?? {})
const patch = <T>(p: string, b: unknown) => req<T>('PATCH', p, b)
const put = <T>(p: string, b: unknown) => req<T>('PUT', p, b)
const del = <T = void>(p: string, b?: unknown) => req<T>('DELETE', p, b)
const qs = (q: object) => {
  const s = new URLSearchParams()
  for (const [k, v] of Object.entries(q)) if (v !== undefined && v !== null && v !== '') s.set(k, String(v))
  const t = s.toString()
  return t ? `?${t}` : ''
}
const abs = (u: string | null | undefined) => (u ? new URL(u, location.origin).href : null)
const user = (u: Json): AuthUser => ({ id: u.id as number, email: u.email as string, username: (u.username as string | null) ?? null, site_role: (u.site_role as string) ?? 'normal', last_mode: (u.last_mode as string | null) ?? null, ui_tour: (u.ui_tour as UiTour | undefined) ?? { offer: false, done: {}, cur: null } })
// この端末の目印（端末のガチャから出す受け取りリンクを、端末ごとに 1 つのイベントにまとめる）
function deviceKey(): string {
  const k = 'gacha3-device'
  let v = localStorage.getItem(k)
  if (!v) { v = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join(''); localStorage.setItem(k, v) } // randomUUID は http では無い
  return v
}
const inviteUrl = (r: { invite_url: string }) => ({ invite_url: abs(r.invite_url) ?? r.invite_url })

// ---- 天井の決まり: デモの形 {type, n, quantity, reward} ⇔ サーバーの形
type BackRule = Json & { type: string; index?: number; ui?: ServerPityRule['reward'] }
function ruleToServer(r: ServerPityRule, index: number, tags: PrizeTag[]): BackRule {
  const out: BackRule = { type: r.type, index, quantity: r.quantity, ui: r.reward }
  if (r.reward.kind === 'tag_at_least') {
    const base = tags.find((t) => t.id === (r.reward as { tag_id: number }).tag_id)
    out.tag_ids = base ? tags.filter((t) => t.sort_order >= base.sort_order).map((t) => t.id) : []
  } else if (r.reward.kind === 'prize') out.prize_ids = [r.reward.prize_id]
  else {
    if (r.type === 'per_draw') throw new ApiError(422, '確定枠では「好きな物と交換」を選べません')
    out.reward = 'choice'
  }
  if (r.type === 'per_draw') { out.draw_count = r.n; out.minimum_count = r.quantity; if (r.include_haipos) out.include_haipos = true }
  else if (r.type === 'every_n') out.every_n = r.n
  else if (r.type === 'total_count') out.total_count = r.n
  else out.n = r.n
  return out
}
function ruleFromServer(r: BackRule, tags: PrizeTag[]): ServerPityRule {
  const n = Number(r.type === 'per_draw' ? r.draw_count : r.type === 'every_n' ? r.every_n : r.type === 'total_count' ? (r.total_count ?? r.n) : r.n) || 1
  const quantity = Number(r.type === 'per_draw' ? r.minimum_count : r.quantity) || 1
  let reward: ServerPityRule['reward'] = r.ui ?? { kind: 'choice' }
  if (!r.ui) {
    const tids = (r.tag_ids as number[] | undefined) ?? []
    const pids = (r.prize_ids as number[] | undefined) ?? []
    if (pids.length) reward = { kind: 'prize', prize_id: pids[0] }
    else if (tids.length) {
      const low = tags.filter((t) => tids.includes(t.id)).sort((a, b) => a.sort_order - b.sort_order)[0]
      if (low) reward = { kind: 'tag_at_least', tag_id: low.id }
    }
  }
  return { type: r.type as ServerPityRule['type'], n, quantity, reward, ...(r.type === 'per_draw' && r.include_haipos ? { include_haipos: true } : {}) }
}

export function setFromServer(s: Json, tags: PrizeTag[]): GachaSet {
  const prizes = ((s.prizes as Json[]) ?? []).map((p) => ({
    id: p.id, gacha_set_id: p.gacha_set_id, name: p.name, description: p.description ?? null, weight: p.weight, is_lose: p.is_lose,
    lose_message: p.lose_message ?? null, file_id: p.file_id ?? null, tag_id: p.tag_id ?? null, created_at: p.created_at,
    calculated_probability: p.calculated_probability ?? null, is_pending: p.is_pending === true,
    is_pickup: p.is_pickup === true, comp_eligible: p.comp_eligible !== false,
  })) as GachaPrize[]
  const draw = s.draw_mode === 'exhaustible' ? 'exhaustible_set' : s.draw_mode
  return {
    id: s.id as number, project_id: s.project_id as number, name: s.name as string, description: (s.description as string) ?? null,
    draw_mode: draw as GachaSet['draw_mode'], probability_mode: s.probability_mode as GachaSet['probability_mode'],
    status: s.status as GachaSet['status'], source_set_id: (s.source_set_id as number) ?? null,
    pity_enabled: s.pity_count != null, pity_count: (s.pity_count as number) ?? null, created_at: s.created_at as string,
    prizes, roll_count: (s.roll_count as number) ?? 0, duplicate_count: (s.duplicate_count as number) ?? 0, has_rolls: !!s.has_rolls, can_edit: s.can_edit !== false,
    pt_per_roll: (s.pt_per_roll as number) ?? null, bundles: ((s.bundles as Bundle[]) ?? []).map((b) => ({ pt: b.pt, rolls: b.rolls })),
    comp_pt: (s.completion_pt as number) ?? null, haipos_free_rolls: (s.free_roll_count as number) || null, show_rates: !!s.show_rates, pickup_rate: (s.pickup_rate as number) ?? 200, discord_new_only: !!s.discord_new_only,
    pity_counts_free: s.pity_counts_free === true,
    sort_order: (s.sort_order as number) ?? 0, last_rolled_at: (s.last_rolled_at as string) ?? null,
    pity_rules: ((s.pity_rules as BackRule[]) ?? []).map((r) => ruleFromServer(r, tags)),
  }
}
async function setToServer(pid: number, b: GachaSetPatch, current?: Pick<GachaSet, 'id' | 'pity_count' | 'pity_rules'>): Promise<Json> {
  const out: Json = {}
  for (const k of ['name', 'description', 'draw_mode', 'probability_mode', 'pt_per_roll', 'bundles', 'show_rates', 'pickup_rate', 'discord_new_only', 'pity_counts_free'] as const) if (k in b) out[k] = b[k]
  if ('comp_pt' in b) out.completion_pt = b.comp_pt
  if ('haipos_free_rolls' in b) out.free_roll_count = b.haipos_free_rolls
  if ('bundles' in b) out.bundles = b.bundles && b.bundles.length ? b.bundles : null
  const pityCount = 'pity_count' in b || 'pity_enabled' in b ? (b.pity_enabled === false ? null : b.pity_count ?? current?.pity_count ?? null) : current?.pity_count ?? null
  const rules = 'pity_rules' in b ? b.pity_rules ?? [] : current?.pity_rules ?? []
  if ('pity_count' in b || 'pity_enabled' in b || 'pity_rules' in b) {
    out.pity_count = pityCount
    out.pity_enabled = pityCount != null || rules.length > 0
  }
  if ('pity_rules' in b) {
    // レアリティはガチャごと。そのガチャのレアリティの中で「〜以上」を数える
    const tags = current ? await http.listTags(pid, current.id) : []
    out.pity_rules = rules.map((r, i) => ruleToServer(r, i, tags))
  }
  return out
}

function targetFromServer(t: Json): Target {
  return { ...(t as unknown as Target), dl_url: abs(t.dl_url as string), share_url: abs(t.share_url as string), total_pt_spent: (t.total_pt_spent as number) ?? 0, receive_last_opened_at: (t.receive_last_opened_at as string) ?? null,
    prize_count: (t.prize_count as number) ?? 0, file_count: (t.file_count as number) ?? 0, discord_channel_id: (t.discord_channel_id as string) ?? null, listener_id: (t.listener_id as number) ?? null }
}

const colorCache = new Map<string, DLTagColor>()
function rememberColors(token: string, page: DLPage) {
  const c: DLTagColor = {}
  for (const x of [...page.files, ...page.text_entries, ...page.common_files, ...page.common_text_entries] as { tag_name: string | null; tag_color?: string | null }[]) {
    if (x.tag_name && x.tag_color) c[x.tag_name] = x.tag_color
  }
  colorCache.set(token, c)
}

async function blobOf(path: string, fallback: string) {
  const r = await req<Response>('GET', path, undefined, { raw: true })
  const cd = r.headers.get('Content-Disposition') ?? ''
  const m = /filename\*=UTF-8''([^;]+)/i.exec(cd) ?? /filename="?([^";]+)"?/i.exec(cd)
  return { blob: await r.blob(), filename: m ? decodeURIComponent(m[1]) : fallback }
}

async function ensureActive(pid: number, sid: number) {
  const s = await get<Json>(`/api/projects/${pid}/gacha-sets/${sid}`)
  if (s.status === 'draft') await post(`/api/projects/${pid}/gacha-sets/${sid}/activate`)
}

function rollOut(r: Json): RollResponse {
  // サーバーは景品ごとのまとめ（items）で返す（2026-11-22 軽量化）
  const items = ((r.items as Json[]) ?? []).map((x) => ({
    prize_id: (x.prize_id as number) ?? null, prize_name: x.prize_name as string, is_lose: !!x.is_lose, file_id: (x.file_id as number) ?? null,
    lose_message: (x.lose_message as string) ?? null, tag: (x.tag as RollItem['tag']) ?? null, count: (x.count as number) ?? 0, pity_count: (x.pity_count as number) ?? 0,
  })) as RollItem[]
  // 「好きな物と交換」の天井は、選ぶまで景品が決まらないので空の行で見せる
  const choice = (r.pity_choice_new as number) ?? 0
  if (choice) items.push({ prize_id: null, prize_name: '好きな物と交換', is_lose: false, file_id: null, lose_message: null, tag: null, count: choice, pity_count: choice })
  return {
    target_id: r.target_id as number, target_name: r.target_name as string, gacha_set_id: r.gacha_set_id as number, gacha_set_name: r.gacha_set_name as string,
    draw_mode: r.draw_mode as RollResponse['draw_mode'], total_rolls: r.total_rolls as number, remaining_rolls: (r.remaining_rolls as number) ?? null,
    exhausted: !!r.exhausted, items, stock_out_prize_names: (r.stock_out_prize_names as string[]) ?? [], draw_id: (r.draw_id as number) ?? null,
    pt_spent: (r.pt_spent as number) ?? 0, pt_leftover: (r.pt_leftover as number) ?? null, paid_rolls: (r.paid_rolls as number) ?? 0,
    haipos_rolls: (r.haipos_rolls as number) ?? 0, dl_url: abs(r.dl_url as string), share_url: abs(r.share_url as string),
    balance_used: (r.balance_used as number) ?? 0, balance_short: (r.balance_short as number) ?? 0,
  }
}
function rollBody(b: RollBody): Json {
  const who: Json = b.target_id == null ? { name: b.name ?? '' } : { target_id: b.target_id, ...(b.use_balance ? { use_balance: true } : {}) }
  if ('comp' in b) return { ...who, comp: true }
  if ('pt' in b) return { ...who, pt: b.pt, haipos: !!b.haipos }
  if ('count' in b) return { ...who, count: b.count, haipos: !!b.haipos }
  return { ...who, haipos: true }
}

async function textFileFor(pid: number, name: string): Promise<number> {
  const f = await http.createTextFile(pid, { label: name, content: name })
  return f.id
}

// 景品ライブラリの口（pid が null なら配信者全体の /api/files）
const fbase = (pid: number | null) => (pid == null ? '/api/files' : `/api/projects/${pid}/files`)

/** POST /api/projects/import/local の本文（device_key を除く）。端末の形をサーバーの形へ */
export function localImportBody(local: Workspace) {
  const ws = uniquePrizeIds(local) // 景品の local_id はガチャをまたいで重ならないように（#542）
  const tags = tagsForServer(ws)
  const tagIds = new Set(tags.map((t) => t.local_id))
  // 記録から消えた分の累計（#228）。無ければ欄ごと送らない。消した景品の結果は記録から外して累計へ（#541）
  const { draws, tallies } = importRecords(ws)
  return {
    format: 'gacha3-local', version: 1, project: { name: ws.name || '端末のガチャ' }, with_text_prizes: true,
    tags: tags.map((t) => ({ local_id: t.local_id, name: t.name, color: t.color, probability: t.probability ?? null, sort_order: t.sort_order })),
    listeners: ws.listeners.map((l) => ({ local_id: l.local_id, name: l.name })),
    gachas: ws.gachas.map((g) => ({
      local_id: g.local_id, name: g.name, draw_mode: g.draw_mode, probability_mode: g.probability_mode,
      pity_enabled: g.pity_count != null, pity_count: g.pity_count,
      pt_per_roll: g.pt.pt_per_roll, bundles: g.pt.bundles.length ? g.pt.bundles : null, completion_pt: g.pt.comp_pt, free_roll_count: g.pt.haipos_free_rolls,
      pity_rules: g.pity_rules.map((r, i) => {
        const tagsSorted = tags
        const out: Json = { type: r.type, index: i, quantity: r.quantity }
        if (r.reward.kind === 'tag_at_least') {
          const base = tagsSorted.find((t) => t.local_id === (r.reward as { tag_local_id: string }).tag_local_id)
          out.tag_local_ids = base ? tagsSorted.filter((t) => t.sort_order >= base.sort_order).map((t) => t.local_id) : []
        } else if (r.reward.kind === 'prize') out.prize_local_ids = [r.reward.prize_local_id]
        else out.reward = 'choice'
        if (r.type === 'per_draw') { out.draw_count = r.n; out.minimum_count = r.quantity; if (r.include_haipos) out.include_haipos = true } else if (r.type === 'every_n') out.every_n = r.n
        else if (r.type === 'total_count') out.total_count = r.n
        else out.n = r.n
        return out
      }).filter((r) => r.reward !== 'choice' || r.type !== 'per_draw'),
      activate: g.prizes.length > 0,
      prizes: g.prizes.map((p) => ({ local_id: p.local_id, name: p.name, tag_local_id: p.tag_local_id && tagIds.has(p.tag_local_id) && !p.is_lose ? p.tag_local_id : null,
        weight: p.weight > 0 ? Math.max(1, Math.round(p.weight * 100)) : 0, is_lose: p.is_lose, lose_message: p.lose_message, stock_quantity: p.stock_quantity })),
    })), // 景品 0 個のガチャも下書きで取り込む（#123-6）
    draws: draws.map((d) => ({
      local_id: d.local_id, gacha_local_id: d.gacha_local_id, listener_local_id: d.listener_local_id, kind: d.kind, pt_spent: d.pt_spent, at: d.at,
      paid_rolls: d.paid_rolls, haipos_rolls: d.haipos_rolls,
      results: d.results.map((r) => ({ prize_local_id: r.prize_local_id, is_pity: r.is_pity })),
    })),
    ...(Object.keys(tallies).length ? { tallies } : {}),
  }
}

export const http: Api = {
  // アカウント
  registration: () => get('/api/auth/registration'),
  async register(body) { const r = await post<Json>('/api/auth/register', body); return user(r.user as Json) },
  async login(body) { const r = await post<Json>('/api/auth/login', body); return user(r.user as Json) },
  async logout() { await post('/api/auth/logout') },
  profile: () => get('/api/me/profile'),
  saveProfile: (body) => put('/api/me/profile', body),
  async me() {
    try { const r = await get<Json>('/api/auth/me'); return user(r.user as Json) } catch (e) { if (e instanceof ApiError && e.status === 401) return null; throw e }
  },
  forgotPassword: (body) => post('/api/auth/forgot-password', body),
  async resetPassword(body) { const r = await post<Json>('/api/auth/reset-password', body); return user(r.user as Json) },
  inviteValidate: (token) => get(`/api/auth/invite/validate${qs({ token })}`),
  async inviteRegister(body) { const r = await post<Json>('/api/auth/invite/register', body); return user(r.user as Json) },

  // イベント
  async myProjects() { const r = await get<{ projects: Project[] }>('/api/projects/user/my-projects'); return r.projects },
  myProjectsPage: (q) => get(`/api/projects/user/my-projects${qs(q)}`),
  async archiveProject(pid) { await post(`/api/projects/${pid}/archive`) },
  async unarchiveProject(pid) { await post(`/api/projects/${pid}/unarchive`) },
  async createProject(body) { const p = await post<Json>('/api/projects', body); return { ...(p as unknown as Project), file_count: 0 } },
  async getProject(pid) {
    const p = await get<Json>(`/api/projects/${pid}`)
    // 景品ライブラリの数は配信者の物でどの行も同じなので、1 行だけ読む（#352、全件を取りに行かない）
    const row = (await http.myProjectsPage({ page_size: 1 })).projects[0]
    return { ...(p as unknown as Project), file_count: row?.file_count ?? 0 }
  },
  async updateProject(pid, body) { const p = await patch<Json>(`/api/projects/${pid}`, body); return { ...(p as unknown as Project), file_count: 0 } },
  deleteProject: (pid) => del(`/api/projects/${pid}`),
  exportProject: (pid, opt = {}) => get(`/api/projects/${pid}/export${qs({ participants: opt.participants || undefined, records: opt.records || undefined })}`),
  importProject: (doc, opt = {}) => post('/api/projects/import', { document: doc, include_participants: !!opt.participants, include_records: !!opt.records }),
  async importLocal(ws: Workspace) {
    const r = await post<{ project_id: number; id_mappings: { gachas: Record<string, number>; listeners: Record<string, number> } }>('/api/projects/import/local', { ...localImportBody(ws), device_key: deviceKey() })
    return { project_id: r.project_id, gacha_set_ids: r.id_mappings.gachas, target_ids: r.id_mappings.listeners }
  },

  // 景品のファイル
  listFiles: (pid, q = {}) => get(`${fbase(pid)}${qs(q)}`),
  fileContent: async (fid) => (await blobOf(`/api/files/${fid}/content`, 'file')).blob,
  // 分割で上げる（1 回 100MB の上限を越える物も上がる。かけらは 3 本ずつ、失敗はやり直す）
  async uploadFile(pid, file, stock_quantity = null, item_kind = null) {
    const s = await post<Session>(`${fbase(pid)}/uploads`, { filename: file.name, size: file.size, content_type: file.type || null, stock_quantity, item_kind })
    const todo = chunkPlan(file.size, s)
    const send = async (c: { index: number; start: number; end: number }) => {
      for (let attempt = 1; ; attempt++) {
        try { await req('PUT', `/api/uploads/${s.upload_id}/chunks/${c.index}`, undefined, { blob: file.slice(c.start, c.end) }); return }
        catch (e) { if (attempt >= 4 || !(e instanceof ApiError) || !retryable(e.status)) throw e; await new Promise((r) => setTimeout(r, 1000 * 2 ** (attempt - 1))) }
      }
    }
    try {
      await Promise.all(Array.from({ length: Math.min(3, todo.length) }, async () => { for (let c = todo.shift(); c; c = todo.shift()) await send(c) }))
      return await post<FileItem>(`/api/uploads/${s.upload_id}/complete`)
    } catch (e) {
      todo.length = 0
      await del(`/api/uploads/${s.upload_id}`).catch(() => undefined)
      throw e
    }
  },
  createTextFile: (pid, body) => post(`${fbase(pid)}/text`, body),
  renameFile: (pid, fid, original_name) => patch(`${fbase(pid)}/${fid}`, { original_name }),
  updateFileStock: (pid, fid, stock_quantity) => patch(`${fbase(pid)}/${fid}/stock`, { stock_quantity }),
  updateFileCost: (pid, fid, cost_yen) => patch(`${fbase(pid)}/${fid}/cost`, { cost_yen }),
  setPtYenRate: (pt_yen_rate) => patch('/api/me/pt-yen-rate', { pt_yen_rate }),
  updateFileKind: (pid, fid, item_kind) => patch(`${fbase(pid)}/${fid}/kind`, { item_kind }),
  updateFileTranscript: (pid, fid, transcript) => patch(`${fbase(pid)}/${fid}/transcript`, { transcript }),
  uploadFileCaption: (pid, fid, file, caption_lang = 'ja') => {
    const form = new FormData()
    form.append('file', file)
    if (caption_lang) form.append('caption_lang', caption_lang)
    return req<FileItem>('PUT', `${fbase(pid)}/${fid}/caption`, undefined, { form })
  },
  deleteFileCaption: (pid, fid) => del<FileItem>(`${fbase(pid)}/${fid}/caption`),
  deleteFile: (pid, fid) => del(`${fbase(pid)}/${fid}`),

  // レアリティ（上から順）
  async listTags(pid, sid) { const r = await get<{ items: PrizeTag[] }>(`/api/projects/${pid}/tags${sid != null ? `?gacha_set_id=${sid}` : ''}`); return [...r.items].sort((a, b) => b.sort_order - a.sort_order) },
  createTag: (pid, body) => post(`/api/projects/${pid}/tags`, body),
  updateTag: (pid, tid, body) => patch(`/api/projects/${pid}/tags/${tid}`, body),
  deleteTag: (pid, tid) => del(`/api/projects/${pid}/tags/${tid}`),

  // ガチャ。並びはサーバーの順（配信者が決めた順、#356）のまま
  async listSets(pid) {
    const [r, tags] = await Promise.all([get<{ items: Json[] }>(`/api/projects/${pid}/gacha-sets?include_distributed=true`), http.listTags(pid)])
    return r.items.map((s) => setFromServer(s, tags))
  },
  async reorderSets(pid, ids) { await put(`/api/projects/${pid}/gacha-sets/order`, { ids }) },
  async importSources(pid) { return (await get<{ items: ImportSource[] }>(`/api/projects/${pid}/gacha-sets/import-sources`)).items },
  importSets: (pid, items) => post(`/api/projects/${pid}/gacha-sets/import`, { items }),
  async getSet(pid, sid) {
    const [s, tags] = await Promise.all([get<Json>(`/api/projects/${pid}/gacha-sets/${sid}`), http.listTags(pid, sid)])
    return setFromServer(s, tags)
  },
  async createSet(pid, body) {
    // レアリティはガチャと一緒に作られるので、天井の決まりは作った後にそのガチャのレアリティで入れる
    const { tags, pity_rules, ...rest } = body
    const b = await setToServer(pid, { pt_per_roll: 300, ...rest })
    const s = await post<Json>(`/api/projects/${pid}/gacha-sets`, { name: body.name || '新しいガチャ', draw_mode: body.draw_mode ?? 'repeatable', probability_mode: 'weight', ...b, ...(tags ? { tags } : {}) })
    if (pity_rules?.length) return http.updateSet(pid, s.id as number, { pity_rules })
    return http.getSet(pid, s.id as number)
  },
  async updateSet(pid, sid, body) {
    const cur = 'pity_count' in body || 'pity_enabled' in body || 'pity_rules' in body ? await http.getSet(pid, sid) : undefined
    await patch(`/api/projects/${pid}/gacha-sets/${sid}`, await setToServer(pid, body, cur))
    return http.getSet(pid, sid)
  },
  async copySet(pid, sid, body = {}) { const s = await post<Json>(`/api/projects/${pid}/gacha-sets/${sid}/copy`, body); return http.getSet(pid, s.id as number) },
  deleteSet: (pid, sid) => del(`/api/projects/${pid}/gacha-sets/${sid}`),
  async finishSet(pid, sid) { await post(`/api/projects/${pid}/gacha-sets/${sid}/archive`) },
  async reopenSet(pid, sid) { await post(`/api/projects/${pid}/gacha-sets/${sid}/activate`) },
  finishProject: (pid) => post(`/api/projects/${pid}/finish`),
  async toWeight(pid, sid) { await post(`/api/projects/${pid}/gacha-sets/${sid}/to-weight`); return http.getSet(pid, sid) },
  async addPrize(pid, sid, body) {
    const { placeholder, ...b } = body
    if (!b.is_lose && !b.file_id && !placeholder) b.file_id = await textFileFor(pid, b.name?.trim() || '景品')
    return post(`/api/projects/${pid}/gacha-sets/${sid}/prizes`, b)
  },
  updatePrize: (pid, sid, prid, body) => patch(`/api/projects/${pid}/gacha-sets/${sid}/prizes/${prid}`, body),
  removePrize: (pid, sid, prid) => del(`/api/projects/${pid}/gacha-sets/${sid}/prizes/${prid}`),
  async reorderPrizes(pid, sid, ids) { await put(`/api/projects/${pid}/gacha-sets/${sid}/prizes/order`, { ids }); return http.getSet(pid, sid) },
  async roll(pid, sid, body) { await ensureActive(pid, sid); return rollOut(await post(`/api/projects/${pid}/gacha-sets/${sid}/roll`, rollBody(body))) },
  // テストで引くのは何も書かないので、下書きのまま送る（公開にしない, #449）
  async testRoll(pid, sid, body) { return rollOut(await post(`/api/projects/${pid}/gacha-sets/${sid}/test-roll`, rollBody(body))) },

  // メンバーごとのファイル・メンバー分の保存
  listPrizeOverrides: (pid, sid, prizeId) => get(`/api/projects/${pid}/gacha-sets/${sid}/prizes/${prizeId}/overrides`),
  setPrizeOverride: (pid, sid, prizeId, target_id, file_id) => post(`/api/projects/${pid}/gacha-sets/${sid}/prizes/${prizeId}/overrides`, { target_id, file_id }),
  removePrizeOverride: (pid, sid, prizeId, id) => del(`/api/projects/${pid}/gacha-sets/${sid}/prizes/${prizeId}/overrides/${id}`),
  memberZip: (pid, tid, range = {}) => blobOf(`/api/projects/${pid}/targets/${tid}/prizes.zip${qs(range)}`, 'prizes.zip'),

  // リスナー
  progress: (pid, sid, tid) => get(`/api/projects/${pid}/gacha-sets/${sid}/progress${qs({ target_id: tid ?? undefined })}`),
  async listTargets(pid, include_archived = false) { const r = await get<{ items: Json[] }>(`/api/projects/${pid}/targets${qs({ include_archived: include_archived || undefined })}`); return r.items.map(targetFromServer) },
  async createTarget(pid, name, discord, listenerId) { return targetFromServer(await post(`/api/projects/${pid}/targets`, { name, ...(discord ? { discord } : {}), ...(listenerId != null ? { listener_id: listenerId } : {}) })) },
  async dashboard(pid) { return get<Dashboard>(`/api/projects/${pid}/dashboard${qs({ tz_offset_min: -new Date().getTimezoneOffset() })}`) },
  createPerson: (name, discord) => post('/api/listeners', { name, ...(discord ? { discord } : {}) }),
  async listPeople(includeArchived = false) { return (await get<{ items: Person[] }>(`/api/listeners${qs({ include_archived: includeArchived || undefined })}`)).items },
  async getPerson(id) { const d = await get<PersonDetail>(`/api/listeners/${id}`); return { ...d, dl_url: abs(d.dl_url) ?? d.dl_url, share_url: abs(d.share_url), participations: d.participations.map((x) => ({ ...x, dl_url: abs(x.dl_url), share_url: abs(x.share_url) })) } },
  async renamePerson(id, name) { await patch(`/api/listeners/${id}`, { name }) },
  async mergePeople(keep, other) { await post(`/api/listeners/${keep}/merge`, { other_id: other }) },
  async archivePerson(id) { await post(`/api/listeners/${id}/archive`) },
  async restorePerson(id) { await post(`/api/listeners/${id}/restore`) },
  async rotatePersonToken(id) { const r = await post<{ id: number; dl_url: string; share_url?: string | null }>(`/api/listeners/${id}/rotate-token`); return { id: r.id, dl_url: abs(r.dl_url), share_url: abs(r.share_url) } },
  async listPtEntries(lid) { return (await get<{ items: PtEntry[] }>(`/api/listeners/${lid}/pt-entries`)).items },
  addPtEntry: (lid, body) => post(`/api/listeners/${lid}/pt-entries`, body),
  editPtEntry: (lid, eid, body) => req('PUT', `/api/listeners/${lid}/pt-entries/${eid}`, body),
  removePtEntry: (lid, eid) => del(`/api/listeners/${lid}/pt-entries/${eid}`),
  ptBulk: (body) => post('/api/listeners/pt-bulk', body),
  async resolveShort(code) { return (await get<{ to: string }>(`/api/s/${encodeURIComponent(code)}`)).to },
  async personLinks(token) { const r = await get<{ name: string; streamer_name: string | null; links: MyLink[] }>(`/api/dl-all/${encodeURIComponent(token)}`); return { ...r, links: r.links.map((l) => ({ ...l, dl_url: abs(l.dl_url) })) } },
  // Discord の Bot
  discordState: () => get('/api/discord'),
  discordLink: (code, state) => post('/api/discord/link', { code, state }),
  discordUnlink: () => del('/api/discord'),
  discordChannels: (gid) => get(`/api/discord/channels${gid ? `?guild_id=${encodeURIComponent(gid)}` : ''}`),
  async saveDiscordSettings(body) { await req('PUT', '/api/discord/settings', body) },
  async discordUnlinkGuild(gid) { await del(`/api/discord/guilds/${encodeURIComponent(gid)}`) },
  async saveDiscordPrefs(body) { await req('PUT', '/api/discord/preferences', body) },
  async discordMembers(gid) { return (await get<{ items: import('./types.ts').DiscordMember[] }>(`/api/discord/members${gid ? `?guild_id=${encodeURIComponent(gid)}` : ''}`)).items },
  async setMemberChannel(lid, discord, gid) { await req('PUT', `/api/discord/members/${lid}${gid ? `?guild_id=${encodeURIComponent(gid)}` : ''}`, { discord }) },
  testMember: (lid, gid) => post(`/api/discord/members/${lid}/test${gid ? `?guild_id=${encodeURIComponent(gid)}` : ''}`),
  async discordProjects() { return (await get<{ items: import('./types.ts').DiscordProjectGuild[] }>('/api/discord/projects')).items },
  async projectDiscordGuild(pid) { return (await get<{ guild_id: string | null }>(`/api/projects/${pid}/discord/guild`)).guild_id },
  async saveProjectDiscordGuild(pid, gid) { await req('PUT', `/api/projects/${pid}/discord/guild`, { guild_id: gid }) },
  discordGuildMembers: () => get('/api/discord/guild-members'),
  async discordMessage(pid) { return (await get<{ template: string | null }>(`/api/projects/${pid}/discord/message`)).template },
  async saveDiscordMessage(pid, template) { return (await put<{ template: string | null }>(`/api/projects/${pid}/discord/message`, { template })).template },
  discordFeed: (pid) => get(`/api/projects/${pid}/discord/feed`),
  saveDiscordFeed: (pid, body) => req('PUT', `/api/projects/${pid}/discord/feed`, body),
  watchState: (pid) => get(`/api/projects/${pid}/watch`),
  saveWatch: (pid, body) => req('PUT', `/api/projects/${pid}/watch`, body),
  publicWatch: (code) => get(`/api/public/watch/${encodeURIComponent(code)}`),
  linkTargetChannel: (pid, tid, discord) => req('PUT', `/api/projects/${pid}/targets/${tid}/discord-channel`, { discord }),
  async renameTarget(pid, tid, name) { return targetFromServer(await patch(`/api/projects/${pid}/targets/${tid}`, { name })) },
  archiveTarget: (pid, tid) => del(`/api/projects/${pid}/targets/${tid}`),
  async rotateToken(pid, tid) { return targetFromServer(await post(`/api/projects/${pid}/targets/${tid}/rotate-token`)) },
  async addCommonFile(pid, tid, file_id) { return targetFromServer(await post(`/api/projects/${pid}/targets/${tid}/common-files`, { file_id })) },
  async removeCommonFile(pid, tid, file_id) { return targetFromServer(await del(`/api/projects/${pid}/targets/${tid}/common-files`, { file_id })) },

  // 履歴
  history: (pid, q = {}) => get(`/api/projects/${pid}/gacha-history${qs(q)}`),
  historyDraws: (pid, q = {}) => get(`/api/projects/${pid}/gacha-history/draws${qs(q)}`),
  allHistoryDraws: (q = {}) => get(`/api/gacha-history/draws${qs(q)}`),
  getDraw: (pid, ref) => get(`/api/projects/${pid}/draws/${encodeURIComponent(ref)}`),
  editDraw: (pid, ref, action, body) => post(`/api/projects/${pid}/draws/${encodeURIComponent(ref)}/${action}`, body),
  resendDraw: (pid, ref) => post(`/api/projects/${pid}/draws/${encodeURIComponent(ref)}/resend`),

  // 受け取り（ログイン不要）
  async dlPage(token) { const p = await get<DLPage>(`/api/dl/${encodeURIComponent(token)}`); rememberColors(token, p); return p },
  downloadInfo: (token) => get(`/api/download/${encodeURIComponent(token)}/info`),
  dlHistory: (token) => get(`/api/download/${encodeURIComponent(token)}/gacha-history`),
  dlHistoryRolls: (token, sid, kind, offset) => get(`/api/download/${encodeURIComponent(token)}/gacha-history/rolls?gacha_set_id=${sid}&kind=${kind}&offset=${offset}`),
  downloadZip: (token, gacha_set_id) => blobOf(`/api/download/${encodeURIComponent(token)}${qs({ gacha_set_id })}`, 'gachabox.zip'),
  downloadFile: (token, fid) => blobOf(`/api/download/${encodeURIComponent(token)}/file/${fid}`, 'file'),
  mediaUrl: (token, fid) => `/api/download/${encodeURIComponent(token)}/file/${fid}`,
  captionUrl: (token, fid) => `/api/download/${encodeURIComponent(token)}/file/${fid}/caption`,
  tagColors: (token) => colorCache.get(token) ?? {},

  // 公開一覧
  publicPage: (pid) => get(`/api/public/projects/${pid}`),
  publicHistory: (pid, q = {}) => get(`/api/public/projects/${pid}/history${qs(q)}`),
  async publicProjects(search) { const r = await get<{ items: PublicProject[] }>(`/api/projects${qs({ search, page_size: 100 })}`); return r.items },

  // 好きな物と交換の天井（交換待ち）
  async pityGrants(pid, sid) { const r = await get<{ items: PityGrant[] }>(`/api/projects/${pid}/gacha-sets/${sid}/pity-grants?status=pending`); return r.items },
  async choosePityGrant(pid, sid, gid, prize_id) { await post(`/api/projects/${pid}/gacha-sets/${sid}/pity-grants/${gid}/choose`, { prize_id }) },

  // Discord

  // 招待
  myInvitations: () => get('/api/auth/invitations'),
  async createInvitation(body) { return inviteUrl(await post('/api/auth/invitations', body)) },
  deleteInvitation: (id) => del(`/api/auth/invitations/${id}`),

  // サイト管理
  adminStats: () => get('/api/auth/admin/stats'),
  adminUsage: (q) => get(`/api/auth/admin/stats/usage${qs(q)}`),
  planView: () => req('POST', '/api/metrics/plan-view'),
  adminUsers: () => get('/api/auth/admin/users'),
  adminCreateUser: (body) => post('/api/auth/admin/users', body),
  async adminSetRole(id, site_role) { await patch(`/api/auth/admin/users/${id}/role${qs({ site_role })}`, {}) },
  async adminSetActive(id, is_active) { await patch(`/api/auth/admin/users/${id}/active${qs({ is_active })}`, {}) },
  async adminSetStorage(id, b) { await patch(`/api/auth/admin/users/${id}/storage`, { storage_quota_bytes: b.storage_quota_bytes, file_expiry_days: b.file_expiry_days, reset_quota: b.storage_quota_bytes == null, reset_expiry: b.file_expiry_days == null }) },
  async adminSetPassword(id, new_password) { await patch(`/api/auth/admin/users/${id}/password`, { new_password }) },
  adminDeleteUser: (id) => del(`/api/auth/admin/users/${id}`),
  adminInvitations: () => get('/api/auth/admin/invitations'),
  async adminCreateInvitation(body) { return inviteUrl(await post('/api/auth/admin/invitations', body)) },
  adminDeleteInvitation: (id) => del(`/api/auth/admin/invitations/${id}`),
  adminDiscord: () => get('/api/auth/admin/discord'),
  adminSaveDiscord: (body) => req('PUT', '/api/auth/admin/discord', body),
  adminGuestLinks: (q) => get(`/api/auth/admin/guest-links${qs(q)}`),
  adminStopGuestLink: (id) => post(`/api/auth/admin/guest-links/${id}/disable`),

  // 自分の景品
  async addMyLink(link) {
    const r = await post<{ id: number }>('/api/me/receive-links', { link })
    const row = (await http.myLinks()).find((x) => x.id === r.id)
    if (!row) throw new ApiError(404, '無効な受け取りリンクです')
    return row
  },
  async myLinks() { const r = await get<MyLink[]>('/api/me/receive-links'); return r.map((x) => ({ ...x, dl_url: abs(x.dl_url) })) },
  removeMyLink: (id) => del(`/api/me/receive-links/${id}`),

  // 配信予定（#391）
  async listSchedules() { return (await get<{ items: Schedule[] }>('/api/schedules')).items },
  createSchedule: (b) => post('/api/schedules', b),
  updateSchedule: (id, b) => put(`/api/schedules/${id}`, b),
  deleteSchedule: (id) => del(`/api/schedules/${id}`),
  async occurrences(start, end) { return (await get<{ items: Occurrence[] }>(`/api/schedules/occurrences${qs({ start, end })}`)).items },
  skipDate: (id, date) => post(`/api/schedules/${id}/skips`, { date }),
  unskipDate: (id, date) => del(`/api/schedules/${id}/skips/${date}`),

  // 端末のガチャ: 押したリスナーの、そのガチャの記録だけを送って受け取りリンクを出す（#107）
  async publishDraw(ws, gachaId, listenerId, guest) {
    const g = ws.gachas.find((x) => x.local_id === gachaId)
    const l = ws.listeners.find((x) => x.local_id === listenerId)
    if (!g || !l) throw new ApiError(404, 'ガチャかメンバーが見つかりません')
    const tags = new Map(ws.tags.map((t) => [t.local_id, t]))
    const draws = ws.draws.filter((d) => d.gacha_local_id === gachaId && d.listener_local_id === listenerId).map((d) => ({
      local_id: d.local_id, at: d.at, kind: d.kind, pt_spent: d.pt_spent,
      results: d.results.flatMap((r) => {
        const p = g.prizes.find((x) => x.local_id === r.prize_local_id)
        if (!p) return [] // 好きな物と交換（端末では景品が決まっていない）は送らない
        const t = p.tag_local_id && !p.is_lose ? tags.get(p.tag_local_id) : undefined
        return [{ name: p.name, is_lose: p.is_lose, is_pity: r.is_pity, tag: t ? { name: t.name, color: t.color, sort_order: t.sort_order } : null }]
      }),
    }))
    const r = await post<{ dl_url: string; share_url?: string | null; expires_at?: string | null }>('/api/local-links', { device_key: deviceKey(), gacha_name: g.name || 'ガチャ', listener_name: l.name, draws, guest })
    const url = abs(r.dl_url)!
    return { dl_url: url, share_url: abs(r.share_url), token: url.split('/dl/')[1] ?? '', expires_at: r.expires_at ?? null }
  },
  async claimDevice() { return (await post<{ project_id: number } | undefined>('/api/local-links/claim', { device_key: deviceKey() })) !== undefined },
  openedAt: () => null,
}
