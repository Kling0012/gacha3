import type { Gacha, PityRule, Prize, Tag, Workspace } from './types.ts'

export function uid(prefix: string): string {
  const r = crypto.getRandomValues(new Uint32Array(2))
  return `${prefix}${r[0].toString(36)}${r[1].toString(36)}`.slice(0, 12)
}

// sort_order は大きいほど上（サーバーの既定と同じ）。ハズレは並びの外（tags.ts の rank で常に一番下）。
export const DEFAULT_TAGS: Tag[] = [
  { local_id: 't-ssr', name: 'SSR', color: '#d97706', probability: 3, sort_order: 3 },
  { local_id: 't-sr', name: 'SR', color: '#7c3aed', probability: 12, sort_order: 2 },
  { local_id: 't-r', name: 'R', color: '#2563eb', probability: 35, sort_order: 1 },
  { local_id: 't-n', name: 'N', color: '#64748b', probability: 50, sort_order: 0 },
  { local_id: 't-lose', name: 'ハズレ', color: '#9ca3af', probability: 0, sort_order: 0 },
]

export function emptyWorkspace(): Workspace {
  return {
    format: 'gacha3-local',
    version: 1,
    exported_at: new Date().toISOString(),
    name: '',
    tags: structuredClone(DEFAULT_TAGS),
    gachas: [],
    listeners: [],
    draws: [],
    tallies: {},
  }
}

function prize(name: string, tag: string, weight: number, lose = false): Prize {
  return { local_id: uid('p'), name, tag_local_id: tag, weight, is_lose: lose, lose_message: null, stock_quantity: null }
}

export type TemplateId = 'yami' | 'digital' | 'real' | 'role' | 'blank'

export const TEMPLATES: { id: TemplateId; name: string; price: string }[] = [
  { id: 'yami', name: '闇ガチャ', price: '1回 10pt' },
  { id: 'digital', name: 'デジタル', price: '300pt・11連 3,000pt' },
  { id: 'real', name: 'リアグ', price: '500pt・11連 5,000pt' },
  { id: 'role', name: '役職ガチャ', price: '1回 100pt・肩書きを配る' },
  { id: 'blank', name: '空のガチャ', price: '' },
]

export function fromTemplate(id: TemplateId): Gacha {
  const base: Gacha = {
    local_id: uid('g'),
    name: '新しいガチャ',
    draw_mode: 'repeatable',
    probability_mode: 'weight',
    pity_count: null,
    pity_rules: [],
    pt: { pt_per_roll: 300, bundles: [], comp_pt: null, haipos_free_rolls: null },
    prizes: [],
  }
  if (id === 'yami') {
    return {
      ...base,
      name: '闇ガチャ',
      pt: { pt_per_roll: 10, bundles: [], comp_pt: null, haipos_free_rolls: null },
      prizes: [
        prize('限定ボイス', 't-ssr', 2),
        prize('サイン入り壁紙', 't-sr', 8),
        prize('おやすみボイス', 't-r', 20),
        prize('ハズレ', 't-lose', 70, true),
      ],
    }
  }
  if (id === 'digital') {
    return {
      ...base,
      name: 'デジタルガチャ',
      pt: { pt_per_roll: 300, bundles: [], comp_pt: 30000, haipos_free_rolls: 1 },
      pity_rules: [{ type: 'per_draw', n: 11, quantity: 1, reward: { kind: 'tag_at_least', tag_local_id: 't-sr' } }],
      prizes: [
        prize('ボイス「ただいま」', 't-ssr', 3),
        prize('ロック画面', 't-sr', 6),
        prize('アイコン', 't-sr', 6),
        prize('壁紙 A', 't-r', 17.5),
        prize('壁紙 B', 't-r', 17.5),
        prize('スタンプ', 't-n', 50),
      ],
    }
  }
  if (id === 'real') {
    return {
      ...base,
      name: 'リアグガチャ',
      pt: { pt_per_roll: 500, bundles: [], comp_pt: null, haipos_free_rolls: null },
      pity_rules: [{ type: 'total_count', n: 50, quantity: 1, reward: { kind: 'tag_at_least', tag_local_id: 't-ssr' } }],
      prizes: [
        { ...prize('アクスタ', 't-ssr', 5), stock_quantity: 3 },
        prize('缶バッジ', 't-sr', 25),
        prize('ステッカー', 't-r', 70),
      ],
    }
  }
  if (id === 'role') {
    // 役職ガチャ: 景品はファイル無しの肩書き（受け取りページでは名前だけ・コピーできる）。候補は「まとめて貼る」で足す
    return {
      ...base,
      name: '役職ガチャ',
      pt: { pt_per_roll: 100, bundles: [], comp_pt: null, haipos_free_rolls: null },
      prizes: [
        prize('推しの盾', 't-ssr', 3),
        prize('特攻隊長', 't-sr', 12),
        prize('深夜組', 't-r', 17.5),
        prize('初見さん係', 't-r', 17.5),
        prize('拍手係', 't-n', 25),
        prize('見守り隊', 't-n', 25),
      ],
    }
  }
  return { ...base, name: '新しいガチャ' }
}

