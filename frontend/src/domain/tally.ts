// 引いた記録の累計（#124-4）。
// 引いた記録は MAX_DRAWS 件で古い物から消える。天井の累計・配ポス・在庫・引切の数えが消えて戻らないよう、
// 消えた分は ws.tallies[ガチャ][リスナー] に足していく。数えるときは「消えた分の累計 ＋ 残っている記録」。
// この欄ができる前の保存には tallies が無い。そのときは残っている記録だけから数える（今まで通り）。
import { MAX_DRAWS, type Draw, type Workspace } from './types.ts'

type Rec = Record<string, unknown>
type Tallies = NonNullable<Workspace['tallies']>

const isRec = (v: unknown): v is Rec => !!v && typeof v === 'object' && !Array.isArray(v)
/** 0 より大きい数だけを数える。壊れた保存で足し算が NaN や負にならないように */
const pos = (v: unknown): number => (typeof v === 'number' && v > 0 ? v : 0)
const has = (o: object, k: string) => Object.prototype.hasOwnProperty.call(o, k)

/** rec[key] の数。自分の持ち物でなければ 0。constructor などの名前を上の段から拾わない */
export const countOf = (rec: unknown, key: string): number => (isRec(rec) && has(rec, key) ? pos(rec[key]) : 0)

/** obj[key] がオブジェクトならそれを、無ければ新しく作って入れる。key が __proto__ などでも自分の持ち物として扱う */
function slot<T extends object>(obj: Rec, key: string, make: () => T): T {
  if (has(obj, key)) {
    const cur: unknown = obj[key]
    if (isRec(cur)) return cur as T
  }
  const v = make()
  Object.defineProperty(obj, key, { value: v, writable: true, enumerable: true, configurable: true })
  return v
}

/** 保存の累計の有料の連数。#225 の保存には paid が無いので rolls を使う */
// shortcut: 配ポス分だけ多く数える、#225〜この直しの間に 1000 件を越えて配ポスを使った端末だけ
const paidOf = (v: Rec): number => pos(has(v, 'paid') ? v.paid : v.rolls)

/** 記録 1 件分を累計に足す。コンプは天井の累計に数えない。配ポスは使ったときだけ。出た景品は全部数える */
function addInto(t: Rec, d: Draw): void {
  if (d.kind !== 'comp') { t.paid = paidOf(t) + pos(d.paid_rolls); /* rolls を足す前に読む（#225 の累計には paid が無い） */ t.rolls = pos(t.rolls) + pos(d.paid_rolls) + pos(d.haipos_rolls); t.pt = pos(t.pt) + pos(d.pt_spent) }
  else t.comp_pt = pos(t.comp_pt) + pos(d.pt_spent) // 天井の数え・表示には使わない。取り込みでサーバーの pt（コンプを含む）にそろえるため（#228）
  if (pos(d.haipos_rolls) > 0) t.haipos = pos(t.haipos) + 1
  const prizes = slot(t, 'prizes', () => ({}) as Record<string, number>)
  for (const r of d.results) if (r.prize_local_id) prizes[r.prize_local_id] = countOf(prizes, r.prize_local_id) + 1
}

/** 保存や書き出しの中の tallies。形がおかしければ空（= 残っている記録だけから数える） */
export function talliesOf(v: unknown): Tallies {
  return (isRec(v) ? v : {}) as Tallies
}

/**
 * 数えるための累計。記録から消えた分と残っている記録を同じ形で足したもの。
 * listenerId を渡せばそのリスナーだけ、null なら全員。
 * rolls は有料と配ポスの連数（一覧の「N 回」）、paid は有料の連数（天井の累計。#124）。
 */
export interface Tally { rolls: number; paid: number; pt: number; comp_pt: number; haipos: number; prizes: Rec }

export function tallyOf(ws: Workspace, gachaId: string, listenerId: string | null): Tally {
  const t = { rolls: 0, paid: 0, pt: 0, comp_pt: 0, haipos: 0, prizes: {} as Rec }
  const all = talliesOf(ws.tallies)
  if (has(all, gachaId)) {
    const perGacha: unknown = all[gachaId]
    if (isRec(perGacha)) {
      for (const key of Object.keys(perGacha)) {
        if (listenerId && key !== listenerId) continue
        const v: unknown = perGacha[key]
        if (!isRec(v)) continue
        t.rolls = pos(t.rolls) + pos(v.rolls); t.paid = pos(t.paid) + paidOf(v); t.pt = pos(t.pt) + pos(v.pt); t.comp_pt = pos(t.comp_pt) + pos(v.comp_pt)
        if (pos(v.haipos) > 0) t.haipos = pos(t.haipos) + 1
        if (isRec(v.prizes)) for (const pid of Object.keys(v.prizes)) t.prizes[pid] = countOf(t.prizes, pid) + pos(v.prizes[pid])
      }
    }
  }
  for (const d of ws.draws) {
    if (d.gacha_local_id !== gachaId) continue
    if (listenerId && d.listener_local_id !== listenerId) continue
    addInto(t, d)
  }
  return t
}

