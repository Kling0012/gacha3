// サーバーの代わり（デモ用）。中身は localStorage の 'gachabox-demo:server:v2' に置き、本物のサーバーには何も送らない。
// 決まりは gacha3 master の backend と docs/spec-p0.md に合わせてある（抽選は src/domain/draw.ts をそのまま使う）。
// 見本: demo@example.com / password1234（イベント・ガチャ・リスナー・履歴入り）、受け取り /#/dl/demo、招待 /#/invite?token=demo、再設定の認証コード 123456。
import { TEMPLATE_MAX } from '../domain/discordMessage.ts'
import { groupDraws, mergeDraws } from '../domain/historyDraws.ts'
import { countOf, importRecords, tallyOf } from '../domain/tally.ts'
import type { Draw, Gacha, PityRule, Prize, Tag, Workspace } from '../domain/types.ts'
import { exhaustibleLeft, listenerState, pityRolls, roll as rollLocal, RollError, toDraw, type RollRequest } from '../domain/draw.ts'
import { nameKey, sameName } from '../domain/names.ts'
import { LOSE_TAG_ID, tagsForServer } from '../domain/tags.ts'
import {
  ApiError, type Api, type AuthUser, type DLFile, type DLHistorySet, type DLPage, type DLProfile, type DLText, type FileItem, type GachaPrize, type GachaSet,
  type DiscordChannel, type DiscordChannels, type DiscordForTarget, type HistoryItem, type MyLink, type PrizeOverride, type PrizeTag, type Profile, type Project, type RollBody, type RollResponse, type ServerPityRule, type Target,
  type Occurrence, type Schedule, type ScheduleIn,
} from './types.ts'
import { itemsOf } from '../domain/rollItems.ts'
import { pickupWeights } from '../domain/rateSim.ts'
import { addDays, mondayOf, validateSchedule, weekdayOf } from '../domain/schedule.ts'

interface DBDraw { id: number; gacha_set_id: number; target_id: number; kind: Draw['kind']; pt_spent: number; paid_rolls: number; haipos_rolls: number; created_at: string; results: { prize_id: number | null; is_pity: boolean; pity_rule_index: number | null }[] }
interface DBTarget { id: number; project_id: number; name: string; dl_token: string; is_archived: boolean; archived_at: string | null; archived_name: string | null; created_at: string; updated_at: string | null; receive_last_opened_at: string | null; common: { file_id: number; added_at: string }[] }
/** 取り込みの開始値（サーバーの GachaTargetTally、#228）。記録から消えた分。prizes は景品 id → 出た数 */
interface DBTally { paid_rolls: number; pt_spent: number; haipos_used: boolean; prizes: Record<string, number> }
interface DBOverride { id: number; prize_id: number; target_id: number; file_id: number }
/** 好きな物と交換の権利（サーバーの GachaPityGrant、#706）。景品は選んだ時に決まる */
interface DBGrant { id: number; gacha_set_id: number; target_id: number; status: 'pending' | 'granted'; gacha_prize_id: number | null; created_at: string; granted_at: string | null }
// sort_order が無い古い保存は 0 として id 順に並ぶ
type DBSet = Omit<GachaSet, 'prizes' | 'roll_count' | 'duplicate_count' | 'has_rolls' | 'can_edit' | 'sort_order' | 'last_rolled_at'> & { sort_order?: number }
interface LocalReceive { listener_local_id: string; opened_at: string | null; expires_at?: string | null; project_name: string; streamer_name: string | null; target_name: string; items: { id: number; name: string; tag: string | null; color: string | null; set: string; set_id: number; at: string; lose: boolean; pity: boolean }[] }
interface DB {
  v: 2; seq: number; session: number | null
  users: { id: number; email: string; password: string; username: string | null; pt_yen_rate?: number | null; profile?: Profile }[]
  // shortcut: solo（単体のガチャの隠れたイベント、#346 案 A）は取り込みだけが見る。デモは単体を作らないので、一覧から外す処理は入れていない
  projects: { id: number; owner: number; name: string; description: string | null; status: string; created_at: string; pinned?: boolean; last_used_at?: string | null; solo?: boolean }[]
  files: FileItem[]; tags: PrizeTag[]; sets: DBSet[]; prizes: GachaPrize[]; targets: DBTarget[]; draws: DBDraw[]
  resets: { email: string; code: string; tries: number }[]
  invites: { token: string; email: string | null; expires_at: string; used: boolean }[]
  links: (MyLink & { user_id: number; token: string })[]
  local: Record<string, LocalReceive>
  watch?: Record<number, { on: boolean; code: string }>
  /** メンバーごとのファイル（#383） */
  overrides?: DBOverride[]
  /** 好きな物と交換の交換待ちと、選んで済んだ権利（#706） */
  grants?: DBGrant[]
  /** 取り込みの開始値: ガチャ id → メンバー id → 累計（#562） */
  tallies?: Record<string, Record<string, DBTally>>
  // デモの Discord（偽のサーバー。本物の Discord には何も送らない）。ch はリスナー（デモでは target）→ チャンネル
  discord?: { pg?: Record<number, string | null>; guild: { id: string; name: string } | null; category_ids: string[]; chans: DiscordChannel[]; ch: Record<number, string>; send_link?: boolean; sent?: Record<number, string>; visible?: string[] | null; feed?: Record<number, string>; msg?: Record<number, string> }
  schedules?: DBSchedule[]
}
type DBSchedule = Schedule & { owner: number }

const KEY = 'gachabox-demo:server:v2'
const now = () => new Date().toISOString()
function load(): DB {
  try { const s = localStorage.getItem(KEY); if (s) { const d = JSON.parse(s); if (d?.v === 2) return d } } catch { /* 保存できない端末はメモリだけ */ }
  return seed()
}
function save() { try { localStorage.setItem(KEY, JSON.stringify(db)) } catch { /* 無視 */ } }
const wait = (ms = 140) => new Promise((r) => setTimeout(r, ms)).then(() => { db = load() })
const nid = () => db.seq++
const token = () => [...crypto.getRandomValues(new Uint8Array(12))].map((b) => b.toString(16).padStart(2, '0')).join('')
const dlUrl = (t: string) => `${location.origin}${location.pathname}#/dl/${t}`
// 初期データ（seed）が token() を使うので、ここより後で読み込む
let db: DB = load()