/** 景品の参照を表で付け替えた天井の決まり（表に無い物はそのまま） */
function remapRules(rules: PityRule[], ids: Map<string, string>): PityRule[] {
  return rules.map((r) => (r.reward.kind === 'prize' && ids.has(r.reward.prize_local_id) ? { ...r, reward: { kind: 'prize', prize_local_id: ids.get(r.reward.prize_local_id)! } } : r))
}

/**
 * ガチャの複製（#542）。ガチャと景品ごとに新しい local_id を振り、天井の「景品を指定」も複製の中の景品へ付け替える。
 * 景品の local_id はガチャをまたいで重ならない（取り込みのサーバーは重なると断る）。
 */
export function copyGacha(g: Gacha, name: string): Gacha {
  const c = JSON.parse(JSON.stringify(g)) as Gacha // 画面の g は reactive（structuredClone できない）
  const ids = new Map(c.prizes.map((p) => [p.local_id, uid('p')]))
  c.local_id = uid('g')
  c.name = name
  c.prizes = c.prizes.map((p) => ({ ...p, local_id: ids.get(p.local_id)! }))
  c.pity_rules = remapRules(c.pity_rules, ids)
  return c
}

/**
 * 取り込みに送る形の ws（#542）。直す前の複製で景品の local_id がガチャをまたいで重なっていたら、
 * 後のガチャの景品を別の id に直し、そのガチャの記録・累計・天井の参照も同じ表で付け替える。重なりが無ければ ws をそのまま返す。ws は変えない。
 */
export function uniquePrizeIds(ws: Workspace): Workspace {
  const taken = new Set<string>()
  const maps = new Map<string, Map<string, string>>()
  const all = new Set(ws.gachas.flatMap((g) => g.prizes.map((p) => p.local_id)))
  for (const g of ws.gachas) {
    // 前のガチャと重なる物だけを直す（同じガチャの中の重なりは直さない）
    const m = new Map<string, string>()
    for (const p of g.prizes) {
      if (!taken.has(p.local_id) || m.has(p.local_id)) continue
      let id = `${p.local_id}-${g.local_id}`
      for (let i = 2; all.has(id) || taken.has(id); i++) id = `${p.local_id}-${g.local_id}-${i}`
      m.set(p.local_id, id)
    }
    for (const p of g.prizes) taken.add(m.get(p.local_id) ?? p.local_id)
    if (m.size) maps.set(g.local_id, m)
  }
  if (!maps.size) return ws
  const re = (gid: string, pid: string | null) => (pid != null ? maps.get(gid)?.get(pid) ?? pid : pid)
  const tallies = ws.tallies === undefined ? undefined : (JSON.parse(JSON.stringify(ws.tallies)) as Workspace['tallies']) // reactive でも写せるように
  if (tallies && typeof tallies === 'object') {
    for (const [gid, m] of maps) {
      const per: unknown = Object.prototype.hasOwnProperty.call(tallies, gid) ? tallies[gid] : null
      if (!per || typeof per !== 'object') continue
      for (const t of Object.values(per as Record<string, unknown>)) {
        const rec = t as { prizes?: unknown }
        if (!rec || typeof rec !== 'object' || !rec.prizes || typeof rec.prizes !== 'object') continue
        rec.prizes = Object.fromEntries(Object.entries(rec.prizes as Record<string, unknown>).map(([pid, n]) => [m.get(pid) ?? pid, n]))
      }
    }
  }
  return {
    ...ws,
    gachas: ws.gachas.map((g) => {
      const m = maps.get(g.local_id)
      return m ? { ...g, prizes: g.prizes.map((p) => ({ ...p, local_id: m.get(p.local_id) ?? p.local_id })), pity_rules: remapRules(g.pity_rules, m) } : g
    }),
    draws: ws.draws.map((d) => (maps.has(d.gacha_local_id) ? { ...d, results: d.results.map((r) => ({ ...r, prize_local_id: re(d.gacha_local_id, r.prize_local_id) })) } : d)),
    tallies,
  }
}