/**
 * 取り込みに送る累計（#228）。記録から消えた分だけを、数えと同じ読み方で。
 * ガチャと景品は今ある物だけ（消した景品はサーバーに行き先が無く、送ると取り込み全体が断られる）。
 */
export function savedTallies(ws: Workspace): Record<string, Record<string, Omit<Tally, 'rolls' | 'comp_pt'> & { comp_pt?: number }>> {
  const all = talliesOf(ws.tallies)
  const saved = { ...ws, draws: [] }
  const out: Rec = {}
  for (const g of ws.gachas) {
    const gid = g.local_id
    const ids = new Set(g.prizes.map((p) => p.local_id))
    const perGacha: unknown = has(all, gid) ? all[gid] : null
    if (!isRec(perGacha)) continue
    for (const lid of Object.keys(perGacha)) {
      if (!isRec(perGacha[lid])) continue
      const { paid, pt, comp_pt, haipos, prizes } = tallyOf(saved, gid, lid)
      slot(slot(out, gid, () => ({})), lid, () => ({ paid, pt, ...(comp_pt > 0 ? { comp_pt } : {}), haipos, prizes: Object.fromEntries(Object.entries(prizes).filter(([id]) => ids.has(id))) }))
    }
  }
  return out as ReturnType<typeof savedTallies>
}

/**
 * 取り込みに送る記録と累計（#541）。消した景品を指す結果もサーバーに行き先が無く、送ると取り込み全体が断られる。
 * その結果は記録から外し、外した有料の連数・配ポスを使ったこと・記録ごと無くなった回の pt は累計（開始値）へ移す。
 * 天井の累計・配ポス・pt の数えは消す前と同じ。消した景品の個数は savedTallies と同じく送らない。ws は変えない。
 */
export function importRecords(ws: Workspace): { draws: Draw[]; tallies: ReturnType<typeof savedTallies> } {
  const tallies = savedTallies(ws)
  const draws: Draw[] = []
  for (const d of ws.draws) {
    const g = ws.gachas.find((x) => x.local_id === d.gacha_local_id)
    if (!g) continue
    const ids = new Set(g.prizes.map((p) => p.local_id))
    // 並びの位置で有料・配ポス・天井のおまけを分ける（サーバーと同じ）
    const paidN = pos(d.paid_rolls), haiposN = pos(d.haipos_rolls)
    let gonePaid = 0, goneHaipos = 0
    const results = d.results.filter((r, i) => {
      if (r.prize_local_id == null || ids.has(r.prize_local_id)) return true
      if (i < paidN) gonePaid++
      else if (i < paidN + haiposN) goneHaipos++
      return false
    })
    if (results.length === d.results.length) { draws.push(d); continue }
    const kept: Draw = { ...d, results, paid_rolls: paidN - gonePaid, haipos_rolls: haiposN - goneHaipos }
    const t = slot(slot(tallies as Rec, d.gacha_local_id, () => ({}) as Rec), d.listener_local_id, () => ({ paid: 0, pt: 0, haipos: 0, prizes: {} }) as Rec)
    t.paid = pos(t.paid) + gonePaid
    if (haiposN > 0 && kept.haipos_rolls === 0) t.haipos = pos(t.haipos) + 1
    // 景品の結果が残らない回はサーバーに行が書かれず pt も残らないので、pt を累計へ移す
    if (!results.some((r) => r.prize_local_id != null)) {
      if (d.kind === 'comp') t.comp_pt = pos(t.comp_pt) + pos(d.pt_spent)
      else t.pt = pos(t.pt) + pos(d.pt_spent)
      kept.pt_spent = 0
    }
    if (results.length) draws.push(kept)
  }
  return { draws, tallies }
}

/** そのガチャで今まで引いた連数（一覧の「N 回」）。消えた分も含む。コンプは数えない */
export function gachaRolls(ws: Workspace, gachaId: string): number {
  return pos(tallyOf(ws, gachaId, null).rolls)
}

/** 記録の上限を超えた古い物を消して、累計に入れる。draws は新しい物が先頭。消した件数を返す */
export function trimDraws(w: Workspace): number {
  if (w.draws.length <= MAX_DRAWS) return 0
  const dropped = w.draws.splice(MAX_DRAWS)
  const all = (w.tallies = talliesOf(w.tallies))
  for (const d of dropped) addInto(slot(slot(all, String(d.gacha_local_id), () => ({})), String(d.listener_local_id), () => ({ rolls: 0, paid: 0, pt: 0, haipos: 0, prizes: {} })), d)
  return dropped.length
}

/**
 * 結果に NEW を付けるための「この回より前に持っていた景品」（#513）。
 * 消えた分の累計と、この回（drawId）を除いた at までの記録から数える。試し引きは drawId が null。
 */
export function ownedBefore(ws: Workspace, gachaId: string, listenerId: string, drawId: string | null, at: string): Set<string> {
  const draws = ws.draws.filter((d) => d.local_id !== drawId && d.at <= at)
  return new Set(Object.keys(tallyOf({ ...ws, draws }, gachaId, listenerId).prizes))
}