function me(): AuthUser {
  const u = db.users.find((x) => x.id === db.session)
  if (!u) throw new ApiError(401, 'ログインしてください')
  return { id: u.id, email: u.email, username: u.username }
}
/** ログイン中の行（設定を持つ方） */
function meRow() {
  const id = me().id
  return db.users.find((x) => x.id === id)!
}
/** デモの受け取りページのアイコン（本物はサーバーが画像を縮めて返す） */
const demoIcon = (fid: number) => `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="hsl(${(fid * 47) % 360} 70% 70%)"/></svg>`)}`
// 景品ライブラリ: 持ち主（無ければ上げたイベントの持ち主）が自分の景品ファイル
function mineFile(f: FileItem) {
  const u = me()
  return f.owner_id != null ? f.owner_id === u.id : db.projects.some((p) => p.id === f.project_id && p.owner === u.id)
}
function owned(pid: number) {
  const u = me()
  const p = db.projects.find((x) => x.id === pid)
  if (!p) throw new ApiError(404, 'イベントが見つかりません')
  if (p.owner !== u.id) throw new ApiError(403, 'この操作にはイベントオーナー権限が必要です')
  return p
}
// サーバーの prize_tag._same_scope と同じ: ガチャのレアリティはそのガチャの中、分ける前の残りはイベントの残りの中で名前が重ならない
function tagNameFree(pid: number, sid: number | null | undefined, name: string, self: number | null) {
  if (db.tags.some((t) => t.id !== self && t.name === name && (sid != null ? t.gacha_set_id === sid : t.project_id === pid && t.gacha_set_id == null))) {
    throw new ApiError(400, `タグ「${name}」は既に存在します`)
  }
}
function setOf(pid: number, sid: number) {
  owned(pid)
  const s = db.sets.find((x) => x.id === sid && x.project_id === pid)
  if (!s) throw new ApiError(404, 'ガチャセットが見つかりません')
  return s
}
function targetOf(pid: number, tid: number) {
  owned(pid)
  const t = db.targets.find((x) => x.id === tid && x.project_id === pid)
  if (!t) throw new ApiError(404, '対象者が見つかりません')
  return t
}
function prizeOf(pid: number, sid: number, prizeId: number) {
  const s = setOf(pid, sid)
  const p = db.prizes.find((x) => x.id === prizeId && x.gacha_set_id === s.id)
  if (!p) throw new ApiError(404, '景品が見つかりません')
  return p
}
// その人がこの景品で受け取るファイル: 割当があれば割当、無ければ景品のファイル（#383）
const fileFor = (tid: number, p: GachaPrize) => db.overrides?.find((x) => x.target_id === tid && x.prize_id === p.id)?.file_id ?? p.file_id
function overrideOut(row: DBOverride): PrizeOverride {
  const t = db.targets.find((x) => x.id === row.target_id)
  const f = db.files.find((x) => x.id === row.file_id)
  if (!t || !f) throw new ApiError(404, '割当が見つかりません')
  return { id: row.id, target_id: t.id, target_name: t.is_archived ? t.archived_name ?? t.name : t.name, file_id: f.id, file_name: f.original_name, file_type: f.file_type }
}

// ---- 応答の形を作る
function projectOut(p: DB['projects'][number]): Project {
  return { id: p.id, name: p.name, description: p.description, status: p.status, created_at: p.created_at, pinned: !!p.pinned, last_used_at: p.last_used_at ?? null,
    target_count: db.targets.filter((t) => t.project_id === p.id && !t.is_archived).length,
    file_count: db.files.filter((f) => f.project_id === p.id).length,
    gacha_set_count: db.sets.filter((s) => s.project_id === p.id).length }
}
/** 被り = 当たりの数 − 当たりの景品の種類（ハズレは数えない）。 */
const dupOf = (wins: (string | number)[]) => wins.length - new Set(wins).size
function setOut(s: DBSet): GachaSet {
  const prizes = db.prizes.filter((p) => p.gacha_set_id === s.id)
  const total = prizes.reduce((a, p) => a + p.weight, 0)
  const draws = db.draws.filter((d) => d.gacha_set_id === s.id)
  const rolls = draws.reduce((a, d) => a + d.results.length, 0)
  const wonBy = new Map<number, number[]>()
  for (const d of draws) for (const r of d.results) {
    const p = r.prize_id ? prizes.find((x) => x.id === r.prize_id) : undefined
    if (p && !p.is_lose) wonBy.set(d.target_id, [...(wonBy.get(d.target_id) ?? []), p.id])
  }
  const duplicate_count = [...wonBy.values()].reduce((a, w) => a + dupOf(w), 0)
  const last = draws.reduce<string | null>((a, d) => (a && a > d.created_at ? a : d.created_at), null)
  const eff = pickupWeights(prizes.map((p) => ({ id: String(p.id), tag: p.tag_id == null ? null : String(p.tag_id), weight: p.weight, pickup: !!p.is_pickup && !p.is_lose, lose: p.is_lose })), s.pickup_rate ?? 200)
  return { ...structuredClone(s), pickup_rate: s.pickup_rate ?? 200, discord_new_only: !!s.discord_new_only, pity_counts_free: !!s.pity_counts_free, sort_order: s.sort_order ?? 0, last_rolled_at: last, prizes: prizes.map((p) => ({ ...p, calculated_probability: total ? Math.round(((eff.get(String(p.id)) ?? 0) / total) * 10000) / 100 : 0 })), roll_count: rolls, duplicate_count, has_rolls: hasRolls(s.id), can_edit: !hasRolls(s.id) /* サーバーは not has_rolls（#543） */ }
}
/** 景品の重み。サーバー（schemas/gacha.py）と同じく 0 以上の整数だけを受け付ける。0 = ふだんは出ない（#544） */
function weightOf(v: number): number {
  if (!Number.isInteger(v) || v < 0) throw new ApiError(422, '重みは 0 以上の整数にしてください')
  return v
}
/** 一度でも引いたガチャ（setOut の has_rolls と同じ）。サーバーは景品の足し引き・確率に効く欄の変更を断る（#543）。取り込みの開始値だけのガチャも（#228・#562） */
const hasRolls = (sid: number) => db.draws.some((d) => d.gacha_set_id === sid && d.results.length > 0) || !!db.tallies?.[sid]
/** 引いた後も直せる景品の欄（サーバーの routers/gacha.py update_prize と同じ） */
const EDITABLE_AFTER_ROLLS = new Set(['name', 'description', 'lose_message', 'comp_eligible', 'file_id'])
/** 引いた後も変えられるガチャの欄（サーバーの routers/gacha.py LOOKS と gacha_engine.py PRICE_OK、前の名前で） */
const PRICE_OK_AFTER_ROLLS = new Set(['name', 'description', 'show_rates', 'discord_new_only', 'pt_per_roll', 'bundles', 'comp_pt'])
const nextOrder = (pid: number) => Math.max(-1, ...db.sets.filter((x) => x.project_id === pid).map((x) => x.sort_order ?? 0)) + 1
// コピー: レアリティと景品を写し、そのイベントの並びの最後に入れる
function cloneSet(s: DBSet, pid: number, name: string, draw_mode: GachaSet['draw_mode']) {
  const c: DBSet = { ...structuredClone(s), id: nid(), project_id: pid, name, draw_mode, status: 'draft', source_set_id: s.id, created_at: now(), sort_order: nextOrder(pid) }
  db.sets.push(c)
  const tm = new Map<number, number>()
  for (const t of db.tags.filter((x) => x.gacha_set_id === s.id)) { const id = nid(); tm.set(t.id, id); db.tags.push({ ...t, id, project_id: pid, gacha_set_id: c.id, created_at: now() }) }
  const pm = new Map<number, number>()
  for (const p of db.prizes.filter((x) => x.gacha_set_id === s.id)) { const id = nid(); pm.set(p.id, id); db.prizes.push({ ...p, id, gacha_set_id: c.id, tag_id: p.tag_id != null ? tm.get(p.tag_id) ?? p.tag_id : null, created_at: now() }) }
  // 天井の「〜以上」「この景品」は写したレアリティ・景品を指す（サーバーの remap_rule_tags・remap_rule_prizes、#581）。写した先の無い参照はそのまま
  for (const r of c.pity_rules) {
    if (r.reward.kind === 'tag_at_least') r.reward.tag_id = tm.get(r.reward.tag_id) ?? r.reward.tag_id
    else if (r.reward.kind === 'prize') r.reward.prize_id = pm.get(r.reward.prize_id) ?? r.reward.prize_id
  }
  // メンバーごとのファイル（#383）: 同じイベントの複製はメンバーが同じなので、写した景品に付け替えて写す（別のイベントへは写さない、サーバーと同じ）
  if (pid === s.project_id) for (const o of (db.overrides ?? []).filter((x) => pm.has(x.prize_id))) db.overrides!.push({ ...o, id: nid(), prize_id: pm.get(o.prize_id)! })
  return c
}
// ---- デモの Discord
const D_PER_CATEGORY = 50
const D_CATS: Record<string, string> = { '50': '個人', '70': '個人2' }
function dsc() {
  return (db.discord ??= { guild: null, category_ids: [], ch: {}, chans: [
    { id: '51', name: 'みるく', parent_id: '50', category: '個人' }, { id: '52', name: 'あお', parent_id: '50', category: '個人' },
    { id: '53', name: '雑談', parent_id: null, category: null },
  ] })
}
function dGuild() {
  const d = dsc()
  if (!d.guild) throw new ApiError(409, '先に Bot をサーバーに招待してください')
  return d
}
function dChannelFor(name: string, opt: DiscordForTarget): string {
  const d = dGuild()
  if ('channel_id' in opt) {
    if (!d.chans.some((c) => c.id === opt.channel_id)) throw new ApiError(422, 'このサーバーのテキストチャンネルを選んでください')
    return opt.channel_id
  }
  if (!d.category_ids.length) throw new ApiError(409, 'Discord の設定で、チャンネルを作るカテゴリを選んでください')
  const cat = d.category_ids.find((k) => d.chans.filter((c) => c.parent_id === k).length < D_PER_CATEGORY)
  if (!cat) throw new ApiError(409, '選んだカテゴリがどれもいっぱいです。Discord で新しいカテゴリを作って選んでください')
  const c = { id: String(1000 + nid()), name: name.trim().toLowerCase().replace(/\s+/g, '-'), parent_id: cat, category: D_CATS[cat] }
  d.chans.push(c)
  return c.id
}
function dSet(id: number, discord: DiscordForTarget | null, name: string) {
  const d = dsc()
  if (discord == null) delete d.ch[id]
  else d.ch[id] = dChannelFor(name, discord)
  save()
  return { discord_channel_id: d.ch[id] ?? null }
}

function targetOut(t: DBTarget): Target {
  const ds = db.draws.filter((d) => d.target_id === t.id)
  const won = ds.flatMap((d) => d.results).map((r) => db.prizes.find((p) => p.id === r.prize_id)).filter((p) => p && !p.is_lose)
  const { common: _c, ...rest } = t
  return { ...rest, dl_url: t.is_archived ? null : dlUrl(t.dl_token), prize_count: won.length,
    file_count: new Set([...won.map((p) => fileFor(t.id, p!)).filter(Boolean), ...t.common.map((c) => c.file_id)]).size,
    total_pt_spent: ds.reduce((a, d) => a + d.pt_spent, 0), discord_channel_id: db.discord?.ch[t.id] ?? null }
}

// ---- サーバーのガチャ → ローカルの形（抽選をローカルと同じ決まりで回すため）
const tl = (id: number) => `t${id}`, pl = (id: number) => `p${id}`, ll = (id: number) => `l${id}`
function toLocal(s: DBSet): { ws: Workspace; g: Gacha } {
  const tags: Tag[] = db.tags.filter((t) => t.project_id === s.project_id).map((t) => ({ local_id: tl(t.id), name: t.name, color: t.color ?? '#64748b', probability: t.probability ?? 0, sort_order: t.sort_order }))
  tags.push({ local_id: LOSE_TAG_ID, name: 'ハズレ', color: '#9ca3af', probability: 0, sort_order: 0 })
  const ps = db.prizes.filter((p) => p.gacha_set_id === s.id)
  // 在庫はファイルごとの残り（サーバーと同じ、#584）。端末の抽選は景品ごとに「このガチャで出た数」で数えるので、上限は残り＋このガチャで出た数（取り込みの累計も）
  const given = new Map<number, number>()
  for (const d of db.draws) if (d.gacha_set_id === s.id) for (const r of d.results) if (r.prize_id != null) given.set(r.prize_id, (given.get(r.prize_id) ?? 0) + 1)
  for (const t of Object.values(db.tallies?.[s.id] ?? {})) for (const [id, n] of Object.entries(t.prizes)) given.set(Number(id), (given.get(Number(id)) ?? 0) + n)
  const stockOf = (p: GachaPrize) => { const left = p.file_id ? db.files.find((f) => f.id === p.file_id)?.stock_quantity ?? null : null; return left == null ? null : left + (given.get(p.id) ?? 0) }
  // ピックアップは重みの倍率として抽選に入れる。出る確率の表示と同じ重み（サーバーと同じ、#515）
  const eff = pickupWeights(ps.map((p) => ({ id: String(p.id), tag: p.tag_id == null ? null : String(p.tag_id), weight: p.weight, pickup: !!p.is_pickup && !p.is_lose, lose: p.is_lose })), s.pickup_rate ?? 200)
  const prizes: Prize[] = ps.map((p) => ({
    local_id: pl(p.id), name: p.name, tag_local_id: p.is_lose ? LOSE_TAG_ID : p.tag_id ? tl(p.tag_id) : null, weight: eff.get(String(p.id)) ?? p.weight, is_lose: p.is_lose, lose_message: p.lose_message,
    stock_quantity: stockOf(p), comp_eligible: p.comp_eligible ?? true,
    // 同じファイルの当たりは 1 回の引きの中でも 1 つの在庫として数える（サーバーの remaining_stock_by_file_id、#609）
    stock_key: p.file_id != null && !p.is_lose ? `f${p.file_id}` : null,
  }))
  const pity_rules: PityRule[] = s.pity_rules.map((r) => ({ type: r.type, n: r.n, quantity: r.quantity, include_haipos: !!r.include_haipos,
    reward: r.reward.kind === 'tag_at_least' ? { kind: 'tag_at_least', tag_local_id: tl(r.reward.tag_id) } : r.reward.kind === 'prize' ? { kind: 'prize', prize_local_id: pl(r.reward.prize_id) } : { kind: 'choice' } }))
  const g: Gacha = { local_id: `g${s.id}`, name: s.name, draw_mode: s.draw_mode, probability_mode: s.probability_mode, pity_count: s.pity_enabled ? s.pity_count : null, pity_rules, pity_counts_free: !!s.pity_counts_free,
    pt: { pt_per_roll: s.pt_per_roll, bundles: s.bundles, comp_pt: s.comp_pt, haipos_free_rolls: s.haipos_free_rolls }, prizes }
  const draws: Draw[] = db.draws.filter((d) => d.gacha_set_id === s.id).map((d) => ({ local_id: `d${d.id}`, gacha_local_id: g.local_id, listener_local_id: ll(d.target_id), kind: d.kind, pt_spent: d.pt_spent, paid_rolls: d.paid_rolls, haipos_rolls: d.haipos_rolls, at: d.created_at,
    results: d.results.map((r) => ({ prize_local_id: r.prize_id ? pl(r.prize_id) : null, is_pity: r.is_pity, pity_rule_index: r.pity_rule_index ?? undefined })) }))
  const listeners = db.targets.filter((t) => t.project_id === s.project_id).map((t) => ({ local_id: ll(t.id), name: t.name }))
  // 取り込みの開始値も、端末の累計と同じ形で数えに入れる（天井・配ポス・引切・在庫、#562）
  const tallies = Object.fromEntries(Object.entries(db.tallies?.[s.id] ?? {}).map(([tid, t]) => [ll(Number(tid)), {
    rolls: t.paid_rolls, paid: t.paid_rolls, pt: t.pt_spent, haipos: t.haipos_used ? 1 : 0, prizes: Object.fromEntries(Object.entries(t.prizes).map(([id, n]) => [pl(Number(id)), n])) }]))
  return { ws: { format: 'gacha3-local', version: 1, exported_at: now(), name: '', tags, gachas: [g], listeners, draws, tallies: { [g.local_id]: tallies } }, g }
}

function doRoll(pid: number, sid: number, body: RollBody, write: boolean): RollResponse {
  const s = setOf(pid, sid)
  // 試しでまだいない人（D16）: 何も作らない仮の人
  if (body.target_id == null && write) throw new ApiError(400, 'メンバーを選んでください')
  const t = body.target_id == null ? { id: -1, name: body.name?.trim() || '試し', is_archived: false, dl_token: '' } : targetOf(pid, body.target_id)
  if (t.is_archived) throw new ApiError(400, 'アーカイブされた対象者では回せません')
  if (s.status === 'distributed') throw new ApiError(400, 'このガチャは終了しています')
  const { ws, g } = toLocal(s)
  if (!g.prizes.length) throw new ApiError(400, '景品がありません')
  let req: RollRequest
  if ('comp' in body) req = { mode: 'comp' }
  else if ('pt' in body) req = { mode: 'pt', pt: body.pt, haipos: body.haipos }
  else if ('count' in body) {
    if (body.count < 1) throw new ApiError(422, '1 回以上にしてください')
    req = { mode: 'count', count: body.count, haipos: body.haipos }
  } else req = { mode: 'haipos' }
  const left = exhaustibleLeft(ws, g, ll(t.id))
  let o
  const scope = s.draw_mode === 'exhaustible_set' ? '全体で引切' : '1 人ごとに引切'
  try { o = rollLocal(ws, g, ll(t.id), req) } catch (e) {
    if (e instanceof RollError) {
      // サーバーは残り 0 回で断る（端末は引ける分だけ引く、#124-3）
      if (left === 0 && req.mode !== 'comp') throw new ApiError(400, `${scope}の残り抽選可能回数は 0 回です`)
      throw new ApiError(e.message.includes('使用済み') ? 409 : 422, e.message)
    }
    throw e
  }
  // 端末は引ける分だけ引くが、サーバーは残りより多く頼んだら 400 で断る。ここはサーバーの真似なので断る。
  // 例外は「残り全部確定」がこの回で届く時だけ（有料の頼んだ数を残りまでにして数える。サーバーの roll_gacha の pity_triggered と同じ、#587）。
  // 「無料の回も含める」ガチャは配ポスの無料分も頼んだ数に入れる（サーバーの paid_planned、#705）
  if (left != null && req.mode !== 'comp') {
    const asked = { paid: o.paid_rolls + o.undrawn.paid, haipos: o.haipos_rolls + o.undrawn.haipos }
    const paidBefore = pityRolls(g, listenerState(ws, g.local_id, ll(t.id)))
    const planned = asked.paid + (g.pity_counts_free ? asked.haipos : 0)
    const pityTriggered = !!g.pity_count && paidBefore < g.pity_count && g.pity_count <= paidBefore + Math.min(planned, left)
    if (!pityTriggered && asked.paid + asked.haipos > left) throw new ApiError(400, `${scope}の残り抽選可能回数は ${left} 回です`)
  }
  const before = db.draws.filter((d) => d.gacha_set_id === s.id && d.target_id === t.id).reduce((a, d) => a + d.results.length, 0)
  // 好きな物と交換の天井（景品の無い行）は結果にも記録にも入れず、交換待ちとして持つ（サーバーの create_choice_pity_grant と同じ、#706）
  const drawn = o.results.filter((r) => r.prize_local_id != null)
  const choices = o.results.length - drawn.length
  const results = drawn.map((r, i) => {
    const p = r.prize_local_id ? db.prizes.find((x) => pl(x.id) === r.prize_local_id) : undefined
    const tag = p?.tag_id ? db.tags.find((x) => x.id === p.tag_id) : undefined
    return { roll_number: before + i + 1, prize_id: p?.id ?? null, prize_name: p?.name ?? '好きな物と交換', is_lose: !!p?.is_lose, file_id: p?.file_id ?? null, lose_message: p?.lose_message ?? null,
      is_pity: r.is_pity, pity_rule_index: r.pity_rule_index ?? null, tag: tag ? { id: tag.id, name: tag.name, color: tag.color } : null }
  })
  let draw_id: number | null = null
  // 結果が 0 個の引き（渡す物が無いコンプ）は記録しない（サーバーと同じ、#612）
  if (write && results.length) {
    const d = toDraw(o, g.local_id, ll(t.id), 'x')
    draw_id = nid()
    db.draws.push({ id: draw_id, gacha_set_id: s.id, target_id: t.id, kind: d.kind, pt_spent: d.pt_spent, paid_rolls: d.paid_rolls, haipos_rolls: d.haipos_rolls, created_at: d.at,
      results: results.map((r) => ({ prize_id: r.prize_id, is_pity: r.is_pity, pity_rule_index: r.pity_rule_index })) })
    // 渡した分だけファイルの在庫を減らす（サーバーの _consume_stock と同じ。無制限は減らさない、#584）
    for (const r of results) {
      const f = r.is_lose || r.file_id == null ? undefined : db.files.find((x) => x.id === r.file_id)
      if (f && f.stock_quantity != null) f.stock_quantity = Math.max(0, f.stock_quantity - 1)
    }
    // 当たりが 1 つも無いガチャでは選べる物が無いので、交換の権利は作らない（サーバーと同じ、#572）
    if (db.prizes.some((p) => p.gacha_set_id === s.id && !p.is_lose)) {
      for (let k = 0; k < choices; k++) (db.grants ??= []).push({ id: nid(), gacha_set_id: s.id, target_id: t.id, status: 'pending', gacha_prize_id: null, created_at: d.at, granted_at: null })
    }
    if (s.status === 'draft') s.status = 'active'
    save()
  }
  const after = write ? exhaustibleLeft(toLocal(s).ws, g, ll(t.id)) : left
  return { target_id: t.id, target_name: t.name, gacha_set_id: s.id, gacha_set_name: s.name, draw_mode: s.draw_mode, total_rolls: results.length,
    remaining_rolls: after, exhausted: after === 0, items: itemsOf(results), stock_out_prize_names: o.stock_out_prize_names,
    draw_id, pt_spent: o.pt_spent, pt_leftover: o.pt_leftover, paid_rolls: o.paid_rolls, haipos_rolls: o.haipos_rolls, dl_url: write ? dlUrl(t.dl_token) : null }
}

function historyRows(pid: number): HistoryItem[] {
  const sets = new Map(db.sets.filter((s) => s.project_id === pid).map((s) => [s.id, s]))
  const rows: HistoryItem[] = []
  const counter = new Map<string, number>()
  for (const d of [...db.draws].sort((a, b) => a.created_at.localeCompare(b.created_at) || a.id - b.id)) {
    const s = sets.get(d.gacha_set_id)
    if (!s) continue
    const t = db.targets.find((x) => x.id === d.target_id)
    d.results.forEach((r, i) => {
      const k = `${s.id}:${d.target_id}`
      const n = (counter.get(k) ?? 0) + 1
      counter.set(k, n)
      const p = r.prize_id ? db.prizes.find((x) => x.id === r.prize_id) : undefined
      rows.push({ id: d.id * 1000 + i, target_id: d.target_id, target_name: t ? (t.is_archived ? t.archived_name : t.name) : null, gacha_set_id: s.id, gacha_set_name: s.name,
        prize_id: p?.id ?? null, prize_name: p?.name ?? '好きな物と交換', is_lose: !!p?.is_lose, is_pity: r.is_pity, file_id: p && !p.is_lose ? fileFor(d.target_id, p) : null, roll_number: n, rolled_at: d.created_at })
    })
  }
  return rows.reverse()
}

function dlFrom(t: DBTarget): DLPage {
  const files: DLFile[] = [], texts: DLText[] = [], seen = new Set<string>()
  for (const d of db.draws.filter((x) => x.target_id === t.id).sort((a, b) => a.created_at.localeCompare(b.created_at))) {
    const s = db.sets.find((x) => x.id === d.gacha_set_id)
    for (const r of d.results) {
      const p = r.prize_id ? db.prizes.find((x) => x.id === r.prize_id) : undefined
      if (!p || p.is_lose) continue
      const fileId = fileFor(t.id, p)
      if (!fileId) continue
      const k = `${d.gacha_set_id}:${fileId}`
      if (seen.has(k)) continue
      seen.add(k)
      const f = db.files.find((x) => x.id === fileId)
      if (!f) continue
      const tag = p.tag_id ? db.tags.find((x) => x.id === p.tag_id) : undefined
      const base = { id: f.id, original_name: f.original_name, won_at: d.created_at, gacha_set_name: s?.name ?? null, gacha_set_id: s?.id ?? null, tag_id: tag?.id ?? null, tag_name: tag?.name ?? null, is_common: false, added_at: null }
      if (f.file_type === 'text') texts.push({ ...base, text_content: f.text_content ?? '' })
      else files.push({ ...base, file_size: f.file_size, mime_type: f.mime_type, item_kind: f.item_kind })
    }
  }
  const cf: DLFile[] = [], ct: DLText[] = []
  for (const c of t.common) {
    const f = db.files.find((x) => x.id === c.file_id)
    if (!f) continue
    const base = { id: f.id, original_name: f.original_name, won_at: null, gacha_set_name: null, gacha_set_id: null, tag_id: null, tag_name: null, is_common: true, added_at: c.added_at }
    if (f.file_type === 'text') ct.push({ ...base, text_content: f.text_content ?? '' })
    else cf.push({ ...base, file_size: f.file_size, mime_type: f.mime_type, item_kind: f.item_kind })
  }
  const all = [...files, ...cf]
  return { target_name: t.name, is_archived: false, files, text_entries: texts, common_files: cf, common_text_entries: ct, total_files: all.length, total_size: all.reduce((a, f) => a + f.file_size, 0) }
}
function localDl(r: LocalReceive): DLPage {
  const files: DLFile[] = r.items.filter((x) => !x.lose).map((x) => ({ id: x.id, original_name: x.name, file_size: 0, mime_type: null, won_at: x.at, gacha_set_name: x.set, gacha_set_id: x.set_id, tag_id: null, tag_name: x.tag, is_common: false, added_at: null }))
  return { target_name: r.target_name, is_archived: false, files, text_entries: [], common_files: [], common_text_entries: [], total_files: files.length, total_size: 0 }
}
const findTarget = (tok: string) => db.targets.find((t) => t.dl_token === tok)
function silentWav(): string {
  const n = 8000, b = new Uint8Array(44 + n).fill(128), v = new DataView(b.buffer)
  const tag = (o: number, s: string) => [...s].forEach((c, i) => { b[o + i] = c.charCodeAt(0) })
  tag(0, 'RIFF'); v.setUint32(4, 36 + n, true); tag(8, 'WAVEfmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true)
  v.setUint32(24, 8000, true); v.setUint32(28, 8000, true); v.setUint16(32, 1, true); v.setUint16(34, 8, true); tag(36, 'data'); v.setUint32(40, n, true)
  return `data:audio/wav;base64,${btoa(String.fromCharCode(...b))}`
}
function noLink(): never { throw new ApiError(404, '無効なダウンロードリンクです') }
// 期限の切れたログインなしのリンクは 410（#389）
function liveLocal(tok: string): LocalReceive | undefined {
  const l = db.local[tok]
  if (l?.expires_at && Date.parse(l.expires_at) <= Date.now()) throw new ApiError(410, '期限切れです')
  return l
}

// ---- 配信予定（#391）。時刻は予定の timezone。夏時間の境目の時差は近似（デモだけ）
function scheduleOf(id: number): DBSchedule {
  const u = me()
  const s = db.schedules?.find((x) => x.id === id && x.owner === u.id)
  if (!s) throw new ApiError(404, '予定が見つかりません')
  return s
}
const mySchedules = (uid: number) => (db.schedules ?? []).filter((s) => s.owner === uid).sort((a, b) => a.id - b.id)
function scheduleOut({ owner: _, ...s }: DBSchedule): Schedule { return structuredClone(s) }
function scheduleFields(b: ScheduleIn, skips: string[]): Required<ScheduleIn> {
  const bad = validateSchedule(b)
  if (bad) throw new ApiError(422, bad)
  const timezone = b.timezone ?? 'Asia/Tokyo'
  try { new Intl.DateTimeFormat('en-US', { timeZone: timezone }) } catch { throw new ApiError(422, 'タイムゾーンが正しくありません') }
  return { ...b, title: b.title.trim(), timezone, skip_dates: [...new Set(b.skip_dates ?? skips)].sort() }
}
function zoned(date: string, time: string, timeZone: string): string {
  const off = new Intl.DateTimeFormat('en-US', { timeZone, timeZoneName: 'longOffset' }).formatToParts(new Date(`${date}T${time}:00Z`)).find((p) => p.type === 'timeZoneName')!.value.slice(3)
  return `${date}T${time}:00${off || '+00:00'}`
}
function expand(list: DBSchedule[], start: string, end: string): Occurrence[] {
  const from = Date.parse(start), to = Date.parse(end), out: Occurrence[] = []
  for (const s of list) {
    // 時差と日をまたぐ回の分、前後 2 日の余裕を持って 1 日ずつ見る
    for (let d = addDays(start.slice(0, 10), -2); d <= addDays(end.slice(0, 10), 2); d = addDays(d, 1)) {
      if (!(s.kind === 'once' ? d === s.date : s.weekdays.includes(weekdayOf(d)) && d >= s.starts_on! && (!s.ends_on || d <= s.ends_on))) continue
      const starts_at = zoned(d, s.start_time, s.timezone), ends_at = zoned(s.end_time <= s.start_time ? addDays(d, 1) : d, s.end_time, s.timezone)
      if (Date.parse(starts_at) < to && Date.parse(ends_at) > from) out.push({ schedule_id: s.id, title: s.title, kind: s.kind, date: d, starts_at, ends_at, is_public: s.is_public, skipped: s.skip_dates.includes(d) })
    }
  }
  return out.sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at) || a.schedule_id - b.schedule_id)
}

function seed(): DB {
  const d: DB = { v: 2, seq: 100, session: null, users: [], projects: [], files: [], tags: [], sets: [], prizes: [], targets: [], draws: [], resets: [], invites: [], links: [], local: {} }
  const at = (daysAgo: number, h = 21) => { const x = new Date(); x.setDate(x.getDate() - daysAgo); x.setHours(h, 12, 0, 0); return x.toISOString() }
  d.users.push({ id: 1, email: 'demo@example.com', password: 'password1234', username: 'みお' })
  d.projects.push({ id: 10, owner: 1, name: '11月の配信', description: null, status: 'active', created_at: at(30) })
  const T = [['N', '#64748b', 0], ['R', '#2563eb', 1], ['SR', '#7c3aed', 2], ['SSR', '#d97706', 3]] as const
  T.forEach(([name, color, so], i) => d.tags.push({ id: 20 + i, project_id: 10, name, color, probability: null, sort_order: so, created_at: at(30) }))
  const F: [string, string, number, number][] = [['ボイス「ただいま」.mp3', 'audio/mpeg', 812_000, 23], ['ロック画面.png', 'image/png', 2_410_000, 22], ['アイコン.png', 'image/png', 340_000, 22],
    ['壁紙 A.jpg', 'image/jpeg', 1_820_000, 21], ['壁紙 B.jpg', 'image/jpeg', 1_790_000, 21], ['スタンプ.png', 'image/png', 120_000, 20], ['おやすみボイス.mp3', 'audio/mpeg', 1_050_000, 21], ['お礼の動画.mp4', 'video/mp4', 24_500_000, 0]]
  F.forEach(([n, m, sz], i) => d.files.push({ id: 30 + i, project_id: 10, filename: `f${30 + i}`, original_name: n, file_size: sz, mime_type: m, uploaded_by: 1, file_type: 'file', text_content: null, stock_quantity: null, created_at: at(29) }))
  d.files.push({ id: 40, project_id: 10, filename: 't40', original_name: 'サイン入りチェキ（郵送）', file_size: 0, mime_type: null, uploaded_by: 1, file_type: 'text', text_content: '住所はDMで送ってください', stock_quantity: 2 /* 3 個のうち 1 個は配った（draw 84）。在庫は残りで持つ（#584） */, created_at: at(29) })
  d.files.push({ id: 41, project_id: 10, filename: 't41', original_name: '高画質版（Google Drive）', file_size: 0, mime_type: null, uploaded_by: 1, file_type: 'text', text_content: 'https://drive.google.com/drive/folders/demo', stock_quantity: null, created_at: at(29) })
  const base = { description: null, probability_mode: 'weight' as const, source_set_id: null, pity_enabled: false, pity_count: null, pity_counts_free: false, comp_pt: null, haipos_free_rolls: null, pity_rules: [] as ServerPityRule[], show_rates: false, pickup_rate: 200, discord_new_only: false }
  d.sets.push({ ...base, id: 50, project_id: 10, name: 'デジタルガチャ', draw_mode: 'repeatable', status: 'active', created_at: at(28), pt_per_roll: 300, bundles: [{ pt: 3000, rolls: 11 }], comp_pt: 30000, haipos_free_rolls: 1,
    pity_rules: [{ type: 'per_draw', n: 11, quantity: 1, reward: { kind: 'tag_at_least', tag_id: 22 } }], pity_enabled: true, pity_count: 50 })
  d.sets.push({ ...base, id: 51, project_id: 10, name: 'リアグガチャ', draw_mode: 'exhaustible_set', status: 'active', created_at: at(10), pt_per_roll: 500, bundles: [] })
  const P: [number, string, number, number, number | null, boolean][] = [
    [60, 'ボイス「ただいま」', 50, 3, 30, false], [61, 'ロック画面', 50, 6, 31, false], [62, 'アイコン', 50, 6, 32, false], [63, '壁紙 A', 50, 17, 33, false], [64, '壁紙 B', 50, 17, 34, false], [65, 'スタンプ', 50, 41, 35, false], [66, 'ハズレ', 50, 10, null, true],
    [67, 'サイン入りチェキ', 51, 1, 40, false], [68, 'おやすみボイス', 51, 4, 36, false], [69, '高画質版', 51, 5, 41, false]]
  const tagOf: Record<number, number> = { 60: 23, 61: 22, 62: 22, 63: 21, 64: 21, 65: 20, 67: 23, 68: 22, 69: 21 }
  for (const [id, name, sid, w, fid, lose] of P) d.prizes.push({ id, gacha_set_id: sid, name, description: null, weight: w, is_lose: lose, lose_message: lose ? '残念…また来てね' : null, file_id: fid, tag_id: tagOf[id] ?? null, created_at: at(28), calculated_probability: null })
  const L: [number, string, string][] = [[70, 'メンバーA', 'demo'], [71, 'メンバーB', token()], [72, 'メンバーC', token()]]
  for (const [id, name, tok] of L) d.targets.push({ id, project_id: 10, name, dl_token: tok, is_archived: false, archived_at: null, archived_name: null, created_at: at(28), updated_at: null, receive_last_opened_at: id === 70 ? at(1, 22) : null, common: [] })
  d.targets.push({ id: 73, project_id: 10, name: '（アーカイブ）', dl_token: token(), is_archived: true, archived_at: at(5), archived_name: '前のメンバー', created_at: at(28), updated_at: null, receive_last_opened_at: null, common: [] })
  d.targets[0].common.push({ file_id: 37, added_at: at(0, 20) })
  const draw = (id: number, sid: number, tid: number, daysAgo: number, kind: Draw['kind'], pt: number, paid: number, haipos: number, prizes: number[], pity: number[] = []) =>
    d.draws.push({ id, gacha_set_id: sid, target_id: tid, kind, pt_spent: pt, paid_rolls: paid, haipos_rolls: haipos, created_at: at(daysAgo, 21 + (id % 3)), results: prizes.map((p, i) => ({ prize_id: p, is_pity: pity.includes(i), pity_rule_index: pity.includes(i) ? 0 : null })) })
  draw(80, 50, 70, 20, 'pt', 3000, 11, 1, [65, 63, 65, 66, 64, 65, 61, 65, 63, 66, 65, 62], [11])
  draw(81, 50, 71, 20, 'pt', 900, 3, 0, [65, 66, 63])
  draw(82, 50, 70, 6, 'pt', 3000, 11, 0, [65, 64, 66, 65, 63, 60, 65, 66, 65, 64, 61])
  draw(83, 51, 70, 3, 'count', 0, 2, 0, [68, 69])
  draw(84, 51, 72, 2, 'count', 0, 1, 0, [67])
  draw(85, 50, 72, 1, 'pt', 300, 1, 0, [65])
  d.invites.push({ token: 'demo', email: null, expires_at: at(-7), used: false })
  // 配信予定の見本（架空）。今週に休み・日をまたぐ回・非公開が 1 つずつ見えるように
  const week = mondayOf(new Date())
  const plan = (id: number, title: string, o: Partial<DBSchedule>): DBSchedule => ({ id, owner: 1, title, kind: 'weekly', date: null, weekdays: [], starts_on: addDays(week, -28), ends_on: null,
    start_time: '21:00', end_time: '22:00', timezone: 'Asia/Tokyo', skip_dates: [], is_public: true, created_at: at(20), updated_at: null, ...o })
  d.schedules = [
    plan(90, '雑談配信', { weekdays: [0, 2, 4], skip_dates: [addDays(week, 2)] }),
    plan(91, '深夜の歌枠', { weekdays: [5], start_time: '23:00', end_time: '01:00' }),
    plan(92, '新衣装のおひろめ', { kind: 'once', date: addDays(week, 6), starts_on: null, start_time: '20:00', end_time: '21:30', is_public: false }),
  ]
  return d
}

export const api: Api = {
  // ---- アカウント
  async registration() { await wait(40); return { open: true } },
  async register({ email, password, username }) {
    await wait()
    if (password.length < 8 || password.length > 100) throw new ApiError(400, 'パスワードは 8〜100 文字です')
    if (db.users.some((u) => u.email === email)) throw new ApiError(400, 'このメールアドレスは既に使用されています')
    const u = { id: nid(), email, password, username: username || null }
    db.users.push(u); db.session = u.id; save()
    return { id: u.id, email, username: u.username }
  },
  async login({ email, password }) {
    await wait()
    const u = db.users.find((x) => x.email === email && x.password === password)
    if (!u) throw new ApiError(401, 'メールアドレスかパスワードが違います')
    db.session = u.id; save()
    return { id: u.id, email, username: u.username }
  },
  async logout() { db.session = null; save() },
  async profile() { await wait(); return { handle: null, bio: null, links: [], icon_file_id: null, show_next: false, ...meRow().profile } },
  async saveProfile(body) {
    await wait()
    if (body.links.length > 3) throw new ApiError(422, 'リンクは 3 つまでです')
    for (const l of body.links) if (!/^https?:\/\/\S+$/.test(l.url)) throw new ApiError(422, 'リンクは http か https の URL を入れてください')
    meRow().profile = { handle: body.handle || null, bio: body.bio || null, links: body.links.map((l) => ({ url: l.url.trim() })), icon_file_id: body.icon_file_id, show_next: body.show_next }
    save()
    return meRow().profile!
  },
  async me() { db = load(); try { return me() } catch { return null } },
  async forgotPassword({ email }) {
    await wait()
    db.resets = db.resets.filter((r) => r.email !== email)
    if (db.users.some((u) => u.email === email)) db.resets.push({ email, code: '123456', tries: 0 })
    save()
    return { message: 'メールアドレスが登録されていれば、パスワードリセット用の認証コードを送信しました' }
  },
  async resetPassword({ email, code, new_password }) {
    await wait()
    const r = db.resets.find((x) => x.email === email)
    if (!r) throw new ApiError(400, '無効な認証コードです')
    if (r.code !== code) { r.tries++; save(); throw new ApiError(400, r.tries >= 5 ? '認証コードの試行回数が上限に達しました。もう一度リセットを申し込んでください' : '無効な認証コードです') }
    if (new_password.length < 8) throw new ApiError(400, 'パスワードは 8 文字以上です')
    const u = db.users.find((x) => x.email === email)!
    u.password = new_password; db.session = u.id
    db.resets = db.resets.filter((x) => x !== r); save()
    return { id: u.id, email: u.email, username: u.username }
  },
  async inviteValidate(tok) {
    await wait()
    const i = db.invites.find((x) => x.token === tok)
    if (!i || i.used || i.expires_at < now()) return { valid: false, site_role: 'user', expires_at: i?.expires_at ?? now(), invite_email: null, has_email: false, message: !i ? '招待が見つかりません' : i.used ? 'この招待は使用済みです' : '招待の有効期限が切れています' }
    return { valid: true, site_role: 'user', expires_at: i.expires_at, invite_email: i.email ? i.email.replace(/^(.).*@/, '$1***@') : null, has_email: !!i.email, message: null }
  },
  async inviteRegister({ token: tok, password, email, username }) {
    await wait()
    const i = db.invites.find((x) => x.token === tok && !x.used && x.expires_at >= now())
    if (!i) throw new ApiError(400, '招待が無効です')
    const mail = i.email ?? email
    if (!mail) throw new ApiError(422, 'メールアドレスを入れてください')
    const u = await api.register({ email: mail, password, username })
    if (tok !== 'demo') i.used = true
    save()
    return u
  },

  // ---- イベント
  async myProjects() { await wait(); const u = me(); return db.projects.filter((p) => p.owner === u.id).map(projectOut) },
  async myProjectsPage(q) {
    await wait()
    const u = me()
    const mine = db.projects.filter((p) => p.owner === u.id)
    const k = (q.q ?? '').trim().toLowerCase()
    let rows = mine.filter((p) => (!q.status || q.status === 'all' || p.status === q.status) && (!k || p.name.toLowerCase().includes(k)))
    if (q.sort) {
      const t = (s?: string | null) => (s ? Date.parse(s) : 0)
      rows = [...rows].sort((a, b) => Number(!!b.pinned) - Number(!!a.pinned)
        || (q.sort === 'name' ? a.name.localeCompare(b.name, 'ja') : q.sort === 'used' ? (t(b.last_used_at) - t(a.last_used_at)) || (t(b.created_at) - t(a.created_at)) : t(b.created_at) - t(a.created_at)))
    }
    const total = rows.length
    if (q.page_size) rows = rows.slice(((q.page ?? 1) - 1) * q.page_size, (q.page ?? 1) * q.page_size)
    return { projects: rows.map(projectOut), total, status_counts: { active: mine.filter((p) => p.status === 'active').length, archived: mine.filter((p) => p.status === 'archived').length } }
  },
  async archiveProject(pid) { await wait(); owned(pid).status = 'archived'; save() },
  async unarchiveProject(pid) { await wait(); owned(pid).status = 'active'; save() },
  async createProject({ name, description }) {
    await wait()
    const u = me()
    if (!name.trim()) throw new ApiError(422, '名前を入れてください')
    const p = { id: nid(), owner: u.id, name: name.trim(), description: description ?? null, status: 'active', created_at: now() }
    db.projects.push(p)
    // init-defaults と同じ既定のタグ（N=0…LR=5 のうち 4 つ）
    ;[['N', '#64748b'], ['R', '#2563eb'], ['SR', '#7c3aed'], ['SSR', '#d97706']].forEach(([n, c], i) => db.tags.push({ id: nid(), project_id: p.id, name: n, color: c, probability: null, sort_order: i, created_at: now() }))
    save()
    return projectOut(p)
  },
  async getProject(pid) { await wait(60); return projectOut(owned(pid)) },
  async updateProject(pid, body) {
    await wait()
    const p = owned(pid)
    if (body.name != null) { if (!body.name.trim()) throw new ApiError(422, '名前を入れてください'); p.name = body.name.trim() }
    if (body.description !== undefined) p.description = body.description
    if (body.pinned !== undefined) p.pinned = body.pinned
    save(); return projectOut(p)
  },
  async deleteProject(pid) {
    await wait()
    owned(pid)
    const sids = new Set(db.sets.filter((s) => s.project_id === pid).map((s) => s.id))
    db.projects = db.projects.filter((p) => p.id !== pid)
    for (const f of db.files) if (f.project_id === pid) { f.owner_id = me().id; f.project_id = null } // 景品は残す
    db.overrides = db.overrides?.filter((x) => !db.prizes.some((p) => p.id === x.prize_id && sids.has(p.gacha_set_id)))
    db.tags = db.tags.filter((t) => t.project_id !== pid)
    db.prizes = db.prizes.filter((p) => !sids.has(p.gacha_set_id)); db.sets = db.sets.filter((s) => !sids.has(s.id))
    db.draws = db.draws.filter((d) => !sids.has(d.gacha_set_id)); db.targets = db.targets.filter((t) => t.project_id !== pid)
    if (db.tallies) for (const sid of sids) delete db.tallies[sid]
    db.grants = db.grants?.filter((g) => !sids.has(g.gacha_set_id))
    save()
  },
  async exportProject() { await wait(); throw new ApiError(501, 'デモでは書き出せません') },
  async importProject() { await wait(); throw new ApiError(501, 'デモでは取り込めません') },
  async importLocal(ws) {
    await wait(300)
    const u = me()
    const p = await api.createProject({ name: ws.name || '端末のガチャ' })
    db = load()
    db.tags = db.tags.filter((t) => t.project_id !== p.id)
    // レアリティはガチャごと（サーバーの clone_tags_into_set）: 取り込むガチャそれぞれに写す。同じ名前は 1 つにまとめる。
    // ガチャが 1 つも無ければ、次に作るガチャの雛形としてイベントに残す
    const seeds = tagsForServer(ws)
    const tagsInto = (sid: number | null) => {
      const ids: Record<string, number> = {}, byName = new Map<string, number>()
      for (const t of seeds) {
        let id = byName.get(t.name)
        if (id == null) { id = nid(); byName.set(t.name, id); db.tags.push({ id, project_id: p.id, gacha_set_id: sid, name: t.name, color: t.color, probability: t.probability, sort_order: t.sort_order, created_at: now() }) }
        ids[t.local_id] = id
      }
      return ids
    }
    if (!ws.gachas.length) tagsInto(null)
    const gacha_set_ids: Record<string, number> = {}, target_ids: Record<string, number> = {}
    const prizeIdsOf: Record<string, Record<string, number>> = {}
    for (const g of ws.gachas) {
      const sid = nid(); gacha_set_ids[g.local_id] = sid
      const tagIds = tagsInto(sid)
      const prizeIds: Record<string, number> = (prizeIdsOf[g.local_id] = {})
      g.prizes.forEach((x) => (prizeIds[x.local_id] = nid()))
      // 景品のあるガチャは有効で、景品 0 個のガチャは回せないので下書きで（サーバーの activate、#123-6）
      db.sets.push({ id: sid, project_id: p.id, name: g.name, description: null, draw_mode: g.draw_mode, probability_mode: g.probability_mode, status: g.prizes.length ? 'active' : 'draft', source_set_id: null,
        pity_enabled: g.pity_count != null, pity_count: g.pity_count, pity_counts_free: false, created_at: now(), pt_per_roll: g.pt.pt_per_roll, bundles: g.pt.bundles, comp_pt: g.pt.comp_pt, haipos_free_rolls: g.pt.haipos_free_rolls, show_rates: false, pickup_rate: 200, discord_new_only: false,
        // 確定枠の「配ポスの無料分も連数に入れる」も残す（localImportBody と同じ、#585）
        pity_rules: g.pity_rules.map((r) => ({ type: r.type, n: r.n, quantity: r.quantity, ...(r.type === 'per_draw' && r.include_haipos ? { include_haipos: true } : {}), reward: r.reward.kind === 'tag_at_least' ? { kind: 'tag_at_least', tag_id: tagIds[r.reward.tag_local_id] } : r.reward.kind === 'prize' ? { kind: 'prize', prize_id: prizeIds[r.reward.prize_local_id] } : { kind: 'choice' } })) })
      for (const x of g.prizes) {
        // 名前だけの景品は受け取りページに出ないので、名前のテキスト景品を作って紐付ける（サーバーの with_text_prizes）。
        // 在庫はここでは上限で入れ、記録と累計を入れた後に配った数を引く（サーバーと同じ、#584）
        let file_id: number | null = null
        if (!x.is_lose) {
          file_id = nid()
          db.files.push({ id: file_id, project_id: p.id, owner_id: u.id, filename: `t${file_id}`, original_name: x.name, file_size: 0, mime_type: null, uploaded_by: u.id, file_type: 'text', text_content: x.name, stock_quantity: x.stock_quantity, created_at: now() })
        }
        db.prizes.push({ id: prizeIds[x.local_id], gacha_set_id: sid, name: x.name, description: null, weight: x.weight > 0 ? Math.max(1, Math.round(x.weight * 100)) : 0 /* localImportBody と同じ（#544） */, is_lose: x.is_lose, lose_message: x.lose_message, file_id, tag_id: x.tag_local_id ? tagIds[x.tag_local_id] ?? null : null, created_at: now(), calculated_probability: null })
      }
    }
    for (const l of ws.listeners) { const id = nid(); target_ids[l.local_id] = id; db.targets.push({ id, project_id: p.id, name: l.name, dl_token: token(), is_archived: false, archived_at: null, archived_name: null, created_at: now(), updated_at: null, receive_last_opened_at: null, common: [] }) }
    // 引いた記録と累計（サーバーと同じ: localImportBody と同じく、消した景品の結果は記録から外して累計へ。importRecords）
    const { draws, tallies } = importRecords(ws)
    // 古い順に入れる（端末は新しい順に持っている、#123-5）
    const ordered = draws.map((d, i) => ({ d, i })).sort((a, b) => Date.parse(a.d.at) - Date.parse(b.d.at) || b.i - a.i)
    for (const { d } of ordered) {
      const ids = prizeIdsOf[d.gacha_local_id]
      const sid = gacha_set_ids[d.gacha_local_id], tid = target_ids[d.listener_local_id], created_at = d.at || now()
      // 好きな物と交換の権利（景品の無い天井の行）は記録に入れず、交換待ちにする。当たりの無いガチャでは作らない（サーバーの import_local_project と同じ、#706）
      const win = ws.gachas.some((g) => g.local_id === d.gacha_local_id && g.prizes.some((x) => !x.is_lose))
      for (const r of d.results) if (r.prize_local_id == null && r.is_pity && win) (db.grants ??= []).push({ id: nid(), gacha_set_id: sid, target_id: tid, status: 'pending', gacha_prize_id: null, created_at, granted_at: null })
      const given = d.results.filter((r) => r.prize_local_id != null)
      if (given.length) db.draws.push({ id: nid(), gacha_set_id: sid, target_id: tid, kind: d.kind, pt_spent: d.pt_spent, paid_rolls: d.paid_rolls, haipos_rolls: d.haipos_rolls,
        created_at, results: given.map((r) => ({ prize_id: ids[r.prize_local_id!], is_pity: r.is_pity, pity_rule_index: null })) })
    }
    // 記録から消えた分の累計は開始値の 1 行に（pt は累計 pt の天井に使うので、コンプの pt は入れない。サーバーと同じ、#560）
    for (const [gid, byListener] of Object.entries(tallies)) {
      const sid = gacha_set_ids[gid], ids = prizeIdsOf[gid]
      for (const [lid, t] of Object.entries(byListener)) {
        const row = ((db.tallies ??= {})[sid] ??= {})[target_ids[lid]] ??= { paid_rolls: 0, pt_spent: 0, haipos_used: false, prizes: {} }
        row.paid_rolls += t.paid
        row.pt_spent += t.pt
        row.haipos_used ||= t.haipos > 0
        for (const [plid, n] of Object.entries(t.prizes)) if (typeof n === 'number' && n > 0) row.prizes[ids[plid]] = (row.prizes[ids[plid]] ?? 0) + n
      }
    }
    // 在庫: 端末は上限を持ち、サーバーは残りを持つ。記録と累計で配った分を引く（サーバーの import_local_payload と同じ、#584）
    const importedSids = new Set(Object.values(gacha_set_ids))
    const used = new Map<number, number>()
    const use = (prizeId: number | null, n: number) => {
      const fid = prizeId == null ? null : db.prizes.find((x) => x.id === prizeId)?.file_id ?? null
      if (fid != null) used.set(fid, (used.get(fid) ?? 0) + n)
    }
    for (const d of db.draws) if (importedSids.has(d.gacha_set_id)) for (const r of d.results) use(r.prize_id, 1)
    for (const sid of importedSids) for (const t of Object.values(db.tallies?.[sid] ?? {})) for (const [id, n] of Object.entries(t.prizes)) use(Number(id), n)
    for (const [fid, n] of used) { const f = db.files.find((x) => x.id === fid); if (f && f.stock_quantity != null) f.stock_quantity = Math.max(0, f.stock_quantity - n) }
    save()
    return { project_id: p.id, gacha_set_ids, target_ids }
  },

  // ---- 景品のファイル（配信者の景品ライブラリ。pid が null なら全体の口）
  async listFiles(pid, q = {}) {
    await wait(); if (pid != null) owned(pid)
    let items = db.files.filter(mineFile)
    const all = items
    if (q.search) items = items.filter((f) => f.original_name.toLowerCase().includes(q.search!.toLowerCase()))
    if (q.file_type) items = items.filter((f) => f.file_type === q.file_type)
    if (q.media) items = items.filter((f) => f.mime_type?.startsWith(`${q.media}/`))
    if (q.stock_status === 'unlimited') items = items.filter((f) => f.stock_quantity == null)
    else if (q.stock_status === 'finite') items = items.filter((f) => f.stock_quantity != null && f.stock_quantity > 0)
    else if (q.stock_status === 'out_of_stock') items = items.filter((f) => f.stock_quantity === 0)
    const key = q.sort_by ?? 'created_at', dir = q.sort_order === 'asc' ? 1 : -1
    const v = (f: (typeof items)[number]) => (key === 'original_name' ? f.original_name : key === 'file_size' ? f.file_size : key === 'stock_quantity' ? (f.stock_quantity ?? Infinity) : f.created_at)
    items = [...items].sort((a, b) => { const x = v(a), y = v(b); return (x < y ? -1 : x > y ? 1 : 0) * dir || (b.id - a.id) })
    const page = q.page ?? 1, size = q.page_size ?? 50
    const summary = { total_files: all.length, uploaded_file_count: all.filter((f) => f.file_type === 'file').length, text_entry_count: all.filter((f) => f.file_type === 'text').length,
      total_bytes: all.reduce((a, f) => a + f.file_size, 0), unlimited_stock_count: all.filter((f) => f.stock_quantity == null).length, out_of_stock_count: all.filter((f) => f.stock_quantity === 0).length }
    return { items: items.slice((page - 1) * size, page * size), total: items.length, page, page_size: size, pages: Math.ceil(items.length / size), summary }
  },
  async uploadFile(pid, file, stock_quantity = null, item_kind = null) {
    await wait(400); const u = me(); if (pid != null) owned(pid)
    if (file.size > 500 * 1024 * 1024) throw new ApiError(413, 'ファイルが大きすぎます。500MB までです')
    const f: FileItem = { id: nid(), project_id: pid, owner_id: u.id, filename: `f${db.seq}`, original_name: file.name, file_size: file.size, mime_type: file.type || null, uploaded_by: u.id, file_type: 'file', text_content: null, stock_quantity, item_kind, created_at: now() }
    db.files.push(f); save(); return f
  },
  async createTextFile(pid, { label, content, stock_quantity = null }) {
    await wait(); const u = me(); if (pid != null) owned(pid)
    if (!label.trim() || !content.trim()) throw new ApiError(422, '名前と中身を入れてください')
    const f: FileItem = { id: nid(), project_id: pid, owner_id: u.id, filename: `t${db.seq}`, original_name: label.trim(), file_size: 0, mime_type: null, uploaded_by: u.id, file_type: 'text', text_content: content.trim(), stock_quantity, created_at: now() }
    db.files.push(f); save(); return f
  },
  async renameFile(pid, fid, name) {
    await wait(); if (pid != null) owned(pid)
    const f = db.files.find((x) => x.id === fid && mineFile(x))
    if (!f) throw new ApiError(404, 'ファイルが見つかりません')
    if (!name.trim()) throw new ApiError(422, '名前を入れてください')
    f.original_name = name.trim(); save(); return f
  },
  async updateFileStock(pid, fid, stock) {
    await wait(); if (pid != null) owned(pid)
    const f = db.files.find((x) => x.id === fid && mineFile(x))
    if (!f) throw new ApiError(404, 'ファイルが見つかりません')
    f.stock_quantity = stock; save(); return f
  },
  async updateFileCost(pid, fid, cost) {
    await wait(); if (pid != null) owned(pid)
    const f = db.files.find((x) => x.id === fid && mineFile(x))
    if (!f) throw new ApiError(404, 'ファイルが見つかりません')
    f.cost_yen = cost; save(); return f
  },
  async setPtYenRate(rate) {
    await wait(); const u = db.users.find((x) => x.id === me().id)!
    u.pt_yen_rate = rate; save(); return { pt_yen_rate: rate }
  },
  async updateFileKind(pid, fid, kind) {
    await wait(); if (pid != null) owned(pid)
    const f = db.files.find((x) => x.id === fid && mineFile(x))
    if (!f) throw new ApiError(404, 'ファイルが見つかりません')
    f.item_kind = kind; save(); return f
  },
  async fileContent(fid) {
    await wait()
    const f = db.files.find((x) => x.id === fid && mineFile(x))
    if (!f || f.file_type !== 'file') throw new ApiError(404, 'ファイルが見つかりません')
    if (!f.mime_type?.startsWith('image/')) return new Blob([`デモ: 本物では ${f.original_name} の中身`], { type: 'text/plain' })
    const c = new OffscreenCanvas(320, 320), x = c.getContext('2d')!
    x.fillStyle = `hsl(${(fid * 47) % 360} 70% 70%)`; x.fillRect(0, 0, 320, 320)
    return await c.convertToBlob({ type: 'image/png' })
  },
  async deleteFile(pid, fid) {
    await wait(); if (pid != null) owned(pid)
    if (db.prizes.some((p) => p.file_id === fid)) throw new ApiError(400, 'ガチャの景品に使われているので消せません。先に景品から外してください')
    db.files = db.files.filter((f) => !(f.id === fid && mineFile(f)))
    db.overrides = db.overrides?.filter((x) => x.file_id !== fid)
    for (const u of db.users) if (u.profile?.icon_file_id === fid) u.profile.icon_file_id = null
    for (const t of db.targets) t.common = t.common.filter((c) => c.file_id !== fid)
    save()
  },

  // ---- レアリティ
  async listTags(pid, sid) { await wait(60); owned(pid); return db.tags.filter((t) => t.project_id === pid && (sid == null || t.gacha_set_id === sid)).sort((a, b) => b.sort_order - a.sort_order) },
  async createTag(pid, body) {
    await wait(); owned(pid)
    if (!body.name.trim()) throw new ApiError(422, '名前を入れてください')
    tagNameFree(pid, body.gacha_set_id ?? null, body.name.trim(), null)
    const t: PrizeTag = { id: nid(), project_id: pid, gacha_set_id: body.gacha_set_id ?? null, name: body.name.trim(), color: body.color ?? null, probability: body.probability ?? null, sort_order: Math.max(0, body.sort_order), created_at: now() }
    db.tags.push(t); save(); return t
  },
  async updateTag(pid, tid, body) {
    await wait(); owned(pid)
    const t = db.tags.find((x) => x.id === tid && x.project_id === pid)
    if (!t) throw new ApiError(404, 'タグが見つかりません')
    if (body.name != null && body.name !== t.name) tagNameFree(pid, t.gacha_set_id, body.name, t.id)
    // サーバーと同じ: 引いたガチャのレアリティは並びを変えられない（天井の「〜以上」は保存した時の一覧で数えるため、#614）
    const drawn = (t.gacha_set_id != null && hasRolls(t.gacha_set_id)) || db.prizes.some((p) => p.tag_id === t.id && hasRolls(p.gacha_set_id))
    if (body.sort_order != null && body.sort_order !== t.sort_order && drawn) throw new ApiError(400, '既にガチャ実行履歴があるため、レアリティの並びは変更できません。複製して調整してください')
    Object.assign(t, body); save(); return t
  },
  async deleteTag(pid, tid) {
    await wait(); owned(pid)
    db.tags = db.tags.filter((t) => !(t.id === tid && t.project_id === pid))
    for (const p of db.prizes) if (p.tag_id === tid) p.tag_id = null
    save()
  },

  // ---- ガチャ
  async listSets(pid) { await wait(); owned(pid); return db.sets.filter((s) => s.project_id === pid).sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0) || a.id - b.id).map(setOut) },
  async listSetSummaries(pid) {
    await wait(); owned(pid)
    return db.sets.filter((s) => s.project_id === pid)
      .sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0) || a.id - b.id)
      .map((s) => {
        const o = setOut(s)
        return {
          id: o.id, project_id: o.project_id, name: o.name, status: o.status, draw_mode: o.draw_mode,
          pt_per_roll: o.pt_per_roll, sort_order: o.sort_order, created_at: o.created_at,
          roll_count: o.roll_count, last_rolled_at: o.last_rolled_at,
          prize_count: o.prizes.length, win_prize_count: o.prizes.filter((p) => !p.is_lose).length,
        }
      })
  },
  async listCopySources(pid) {
    await wait(); owned(pid)
    const u = me()
    const ps = new Map(db.projects.filter((p) => p.owner === u.id && !p.solo).map((p) => [p.id, p]))
    return db.sets
      .filter((s) => ps.has(s.project_id))
      .sort((a, b) => {
        const ac = a.project_id === pid ? 0 : 1
        const bc = b.project_id === pid ? 0 : 1
        if (ac !== bc) return ac - bc
        if (a.project_id !== b.project_id) {
          const pa = ps.get(a.project_id)!
          const pb = ps.get(b.project_id)!
          return pb.created_at.localeCompare(pa.created_at) || pb.id - pa.id
        }
        return (a.sort_order ?? 0) - (b.sort_order ?? 0) || a.id - b.id
      })
      .map((s) => ({
        id: s.id, name: s.name, project_id: s.project_id, project_name: ps.get(s.project_id)!.name,
        draw_mode: s.draw_mode, prize_count: db.prizes.filter((p) => p.gacha_set_id === s.id).length,
      }))
  },
  async reorderSets(pid, ids) {
    await wait(); owned(pid)
    const mine = db.sets.filter((s) => s.project_id === pid)
    if (ids.length !== mine.length || new Set(ids).size !== ids.length || !mine.every((s) => ids.includes(s.id))) throw new ApiError(422, 'すべてのガチャを 1 回ずつ並べてください')
    for (const s of mine) s.sort_order = ids.indexOf(s.id)
    save()
  },
  async importSources(pid) {
    await wait(); owned(pid)
    const u = me()
    const have = new Set(db.tags.filter((t) => t.project_id === pid).map((t) => t.name))
    const ps = new Map(db.projects.filter((p) => p.owner === u.id && p.id !== pid).map((p) => [p.id, p]))
    return db.sets.filter((s) => ps.has(s.project_id)).map((s) => {
      const p = ps.get(s.project_id)!; const o = setOut(s); const names = db.tags.filter((t) => t.gacha_set_id === s.id).map((t) => t.name)
      return { gacha_set_id: s.id, name: s.name, status: s.status, mode: p.solo ? 'move' as const : 'copy' as const, project_id: p.id, project_name: p.solo ? null : p.name,
        last_rolled_at: o.last_rolled_at, roll_count: o.roll_count, tag_names: names, new_tag_names: names.filter((n) => !have.has(n)) }
    }).sort((a, b) => (b.last_rolled_at ?? '').localeCompare(a.last_rolled_at ?? '') || b.gacha_set_id - a.gacha_set_id)
  },
  async importSets(pid, items) {
    await wait(); owned(pid)
    const u = me()
    if (!items.length || items.length > 50 || new Set(items.map((x) => x.gacha_set_id)).size !== items.length) throw new ApiError(422, '取り込むガチャを選び直してください')
    // 先に全部を確かめてから変える（1 件でも不正なら何も変えない）
    const srcs = items.map((x) => {
      const s = db.sets.find((y) => y.id === x.gacha_set_id); const p = s && db.projects.find((q) => q.id === s.project_id && q.owner === u.id)
      if (!s || !p) throw new ApiError(404, 'ガチャセットが見つかりません')
      if (p.id === pid || (x.mode === 'move') !== !!p.solo) throw new ApiError(422, 'このガチャは取り込めません')
      return { s, p, mode: x.mode }
    })
    const have = new Set(db.tags.filter((t) => t.project_id === pid).map((t) => t.name)); const added = new Set<string>()
    const out = srcs.map(({ s, p, mode }) => {
      for (const t of db.tags.filter((x) => x.gacha_set_id === s.id)) if (!have.has(t.name)) { added.add(t.name); have.add(t.name) }
      if (mode === 'copy') return cloneSet(s, pid, s.name, s.draw_mode)
      Object.assign(s, { project_id: pid, status: 'draft', sort_order: nextOrder(pid) })
      for (const t of db.tags) if (t.gacha_set_id === s.id) t.project_id = pid
      for (const t of db.targets) if (t.project_id === p.id) t.project_id = pid
      return s
    })
    save(); return { items: out.map((s) => ({ id: s.id, name: s.name })), added_tag_names: [...added] }
  },
  async getSet(pid, sid) { await wait(60); return setOut(setOf(pid, sid)) },
  async createSet(pid, body) {
    await wait(); owned(pid)
    const s: DBSet = { id: nid(), project_id: pid, description: null, draw_mode: 'repeatable', probability_mode: 'weight', status: 'draft', source_set_id: null,
      pity_enabled: false, pity_count: null, pity_counts_free: false, created_at: now(), pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: null, pity_rules: [], ...body, show_rates: body.show_rates ?? false, pickup_rate: body.pickup_rate ?? 200, discord_new_only: !!body.discord_new_only, name: body.name || '新しいガチャ' }
    delete (s as Partial<typeof s> & { tags?: unknown }).tags
    s.sort_order = nextOrder(pid)
    db.sets.push(s)
    // レアリティはガチャごと: 渡された物か、いちばん新しいガチャの物を写す
    const last = db.sets.filter((x) => x.project_id === pid && x.id !== s.id && db.tags.some((t) => t.gacha_set_id === x.id)).sort((a, b) => b.id - a.id)[0]
    const seeds = body.tags ?? db.tags.filter((t) => (last ? t.gacha_set_id === last.id : t.project_id === pid && t.gacha_set_id == null))
    for (const t of seeds) db.tags.push({ id: nid(), project_id: pid, gacha_set_id: s.id, name: t.name, color: t.color ?? null, probability: null, sort_order: t.sort_order, created_at: now() })
    save(); return setOut(s)
  },
  async updateSet(pid, sid, body) {
    await wait(80)
    const s = setOf(pid, sid)
    if (body.name != null && !body.name.trim()) throw new ApiError(422, '名前を入れてください')
    // サーバーと同じ: 引いた後は、送った欄が全部値段か見せ方の時だけ通す（gacha_engine の PRICE_OK、#563）
    if (hasRolls(sid) && Object.entries(body).some(([k, v]) => v !== undefined && !PRICE_OK_AFTER_ROLLS.has(k))) throw new ApiError(400, '既にガチャ実行履歴があるため編集できません。複製して新しいセットを作成してください。')
    if (body.bundles) for (const b of body.bundles) {
      const per = body.pt_per_roll !== undefined ? body.pt_per_roll : s.pt_per_roll
      if (per == null) throw new ApiError(422, '1 回の pt が無いのにまとめ買いがあります')
      if (b.rolls < 2 || b.pt < 1 || b.pt >= b.rolls * per) throw new ApiError(422, 'まとめ買いは 2 連以上で、1 回ずつより安くしてください')
    }
    Object.assign(s, body)
    if (body.pity_enabled === false) s.pity_count = null
    save(); return setOut(s)
  },
  async copySet(pid, sid, body = {}) {
    await wait()
    owned(pid)
    const from = db.sets.find((x) => x.id === sid)
    const s = setOf(from ? from.project_id : pid, sid)
    const c = cloneSet(s, pid, body.name?.trim() || `${s.name} のコピー`, body.draw_mode ?? s.draw_mode)
    save(); return setOut(c)
  },
  async finishSet(pid, sid) { await wait(); const s = setOf(pid, sid); if (s.status === 'draft') throw new ApiError(400, '下書きのガチャは終えられません。使わない時は削除してください'); s.status = 'distributed'; save() },
  async reopenSet(pid, sid) { await wait(); const s = setOf(pid, sid); s.status = 'active'; save() },
  async toWeight(pid, sid) { await wait(); const s = setOf(pid, sid); s.probability_mode = 'weight'; save(); return api.getSet(pid, sid) },
  async finishProject(pid) {
    await wait(); owned(pid)
    const ss = db.sets.filter((s) => s.project_id === pid && s.status === 'active') // 下書きは終えない（#495）
    for (const s of ss) s.status = 'distributed'
    save(); return { finished: ss.length, gacha_set_ids: ss.map((s) => s.id) }
  },
  async deleteSet(pid, sid) {
    await wait(); setOf(pid, sid)
    db.overrides = db.overrides?.filter((x) => !db.prizes.some((p) => p.id === x.prize_id && p.gacha_set_id === sid))
    db.sets = db.sets.filter((s) => s.id !== sid); db.prizes = db.prizes.filter((p) => p.gacha_set_id !== sid); db.tags = db.tags.filter((t) => t.gacha_set_id !== sid); db.draws = db.draws.filter((d) => d.gacha_set_id !== sid)
    if (db.tallies) delete db.tallies[sid]
    db.grants = db.grants?.filter((g) => g.gacha_set_id !== sid)
    save()
  },
  async addPrize(pid, sid, body) {
    await wait(80)
    const s = setOf(pid, sid)
    if (s.status === 'distributed' || hasRolls(sid)) throw new ApiError(400, '終了したか、もう回したガチャには景品を追加できません。複製して新しいガチャを作ってください')
    const f = body.file_id ? db.files.find((x) => x.id === body.file_id && x.project_id === pid) : undefined
    if (body.file_id && !f) throw new ApiError(404, 'ファイルが見つかりません')
    const name = body.name?.trim() || f?.original_name.replace(/\.[^.]+$/, '') || (body.is_lose ? 'ハズレ' : '')
    if (!name) throw new ApiError(422, '景品の名前かファイルを入れてください')
    const p: GachaPrize = { id: nid(), gacha_set_id: sid, name, description: body.description ?? null, weight: weightOf(body.weight), is_lose: !!body.is_lose, lose_message: body.lose_message ?? null,
      file_id: body.is_lose ? null : body.file_id ?? null, tag_id: body.tag_id ?? null, created_at: now(), calculated_probability: null }
    db.prizes.push(p); save(); return p
  },
  async updatePrize(pid, sid, prid, body) {
    await wait(60); setOf(pid, sid)
    const p = db.prizes.find((x) => x.id === prid && x.gacha_set_id === sid)
    if (!p) throw new ApiError(404, '景品が見つかりません')
    if (body.weight != null) weightOf(body.weight)
    if (hasRolls(sid)) {
      // サーバーと同じ: 送った欄（null は file_id・tag_id だけ数える）に確率に効く物があるか、ファイルを外すなら断る
      const sent = Object.entries(body).filter(([k, v]) => v !== undefined && (v !== null || k === 'file_id' || k === 'tag_id')).map(([k]) => k)
      const fileOff = sent.includes('file_id') && body.file_id !== p.file_id && (p.is_lose || body.file_id == null)
      if (sent.some((k) => !EDITABLE_AFTER_ROLLS.has(k)) || fileOff) throw new ApiError(400, '既にガチャ実行履歴があるため景品を編集できません')
    }
    if (body.is_pickup && (body.is_lose ?? p.is_lose)) throw new ApiError(400, 'ハズレはピックアップにできません')
    Object.assign(p, body)
    if (p.is_lose) { p.file_id = null; p.is_pickup = false }
    save(); return p
  },
  async removePrize(pid, sid, prid) {
    await wait(60); setOf(pid, sid)
    if (hasRolls(sid)) throw new ApiError(400, '既にガチャ実行履歴があるため景品を削除できません')
    prizeOf(pid, sid, prid)
    db.overrides = db.overrides?.filter((x) => x.prize_id !== prid)
    db.prizes = db.prizes.filter((p) => p.id !== prid); save()
  },
  async reorderPrizes(pid, sid, ids) {
    await wait(60)
    const s = setOf(pid, sid)
    ids.forEach((id) => prizeOf(pid, sid, id))
    const mine = db.prizes.filter((p) => p.gacha_set_id === sid)
    if (ids.length !== mine.length || new Set(ids).size !== ids.length) throw new ApiError(422, 'このガチャの景品をすべて 1 回ずつ並べてください')
    // 模型は景品の配列の順がそのまま表示の順
    db.prizes = [...db.prizes.filter((p) => p.gacha_set_id !== sid), ...ids.map((id) => mine.find((p) => p.id === id)!)]
    save(); return setOut(s)
  },
  async roll(pid, sid, body) { await wait(160); return doRoll(pid, sid, body, true) },
  async progress(pid, sid, tid) {
    await wait()
    const s = setOf(pid, sid)
    const { ws, g } = toLocal(s)
    const st = tid != null ? listenerState(ws, g.local_id, ll(tid)) : null
    // rolls は天井と同じ数え方（サーバーの count_paid、#705）
    return { target_id: tid, rolls: st ? pityRolls(g, st) : 0, pt_spent: st?.pt ?? 0, owned_prize_ids: st ? [...st.owned].map((x) => Number(x.slice(1))) : [],
      remaining: tid != null || s.draw_mode === 'exhaustible_set' ? exhaustibleLeft(ws, g, tid != null ? ll(tid) : null) : null }
  },
  async testRoll(pid, sid, body) { await wait(160); return doRoll(pid, sid, body, false) },

  // ---- メンバーごとのファイル・メンバー分の保存
  async listPrizeOverrides(pid, sid, prizeId) {
    await wait(60)
    const p = prizeOf(pid, sid, prizeId)
    return (db.overrides ?? []).filter((x) => x.prize_id === p.id).map(overrideOut)
  },
  async setPrizeOverride(pid, sid, prizeId, target_id, file_id) {
    await wait(80)
    const p = prizeOf(pid, sid, prizeId)
    if (p.is_lose) throw new ApiError(400, 'ハズレには設定できません')
    const t = targetOf(pid, target_id)
    const f = db.files.find((x) => x.id === file_id && mineFile(x))
    if (!f) throw new ApiError(404, 'ファイルが見つかりません')
    const all = (db.overrides ??= [])
    let row = all.find((x) => x.prize_id === p.id && x.target_id === t.id)
    if (row) row.file_id = f.id
    else all.push((row = { id: nid(), prize_id: p.id, target_id: t.id, file_id: f.id }))
    save(); return overrideOut(row)
  },
  async removePrizeOverride(pid, sid, prizeId, id) {
    await wait(60)
    const p = prizeOf(pid, sid, prizeId)
    const row = db.overrides?.find((x) => x.id === id && x.prize_id === p.id)
    if (!row) throw new ApiError(404, '割当が見つかりません')
    db.overrides = db.overrides!.filter((x) => x !== row); save()
  },
  async memberZip(pid, tid, range = {}) {
    await wait(120)
    const t = targetOf(pid, tid)
    const key = range.draw
    // r<行> はこの模型の履歴の行の id（引きの id × 1000 + 順番）
    const drawId = key == null ? null : key.startsWith('d') ? Number(key.slice(1)) : Math.floor(Number(key.slice(1)) / 1000)
    const draws = db.draws.filter((d) => d.target_id === t.id && (range.gacha_set_id == null || d.gacha_set_id === range.gacha_set_id) && (drawId == null || d.id === drawId))
    const ids = new Set(draws.flatMap((d) => d.results).map((r) => { const p = db.prizes.find((x) => x.id === r.prize_id); return p && !p.is_lose ? fileFor(t.id, p) : null }))
    if (range.gacha_set_id == null && key == null) for (const c of t.common) ids.add(c.file_id)
    const names = db.files.filter((f) => ids.has(f.id) && f.file_type === 'file').map((f) => f.original_name)
    if (!names.length) throw new ApiError(404, '保存する景品がありません')
    return { blob: new Blob([`デモ: 本物はファイルの ZIP\n${names.join('\n')}\n`], { type: 'text/plain' }), filename: `${t.name}.txt` }
  },

  // ---- リスナー
  async listTargets(pid, include_archived = false) {
    await wait(); owned(pid)
    return db.targets.filter((t) => t.project_id === pid && (include_archived || !t.is_archived)).sort((a, b) => b.created_at.localeCompare(a.created_at) || b.id - a.id).map(targetOut)
  },
  // デモの Discord: 招待は Discord へ行かずに戻り先（/discord/callback）へ。偽のサーバーにつながる（3 択はつないだ後だけ）
  async discordState() {
    await wait(); me()
    const d = dsc()
    const cc = !!d.guild && d.category_ids.length > 0
    return { enabled: true, guild: d.guild, invite_url: `${location.pathname}#/discord/callback?code=demo&state=demo`, can_create: cc,
      guilds: d.guild ? [{ ...d.guild, category_ids: d.category_ids, visible_category_ids: d.visible ?? null, can_create: cc }] : [], bot: { online: true, user: 'ガチャボックス' }, send_link: d.send_link !== false }
  },
  async discordLink(code) {
    await wait(); me()
    if (code !== 'demo') throw new ApiError(400, '招待の確認が切れました。もう一度招待してください')
    const d = dsc()
    d.guild = { id: '9001', name: 'デモの特典サーバー' }; save()
    return { project_id: null, guild: d.guild }
  },
  async discordUnlink() { await wait(); me(); const d = dsc(); d.guild = null; d.category_ids = []; d.ch = {}; save() },
  async discordChannels(): Promise<DiscordChannels> {
    await wait(); me()
    const d = dGuild()
    const count = (k: string) => d.chans.filter((c) => c.parent_id === k).length
    return { guild: d.guild!, missing_permissions: d.category_ids.length ? ['チャンネルの管理'] : [], channels: d.chans,
      categories: Object.entries(D_CATS).map(([id, name]) => ({ id, name, count: count(id) })), total: d.chans.length + Object.keys(D_CATS).length, limit: 500,
      per_category: D_PER_CATEGORY, category_ids: d.category_ids, visible_category_ids: d.visible ?? null, categories_full: d.category_ids.length > 0 && d.category_ids.every((k) => count(k) >= D_PER_CATEGORY) }
  },
  async saveDiscordSettings(body) {
    await wait(); me()
    const d = dGuild()
    if (body.category_ids.some((k) => !(k in D_CATS))) throw new ApiError(422, 'このサーバーのカテゴリを選んでください')
    if (body.visible_category_ids?.length === 0) throw new ApiError(422, '表示するカテゴリを 1 つ以上選んでください')
    d.category_ids = [...new Set(body.category_ids)]
    if (body.visible_category_ids !== undefined) d.visible = body.visible_category_ids
    save()
  },
  async discordUnlinkGuild() { await wait(); me(); const d = dsc(); d.guild = null; d.category_ids = []; d.ch = {}; save() },
  async saveDiscordPrefs(body) { await wait(); me(); dsc().send_link = body.send_link; save() },
  async discordMembers() {
    await wait(); const u = me(); const d = dsc()
    return db.targets.filter((t) => !t.is_archived && db.projects.some((p) => p.id === t.project_id && p.owner === u.id)).map((t) => {
      const cid = d.ch[t.id] ?? null; const c = d.chans.find((x) => x.id === cid)
      return { id: t.id, name: t.name, channel_id: cid, channel_name: c?.name ?? null, guild_id: cid ? d.guild?.id ?? null : null, guild_name: cid ? d.guild?.name ?? null : null,
        last_sent_at: d.sent?.[t.id] ?? null, last_error: cid === '53' ? 'Bot にこのチャンネルの権限がありません' : null }
    })
  },
  async setMemberChannel(lid, discord) { await wait(); const t = db.targets.find((x) => x.id === lid); if (!t) throw new ApiError(404, 'メンバーが見つかりません'); dSet(t.id, discord, t.name) },
  async testMember(lid) { await wait(); const d = dsc(); if (!d.ch[lid]) throw new ApiError(409, '送り先がありません'); (d.sent ??= {})[lid] = new Date().toISOString(); save(); return { ok: true, error: null } },
  async discordProjects() { await wait(); const u = me(); const d = dsc(); return db.projects.filter((p) => p.owner === u.id).map((p) => ({ id: p.id, name: p.name, guild_id: d.guild ? d.pg?.[p.id] ?? null : null })) },
  async projectDiscordGuild(pid) { await wait(); owned(pid); const d = dsc(); return d.guild ? d.pg?.[pid] ?? null : null },
  async saveProjectDiscordGuild(pid, gid) { await wait(); owned(pid); const d = dsc(); (d.pg ??= {})[pid] = gid; save() },
  async discordGuildMembers() { await wait(); me(); return { names: dsc().guild ? ['あおい', 'みるく姫', 'ひなた'] : [], error: null } },
  async discordMessage(pid) { await wait(); owned(pid); return dsc().msg?.[pid] ?? null },
  async saveDiscordMessage(pid, template) {
    await wait(); owned(pid)
    if (template && [...template].length > TEMPLATE_MAX) throw new ApiError(422, `文面は ${TEMPLATE_MAX} 字までです`)
    const d = dsc(); const v = template?.trim() ? template : null
    if (v) (d.msg ??= {})[pid] = v; else delete d.msg?.[pid]
    save(); return v
  },
  async discordFeed(pid) { await wait(); owned(pid); return { channel_id: dsc().feed?.[pid] ?? null, guild_id: dsc().feed?.[pid] ? dsc().guild?.id ?? null : null, last_error: null } },
  async saveDiscordFeed(pid, body) {
    await wait(); owned(pid)
    const d = dGuild()
    if (body.channel_id && !d.chans.some((c) => c.id === body.channel_id)) throw new ApiError(422, 'このサーバーのテキストチャンネルを選んでください')
    if (body.channel_id) (d.feed ??= {})[pid] = body.channel_id; else delete d.feed?.[pid]
    save()
    return { channel_id: body.channel_id, guild_id: body.channel_id ? d.guild?.id ?? null : null, last_error: null }
  },
  // 見本は結果を届けない: 始める・止めるだけ
  async watchState(pid) { await wait(); owned(pid); const w = db.watch?.[pid]; return { on: !!w?.on, code: w?.code ?? null } },
  async saveWatch(pid, body) {
    await wait(); owned(pid)
    const w = db.watch?.[pid]
    const code = body.renew || !w ? token() : w.code
    ;(db.watch ??= {})[pid] = { on: body.on, code }
    save()
    return { on: body.on, code }
  },
  async publicWatch(code) { await wait(); const w = Object.values(db.watch ?? {}).find((x) => x.code === code); if (!w) throw new ApiError(404, '終わりました'); return { on: w.on } },
  async linkTargetChannel(pid, tid, discord) { await wait(); const t = targetOf(pid, tid); return dSet(t.id, discord, t.name) },
  async dashboard(pid) {
    await wait(); owned(pid)
    const ts = db.targets.filter((t) => t.project_id === pid && !t.is_archived)
    const sets = db.sets.filter((s) => s.project_id === pid)
    const ds = db.draws.filter((d) => sets.some((s) => s.id === d.gacha_set_id))
    const today = new Date(); today.setHours(0, 0, 0, 0)
    const fs = db.files.filter((f) => f.project_id === pid)
    const pt_total = ds.reduce((a, d) => a + d.pt_spent, 0)
    const costOf = (id: number | null) => db.files.find((f) => f.id === db.prizes.find((p) => p.id === id)?.file_id)?.cost_yen ?? 0
    const rate = db.users.find((u) => u.id === me().id)?.pt_yen_rate ?? null
    const cy = ds.flatMap((d) => d.results).reduce((a, r) => a + costOf(r.prize_id), 0)
    const sales = rate == null ? null : Math.round(pt_total * rate)
    const cost = !db.files.some((f) => mineFile(f) && f.cost_yen != null) ? null
      : { cost_yen: cy, pt_yen_rate: rate, sales_yen: sales, profit_yen: sales == null ? null : sales - cy, margin: sales ? Math.round(((sales - cy) / sales) * 1e4) / 1e4 : null }
    return { sets: sets.reduce((m, s) => ({ ...m, [s.status]: (m[s.status] ?? 0) + 1 }), {} as Record<string, number>), listeners: ts.length,
      unopened: ts.filter((t) => ds.some((d) => d.target_id === t.id && (!t.receive_last_opened_at || t.receive_last_opened_at < d.created_at))).length,
      files: fs.length, file_bytes: fs.reduce((a, f) => a + (f.file_size ?? 0), 0), out_of_stock: fs.filter((f) => f.stock_quantity === 0).length,
      rolls_total: ds.reduce((a, d) => a + d.results.length, 0), rolls_today: ds.filter((d) => new Date(d.created_at) >= today).reduce((a, d) => a + d.results.length, 0), pt_total, cost }
  },
  async listPeople() {
    await wait()
    return db.targets.filter((t) => !t.is_archived && db.projects.some((p) => p.id === t.project_id && p.owner === me().id)).map((t) => ({ id: t.id, name: t.name, is_archived: false, discord_channel_id: db.discord?.ch[t.id] ?? null, project_ids: [t.project_id], total_pt_spent: db.draws.filter((d) => d.target_id === t.id).reduce((a, d) => a + d.pt_spent, 0), pt_balance: 0 }))
  },
  async createPerson() { await wait(); throw new ApiError(501, 'デモでは名簿だけの人を作れません') },
  // デモ: 人はリスナー 1 人ずつ（まとめる・人ごとのリンクはサーバーだけ）
  async getPerson(id) {
    await wait()
    const t = db.targets.find((x) => x.id === id)
    if (!t) throw new ApiError(404, 'メンバーが見つかりません')
    owned(t.project_id)
    const p = db.projects.find((x) => x.id === t.project_id)!
    const pt = db.draws.filter((d) => d.target_id === t.id).reduce((a, d) => a + d.pt_spent, 0)
    return { id, name: t.name, is_archived: t.is_archived, discord_channel_id: db.discord?.ch[t.id] ?? null, dl_url: t.is_archived ? null : dlUrl(t.dl_token), total_pt_spent: pt, pt_balance: 0,
      participations: [{ target_id: t.id, project_id: p.id, project_name: p.name, is_archived: t.is_archived, dl_url: t.is_archived ? null : dlUrl(t.dl_token), prize_count: 0, total_pt_spent: pt, created_at: t.created_at }] }
  },
  async renamePerson(id, name) { const t = db.targets.find((x) => x.id === id); if (t) await api.renameTarget(t.project_id, id, name) },
  async mergePeople() { throw new ApiError(503, 'デモではまとめられません') },
  async archivePerson() { throw new ApiError(503, 'デモではアーカイブできません') },
  async restorePerson() { await wait() },
  async rotatePersonToken(id) {
    await wait()
    const t = db.targets.find((x) => x.id === id)
    if (!t) throw new ApiError(404, 'メンバーが見つかりません')
    owned(t.project_id)
    if (t.is_archived) throw new ApiError(400, 'アーカイブしたメンバーの受け取りリンクは作り直せません')
    t.dl_token = token(); t.updated_at = now()
    save()
    return { id, dl_url: dlUrl(t.dl_token), share_url: null }
  },
  async listPtEntries() { await wait(); return [] },
  async addPtEntry() { throw new ApiError(503, 'デモでは pt を登録できません') },
  async editPtEntry() { throw new ApiError(503, 'デモでは pt を登録できません') },
  async removePtEntry() { throw new ApiError(503, 'デモでは pt を登録できません') },
  async ptBulk() { throw new ApiError(503, 'デモでは pt を登録できません') },
  async resolveShort(code) { return `/dl/${code}` }, // 見本に短いリンクは無い
  async personLinks() { throw new ApiError(404, '無効なダウンロードリンクです') },
  async createTarget(pid, name, discord) {
    await wait(); owned(pid)
    const n = name
    if (!nameKey(n)) throw new ApiError(422, 'メンバーの名前を入れてください')
    const same = sameName(db.targets.filter((t) => t.project_id === pid && !t.is_archived), n)
    if (same) throw new ApiError(400, `「${same.name}」と同じ名前のメンバーがいます。その人を選ぶか、別の名前にしてください。`)
    // 送り先を先に決める（作れないときはリスナーも作らない、サーバーと同じ順）
    const ch = discord ? dChannelFor(n, discord) : null
    const t: DBTarget = { id: nid(), project_id: pid, name: n, dl_token: token(), is_archived: false, archived_at: null, archived_name: null, created_at: now(), updated_at: null, receive_last_opened_at: null, common: [] }
    db.targets.push(t)
    if (ch) dsc().ch[t.id] = ch
    save(); return targetOut(t)
  },
  async renameTarget(pid, tid, name) {
    await wait()
    const t = targetOf(pid, tid)
    if (!nameKey(name)) throw new ApiError(422, 'メンバーの名前を入れてください')
    const same = sameName(db.targets.filter((x) => x.project_id === pid && !x.is_archived && x.id !== tid), name)
    if (same) throw new ApiError(400, `「${same.name}」と同じ名前のメンバーがいます。その人を選ぶか、別の名前にしてください。`)
    t.name = name; t.updated_at = now(); save(); return targetOut(t)
  },
  async archiveTarget(pid, tid) {
    await wait()
    const t = targetOf(pid, tid)
    t.is_archived = true; t.archived_at = now(); t.archived_name = t.name; save()
  },
  async rotateToken(pid, tid) { await wait(); const t = targetOf(pid, tid); t.dl_token = token(); t.updated_at = now(); save(); return targetOut(t) },
  async addCommonFile(pid, tid, file_id) {
    await wait()
    const t = targetOf(pid, tid)
    if (!db.files.some((f) => f.id === file_id && f.project_id === pid)) throw new ApiError(404, 'ファイルが見つかりません')
    if (!t.common.some((c) => c.file_id === file_id)) t.common.push({ file_id, added_at: now() })
    save(); return targetOut(t)
  },
  async removeCommonFile(pid, tid, file_id) { await wait(); const t = targetOf(pid, tid); t.common = t.common.filter((c) => c.file_id !== file_id); save(); return targetOut(t) },

  // ---- 履歴
  async getDraw() { await wait(); throw new ApiError(503, 'デモでは履歴から直せません') },
  async editDraw() { await wait(); throw new ApiError(503, 'デモでは履歴から直せません') },
  async resendDraw() { await wait(); throw new ApiError(503, 'デモでは送れません') },
  async history(pid, q = {}) {
    await wait(); owned(pid)
    let rows = historyRows(pid)
    if (q.target_id) rows = rows.filter((r) => r.target_id === q.target_id)
    if (q.gacha_set_id) rows = rows.filter((r) => r.gacha_set_id === q.gacha_set_id)
    if (q.target_name) rows = rows.filter((r) => (r.target_name ?? '').toLowerCase().includes(q.target_name!.toLowerCase()))
    const sids = (q.gacha_set_ids ?? '').split(',').filter(Boolean).map(Number)
    if (sids.length) rows = rows.filter((r) => sids.includes(r.gacha_set_id))
    const tids = (q.tag_ids ?? '').split(',').filter(Boolean).map(Number)
    if (tids.length) rows = rows.filter((r) => tids.includes(db.prizes.find((x) => x.id === r.prize_id)?.tag_id ?? -1))
    if (q.q) { const k = q.q.toLowerCase(); rows = rows.filter((r) => [r.prize_name, r.target_name, r.gacha_set_name].some((v) => (v ?? '').toLowerCase().includes(k))) }
    if (q.draw_mode) rows = rows.filter((r) => db.sets.find((x) => x.id === r.gacha_set_id)?.draw_mode === q.draw_mode)
    if (q.date_from) rows = rows.filter((r) => r.rolled_at >= q.date_from!)
    if (q.date_to) rows = rows.filter((r) => r.rolled_at < q.date_to!)
    if (q.exclude_lose) rows = rows.filter((r) => !r.is_lose)
    const page = q.page ?? 1, size = Math.min(200, q.page_size ?? 50)
    return { items: rows.slice((page - 1) * size, page * size), total: rows.length, page, page_size: size, pages: rows.length ? Math.ceil(rows.length / size) : 0 }
  },
  async historyDraws(pid, q = {}) {
    // デモ: 1 連 1 行を 1 回の引きにまとめる（同じ時刻・メンバー・ガチャ）
    const all = await this.history(pid, { ...q, page: 1, page_size: 200 })
    const rows = (await Promise.all(Array.from({ length: Math.max(0, all.pages - 1) }, (_, i) => this.history(pid, { ...q, page: i + 2, page_size: 200 })))).flatMap((r) => r.items)
    const g = groupDraws([...all.items, ...rows])
    const page = q.page ?? 1, size = Math.min(100, q.page_size ?? 50)
    return { items: g.slice((page - 1) * size, page * size), total: g.length, page, page_size: size, pages: g.length ? Math.ceil(g.length / size) : 0 }
  },
  async allHistoryDraws(q = {}) {
    // サーバーと同じ: アーカイブしていない自分のイベントだけ。リスナーはデモでは参加者 1 人ずつ（id が同じ）
    await wait(); const u = me()
    const { project_id, listener_id, state, page = 1, page_size = 50, include_voided, ...rest } = q
    const ps = db.projects.filter((p) => p.owner === u.id && p.status === 'active')
    if (project_id != null && !ps.some((p) => p.id === project_id)) throw new ApiError(404, 'イベントが見つかりません')
    const keep = state === 'voided' ? (v: boolean) => v : state === 'all' || (state == null && include_voided) ? () => true : (v: boolean) => !v
    const groups = []
    for (const p of ps.filter((x) => project_id == null || x.id === project_id)) {
      const rows = []
      for (let n = 1; ; n++) { const r = await this.historyDraws(p.id, { ...rest, page: n, page_size: 100 }); rows.push(...r.items); if (n >= r.pages) break }
      groups.push({ project: p, rows: rows.filter((r) => keep(r.voided) && (listener_id == null || r.target_id === listener_id)) })
    }
    return mergeDraws(groups, page, Math.min(100, page_size))
  },

  // ---- 受け取り
  async dlPage(tok) {
    await wait(260)
    const t = findTarget(tok)
    if (t) return t.is_archived ? { target_name: t.archived_name ?? '', is_archived: true, files: [], text_entries: [], common_files: [], common_text_entries: [], total_files: 0, total_size: 0 } : dlFrom(t)
    const l = liveLocal(tok)
    if (l) return localDl(l)
    noLink()
  },
  async downloadInfo(tok) {
    await wait(120)
    const t = findTarget(tok)
    if (t) {
      const p = db.projects.find((x) => x.id === t.project_id)
      const owner = db.users.find((u) => u.id === p?.owner)
      if (t.is_archived) return { target_name: t.archived_name ?? '', is_archived: true, message: 'このリンクは無効化されています', project_name: null, streamer_name: null }
      t.receive_last_opened_at = now(); save()
      const pf = owner?.profile
      const profile: DLProfile | null = pf && (pf.handle || pf.bio || pf.links.length || pf.icon_file_id || (pf.show_next && mySchedules(owner!.id).some((s) => s.is_public))) ? { handle: pf.handle, bio: pf.bio, links: pf.links, icon_url: pf.icon_file_id ? demoIcon(pf.icon_file_id) : null } : null
      if (profile && pf!.show_next) {
        const nxt = expand(mySchedules(owner!.id).filter((s) => s.is_public), new Date().toISOString(), new Date(Date.now() + 400 * 86_400_000).toISOString())
          .filter((o) => !o.skipped && Date.parse(o.ends_at) > Date.now())[0]
        if (nxt) profile.next_stream = { title: nxt.title, starts_at: nxt.starts_at, ends_at: nxt.ends_at }
      }
      return { target_name: t.name, is_archived: false, project_name: p?.name ?? null, streamer_name: owner?.username ?? null, file_count: dlFrom(t).total_files,
        ...(profile ? { profile } : {}) }
    }
    const l = liveLocal(tok)
    if (l) { l.opened_at = now(); save(); return { target_name: l.target_name, is_archived: false, project_name: l.project_name, streamer_name: l.streamer_name, ...(l.expires_at ? { expires_at: l.expires_at } : {}) } }
    noLink()
  },
  async dlHistory(tok) {
    await wait(160)
    const t = findTarget(tok)
    if (t) {
      if (t.is_archived) return { target_name: t.archived_name ?? '', is_archived: true, sets: [] }
      const m = new Map<number, DLHistorySet>()
      const won = new Map<number, (string | number)[]>()
      for (const r of historyRows(t.project_id).filter((x) => x.target_id === t.id).reverse()) {
        const s = m.get(r.gacha_set_id) ?? { gacha_set_id: r.gacha_set_id, gacha_set_name: r.gacha_set_name ?? '', total_rolls: 0, wins: 0, loses: 0, pity_count: 0, distinct_prizes: 0, duplicates: 0, rolls: [] }
        s.total_rolls++; if (r.is_lose) s.loses++; else { s.wins++; won.set(r.gacha_set_id, [...(won.get(r.gacha_set_id) ?? []), r.prize_id ?? r.prize_name ?? ""]) } if (r.is_pity) s.pity_count++
        s.rolls.push({ roll_number: r.roll_number, prize_name: r.prize_name ?? '', is_lose: r.is_lose, is_pity: r.is_pity, rolled_at: r.rolled_at })
        m.set(r.gacha_set_id, s)
      }
      return { target_name: t.name, is_archived: false, sets: [...m.values()].map((s) => {
        const w = won.get(s.gacha_set_id) ?? []
        return { ...s, distinct_prizes: new Set(w).size, duplicates: dupOf(w), next_offset: null }
      }) }
    }
    const l = db.local[tok]
    if (!l) noLink()
    const m = new Map<number, DLHistorySet>()
    const won = new Map<number, string[]>()  // ローカルの記録は景品の ID を持たないので名前で種類を数える
    l.items.forEach((x, i) => {
      const s = m.get(x.set_id) ?? { gacha_set_id: x.set_id, gacha_set_name: x.set, total_rolls: 0, wins: 0, loses: 0, pity_count: 0, distinct_prizes: 0, duplicates: 0, rolls: [] }
      s.total_rolls++; if (x.lose) s.loses++; else { s.wins++; won.set(x.set_id, [...(won.get(x.set_id) ?? []), x.name]) } if (x.pity) s.pity_count++
      s.rolls.push({ roll_number: i + 1, prize_name: x.name, is_lose: x.lose, is_pity: x.pity, rolled_at: x.at })
      m.set(x.set_id, s)
    })
    return { target_name: l.target_name, is_archived: false, sets: [...m.values()].map((s) => {
      const w = won.get(s.gacha_set_id) ?? []
      return { ...s, distinct_prizes: new Set(w).size, duplicates: dupOf(w), next_offset: null }
    }) }
  },
  async dlHistoryRolls(tok, sid, kind, offset) {
    const s = (await api.dlHistory(tok)).sets.find((x) => x.gacha_set_id === sid)
    const rows = (s?.rolls ?? []).filter((r) => kind === 'all' || (kind === 'win' ? !r.is_lose : kind === 'lose' ? r.is_lose : r.is_pity))
    return { rolls: rows.slice(offset, offset + 200), next_offset: offset + 200 < rows.length ? offset + 200 : null }
  },
  async downloadZip(tok, gacha_set_id) {
    const page = await api.dlPage(tok)
    const fs = page.files.concat(page.common_files).filter((f) => gacha_set_id == null || f.gacha_set_id === gacha_set_id)
    const name = gacha_set_id != null ? fs[0]?.gacha_set_name ?? 'gacha' : page.target_name
    return { blob: new Blob([`デモ: 本物はファイルの ZIP\n${fs.map((f) => f.original_name).join('\n')}\n`], { type: 'text/plain' }), filename: `${name}.txt` }
  },
  async downloadFile(tok, fid) {
    const page = await api.dlPage(tok)
    const f = page.files.concat(page.common_files).find((x) => x.id === fid)
    if (!f) noLink()
    return { blob: new Blob([`${f.original_name}\nデモ: 本物では景品のファイルそのもの\n`], { type: 'text/plain' }), filename: `${f.original_name}.txt` }
  },
  // 模型の音声は短い無音の WAV。動画は中身が無いので「この形式はここでは再生できません」になる
  mediaUrl(_tok, fid) {
    const f = db.files.find((x) => x.id === fid)
    return f?.mime_type?.startsWith('audio/') ? silentWav() : 'data:video/mp4;base64,'
  },
  tagColors(tok) {
    const t = findTarget(tok)
    if (t) return Object.fromEntries(db.tags.filter((x) => x.project_id === t.project_id).map((x) => [x.name, x.color ?? '#64748b']))
    const l = db.local[tok]
    return l ? Object.fromEntries(l.items.filter((x) => x.tag).map((x) => [x.tag!, x.color ?? '#64748b'])) : {}
  },

  // ---- 自分の景品
  async addMyLink(link) {
    await wait()
    const u = me()
    const m = link.trim().match(/dl\/([A-Za-z0-9_-]+)/)
    const tok = m ? m[1] : link.trim()
    const t = findTarget(tok), l = db.local[tok]
    if ((!t || t.is_archived) && !l) throw new ApiError(404, 'このリンクは見つかりません')
    const dup = db.links.find((x) => x.user_id === u.id && x.token === tok)
    if (dup) return dup
    const info = await api.downloadInfo(tok)
    const page = await api.dlPage(tok)
    const row = { id: nid(), user_id: u.id, token: tok, project_name: info.project_name ?? '', streamer_name: info.streamer_name, target_name: info.target_name, file_count: page.total_files + page.text_entries.length + page.common_text_entries.length, dl_url: `#/dl/${tok}`, status: 'ok' as const }
    db.links.unshift(row); save(); return row
  },
  async myLinks() {
    await wait(100)
    const u = me()
    return db.links.filter((x) => x.user_id === u.id).map((x) => {
      const t = findTarget(x.token)
      const status: MyLink['status'] = t ? (t.is_archived ? 'archived' : 'ok') : db.local[x.token] ? 'ok' : 'rotated'
      return { ...x, status, dl_url: status === 'ok' ? x.dl_url : null }
    })
  },
  async removeMyLink(id) {
    const u = me()
    const i = db.links.findIndex((x) => x.id === id && x.user_id === u.id)
    if (i < 0) throw new ApiError(404, '見つかりません')
    db.links.splice(i, 1); save()
  },

  // ---- 公開一覧・招待・サイト管理（デモでは空。サイト管理はサーバーでだけ）
  async publicProjects() { await wait(); return [] },
  async publicPage() { await wait(); throw new ApiError(404, '公開されたイベントが見つかりません') },
  async publicHistory() { await wait(); throw new ApiError(404, '公開されたイベントが見つかりません') },
  // 好きな物と交換（サーバーの list_gacha_pity_grants の status=pending・choose_pity_grant と同じ、#706）
  async pityGrants(pid, sid) {
    await wait(); const s = setOf(pid, sid)
    return (db.grants ?? []).filter((g) => g.gacha_set_id === s.id && g.status === 'pending').sort((a, b) => a.id - b.id)
      .map((g) => ({ id: g.id, gacha_set_id: g.gacha_set_id, target_id: g.target_id, status: g.status, created_at: g.created_at }))
  },
  async choosePityGrant(pid, sid, gid, prize_id) {
    await wait(); const s = setOf(pid, sid)
    const g = (db.grants ?? []).find((x) => x.id === gid && x.gacha_set_id === s.id)
    if (!g) throw new ApiError(404, '天井付与が見つかりません')
    if (g.status !== 'pending') throw new ApiError(409, 'この天井付与は既に決定済みです')
    const p = db.prizes.find((x) => x.id === prize_id && x.gacha_set_id === s.id)
    const f = p?.file_id != null ? db.files.find((x) => x.id === p.file_id) : undefined
    if (!p || p.is_lose || (p.file_id != null && !f)) throw new ApiError(422, '選択できない景品です')
    // 引切はふだんの抽選と同じく、もう出た景品は渡さない（全体はほかの人の分も、メンバーごとはその人の分、#535）
    if (s.draw_mode !== 'repeatable') {
      const { ws, g: lg } = toLocal(s)
      if (countOf(tallyOf(ws, lg.local_id, s.draw_mode === 'exhaustible_set' ? null : ll(g.target_id)).prizes, pl(p.id)) > 0) throw new ApiError(409, '引切型なので、この景品はもう出ています')
    }
    if (f && f.stock_quantity != null && f.stock_quantity <= 0) throw new ApiError(422, '景品の在庫がありません')
    if (f && f.stock_quantity != null) f.stock_quantity -= 1
    // 選んだ景品は天井の 1 行の引きとして記録する（受け取りページ・履歴はここから出る）。
    // サーバーの kind="pity" の引きと同じく、有料・配ポスの連数も pt も 0 なので天井の累計には数えない
    const at = now()
    db.draws.push({ id: nid(), gacha_set_id: s.id, target_id: g.target_id, kind: 'count', pt_spent: 0, paid_rolls: 0, haipos_rolls: 0, created_at: at, results: [{ prize_id: p.id, is_pity: true, pity_rule_index: null }] })
    g.status = 'granted'; g.gacha_prize_id = p.id; g.granted_at = at
    save()
  },
  async myInvitations() { await wait(); me(); return [] },
  async createInvitation() { await wait(); me(); return { invite_url: `${location.origin}${location.pathname}#/invite?token=demo` } },
  async deleteInvitation() { await wait() },
  async adminStats() { throw new ApiError(403, 'この操作にはサイト管理者権限が必要です') },
  async adminUsage() { throw new ApiError(403, 'この操作にはサイト管理者権限が必要です') },
  async planView() {},
  async adminUsers() { throw new ApiError(403, 'この操作にはサイト管理者権限が必要です') },
  async adminCreateUser() { throw new ApiError(403, 'この操作にはサイト管理者権限が必要です') },
  async adminSetRole() { throw new ApiError(403, '') },
  async adminSetActive() { throw new ApiError(403, '') },
  async adminSetStorage() { throw new ApiError(403, '') },
  async adminSetPassword() { throw new ApiError(403, '') },
  async adminDeleteUser() { throw new ApiError(403, '') },
  async adminInvitations() { throw new ApiError(403, '') },
  async adminCreateInvitation() { throw new ApiError(403, '') },
  async adminDeleteInvitation() { throw new ApiError(403, '') },
  async adminDiscord() { throw new ApiError(403, '') },
  async adminSaveDiscord() { throw new ApiError(403, '') },
  async adminGuestLinks() { throw new ApiError(404, '') },
  async adminStopGuestLink() { throw new ApiError(404, '') },

  // ---- 配信予定（#391）
  async listSchedules() { await wait(); return mySchedules(me().id).map(scheduleOut) },
  async createSchedule(body) {
    await wait()
    const u = me()
    const s: DBSchedule = { ...scheduleFields(body, []), id: nid(), owner: u.id, created_at: now(), updated_at: now() }
    ;(db.schedules ??= []).push(s); save()
    return scheduleOut(s)
  },
  async updateSchedule(id, body) {
    await wait()
    const s = scheduleOf(id)
    Object.assign(s, scheduleFields(body, s.skip_dates), { updated_at: now() }); save()
    return scheduleOut(s)
  },
  async deleteSchedule(id) { await wait(); const s = scheduleOf(id); db.schedules = db.schedules!.filter((x) => x !== s); save() },
  async occurrences(start, end) {
    await wait()
    const u = me()
    const iso = /T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/, span = Date.parse(end) - Date.parse(start)
    if (!iso.test(start) || !iso.test(end) || !(span > 0 && span <= 62 * 86_400_000)) throw new ApiError(422, '期間が正しくありません')
    return expand(mySchedules(u.id), start, end)
  },
  async skipDate(id, date) {
    await wait()
    const s = scheduleOf(id)
    s.skip_dates = [...new Set([...s.skip_dates, date])].sort(); s.updated_at = now(); save()
    return scheduleOut(s)
  },
  async unskipDate(id, date) {
    await wait()
    const s = scheduleOf(id)
    s.skip_dates = s.skip_dates.filter((x) => x !== date); s.updated_at = now(); save()
    return scheduleOut(s)
  },

  // ---- ローカルモードの受け取りリンク
  async publishDraw(ws, gachaId, listenerId, guest) {
    await wait(120)
    const u = guest ? { username: 'ゲスト' } : me()
    const listener = ws.listeners.find((l) => l.local_id === listenerId)
    const tagOf = new Map(ws.tags.map((t) => [t.local_id, t]))
    const items: LocalReceive['items'] = []
    const setIds = new Map<string, number>()
    for (const d of ws.draws) {
      if (d.listener_local_id !== listenerId) continue
      const g = ws.gachas.find((x) => x.local_id === d.gacha_local_id)
      if (!setIds.has(d.gacha_local_id)) setIds.set(d.gacha_local_id, setIds.size + 1)
      d.results.forEach((r) => {
        const p = g?.prizes.find((x) => x.local_id === r.prize_local_id)
        if (!p) return
        const t = p.tag_local_id ? tagOf.get(p.tag_local_id) : undefined
        items.push({ id: items.length + 1, name: p.name, tag: p.is_lose ? null : t?.name ?? null, color: t?.color ?? null, set: g?.name ?? '', set_id: setIds.get(d.gacha_local_id)!, at: d.at, lose: p.is_lose, pity: r.is_pity })
      })
    }
    let tok = Object.keys(db.local).find((k) => db.local[k].listener_local_id === listenerId) ?? token()
    // ログインなしで出したリンクは最初に出した時から 30 日（#389）。足しても延ばさない
    const expires_at = db.local[tok] ? db.local[tok].expires_at ?? null : guest ? new Date(Date.now() + 30 * 86_400_000).toISOString() : null
    db.local[tok] = { listener_local_id: listenerId, opened_at: db.local[tok]?.opened_at ?? null, expires_at, project_name: ws.gachas.find((g) => g.local_id === gachaId)?.name ?? '', streamer_name: u.username, target_name: listener?.name ?? '', items }
    save()
    return { token: tok, dl_url: dlUrl(tok), expires_at }
  },
  async claimDevice() {
    await wait(120)
    me()
    const moved = Object.values(db.local).filter((x) => x.expires_at && Date.parse(x.expires_at) > Date.now())
    for (const x of moved) x.expires_at = null
    save()
    return moved.length > 0
  },
  openedAt(listenerId) {
    db = load()
    return Object.values(db.local).find((x) => x.listener_local_id === listenerId)?.opened_at ?? null
  },
}
