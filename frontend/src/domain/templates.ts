import type { Gacha, Prize, Tag, Workspace } from './types.ts'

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
      pt: { pt_per_roll: 300, bundles: [{ pt: 3000, rolls: 11 }], comp_pt: 30000, haipos_free_rolls: 1 },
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
      pt: { pt_per_roll: 500, bundles: [{ pt: 5000, rolls: 11 }], comp_pt: null, haipos_free_rolls: null },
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
      pt: { pt_per_roll: 100, bundles: [{ pt: 1000, rolls: 11 }], comp_pt: null, haipos_free_rolls: null },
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
