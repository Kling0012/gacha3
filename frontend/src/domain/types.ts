// ローカルの形 v1（docs/spec-p0.md「ローカルの形 v1」）。取り込みの API もこの形を受け取る。
export type DrawMode = 'repeatable' | 'exhaustible_set' | 'exhaustible_target'
export type ProbabilityMode = 'weight' | 'fixed'

export interface Tag {
  local_id: string
  name: string
  color: string
  probability: number
  sort_order: number
}

export interface Prize {
  local_id: string
  name: string
  tag_local_id: string | null
  weight: number
  is_lose: boolean
  lose_message: string | null
  stock_quantity: number | null
  /** 同じ値の景品は 1 つの在庫を分け合う（デモで同じファイルを使う景品、#609）。無ければ景品ごとの在庫（端末のガチャ） */
  stock_key?: string | null
  /** コンプで渡す。無ければ渡す（#382、#515） */
  comp_eligible?: boolean
}

export type PityType = 'per_draw' | 'every_n' | 'total_count' | 'total_pt'
export type PityReward =
  | { kind: 'tag_at_least'; tag_local_id: string }
  | { kind: 'prize'; prize_local_id: string }
  | { kind: 'choice' }

export interface PityRule {
  type: PityType
  n: number
  quantity: number
  reward: PityReward
  include_haipos?: boolean // 確定枠: 配ポスの無料分も連数に入れる（既定は入れない）
}

export interface Bundle {
  pt: number
  rolls: number
}

export interface PtSettings {
  pt_per_roll: number | null
  bundles: Bundle[]
  comp_pt: number | null
  haipos_free_rolls: number | null
}

export interface Gacha {
  local_id: string
  name: string
  draw_mode: DrawMode
  probability_mode: ProbabilityMode
  pity_count: number | null
  pity_rules: PityRule[]
  /** 天井の累計に配ポスの無料分も数える（デモのサーバーのガチャの設定、#705）。無ければ有料の回だけ（端末のガチャ） */
  pity_counts_free?: boolean
  pt: PtSettings
  prizes: Prize[]
}

export interface Listener {
  local_id: string
  name: string
}

export interface DrawResult {
  prize_local_id: string | null // null = 好きな物と交換（あとで選ぶ）
  is_pity: boolean
  pity_rule_index?: number
}

export type DrawKind = 'count' | 'pt' | 'comp'

export interface Draw {
  local_id: string
  gacha_local_id: string
  listener_local_id: string
  kind: DrawKind
  pt_spent: number
  paid_rolls: number
  haipos_rolls: number
  at: string
  results: DrawResult[]
}

/**
 * 引いた記録から消えた分の累計（#124-4）。記録は MAX_DRAWS 件で古い物から消えるが、
 * 天井の累計・配ポス・在庫・引切の数えは消えた分も含めて続ける。コンプは天井の累計に数えない。
 */
export interface ListenerTally {
  rolls: number // 有料と配ポスの連数
  paid?: number // 有料の連数（天井の累計）。#124 の直しより前の保存には無い
  pt: number
  comp_pt?: number // コンプの pt（pt には入れない）。取り込みでサーバーの pt にそろえるため（#228）
  haipos: number // 配ポスを使った回数
  prizes: Record<string, number> // 景品ごとに出た数
}

export interface Workspace {
  format: 'gacha3-local'
  version: 1
  exported_at: string
  name: string
  tags: Tag[]
  gachas: Gacha[]
  listeners: Listener[]
  draws: Draw[]
  /** ガチャごと → リスナーごとの、記録から消えた分の累計。この欄ができる前の保存には無い */
  tallies?: Record<string, Record<string, ListenerTally>>
}

export const MAX_DRAWS = 1000
