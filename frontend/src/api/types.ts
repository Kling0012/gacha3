// サーバーの API の口。名前と形は gacha3 master の backend（app/routers・app/schemas）と、
// docs/spec-p0.md の「新規・変更」に合わせてある。各メソッドの上の行が本物のパス。
// デモは mock.ts（ブラウザの中の偽サーバー）が実装する。本物は同じ Api を fetch で書いて index.ts の 1 行を差し替える。
import type { Bundle, DrawMode, ProbabilityMode, Workspace } from '../domain/types.ts'
import type { ItemKind } from '../domain/prizeKind.ts'

export type Iso = string

// ---- アカウント
export type TourId = 'main' | 'gacha' | 'run' | 'members' | 'history'
// 画面の上の案内の進み具合（#350）。アカウントごとにサーバーに持つ
export interface UiTour { offer: boolean; done: Partial<Record<TourId, boolean>>; cur: { id: TourId; i: number; ctx?: Record<string, unknown> | null } | null }
export interface AuthUser { id: number; email: string; username: string | null; site_role?: string; last_mode?: string | null; ui_tour?: UiTour }
// ---- 受け取りページの配信者欄（#390）
/** 自分の設定（GET/PUT /api/me/profile）。どれも空なら受け取りページは今まで通り名前だけ */
export interface Profile { handle: string | null; bio: string | null; links: { url: string }[]; icon_file_id: number | null; show_next: boolean }
/** 受け取りページに出す物。profile は何か設定している時だけ現れる */
export interface DLProfile { handle: string | null; bio: string | null; links: { url: string }[]; icon_url: string | null; next_stream?: { title: string; starts_at: Iso; ends_at: Iso } | null }
// ---- サイト管理（super_admin）・招待・公開一覧
export interface AdminUser { id: number; email: string; username: string | null; site_role: string; is_active: boolean; storage_quota_bytes: number | null; /** プランを含めた容量の上限 */ quota_bytes?: number | null; file_expiry_days: number | null; total_upload_bytes: number | null; created_at: Iso }
/** サイト管理の Discord の値: 値は返らず、入っているか（configured）と画面から入れた値か（saved）だけ */
export type DiscordSecretKey = 'discord_bot_token' | 'discord_client_id' | 'discord_client_secret'
/** Bot の常駐する本体の状態（Redis、止まっていれば null） */
export interface DiscordGateway { state: 'online' | 'connecting' | 'no_token' | 'bad_token' | 'bad_config' | 'bad_intents' | 'sharding_required'; user: string | null; guilds: number; at: number }
export type DiscordSecrets = Record<DiscordSecretKey, { configured: boolean; saved: boolean }> & { gateway?: DiscordGateway | null }
export interface AdminStats { users: { total: number; active: number; super_admins: number }; projects: { total: number } }
/** 利用状況（#379）。期間は日本時間の日付。ratio は容量の上限に対する使用の割合ごとの人数（上限なしの人は unlimited） */
export interface AdminUsage {
  from: string; to: string
  draws: { draws: number; rolls: number }
  storage: { used_bytes: number; users: number; unlimited: number; over_free: number; free_quota_bytes: number; ratio: { under_50: number; under_80: number; upto_100: number; over_100: number } }
  plan: { views: number; checkout_started: number; checkout_completed: number }
}
/** ログインなしの預かり分（#417）。後始末の前のリンクだけ。expired は期限切れか停止した物 */
export interface AdminGuestLink { id: number; created_at: Iso; bytes: number; expires_at: Iso; expired: boolean }
/** count・total_bytes は全体、items は新しい順の 1 ページ */
export interface AdminGuestLinks { count: number; total_bytes: number; page: number; page_size: number; items: AdminGuestLink[] }
export interface Invitation { id: number; token: string; site_role: string; invite_email: string | null; created_by_email: string; expires_at: Iso; used_at: Iso | null; used_by_email: string | null; created_at: Iso; is_used: boolean; is_expired: boolean }
export interface PublicProject { id: number; name: string; description: string | null; target_count: number; gacha_set_count: number; created_at: Iso; is_public?: boolean }
// 公開イベントのページ（D8、ログイン不要）
export interface PublicPage { id: number; name: string; description: string | null; streamer_name: string | null
  sets: { id: number; name: string; description: string | null; status: GachaSet['status']; draw_mode: DrawMode; roll_count: number }[] }
export interface PublicRoll { id: number; target_name: string | null; gacha_set_name: string; prize_name: string | null; is_lose: boolean; is_pity: boolean; tag: { name: string; color: string } | null; rolled_at: Iso }
export interface PublicHistory { items: PublicRoll[]; total: number; page: number; page_size: number; pages: number }
export interface InviteValidate { valid: boolean; site_role: string; expires_at: Iso; invite_email: string | null; has_email: boolean; message: string | null }

// ---- イベント（GET /api/projects/user/my-projects の 1 行、ProjectResponse）
export interface Project {
  id: number; name: string; description: string | null; status: string; created_at: Iso; is_public?: boolean; allow_search?: boolean
  target_count: number; file_count: number; gacha_set_count: number
  /** 自分の一覧で先に出す（#352） */ pinned?: boolean
  /** 持ち主がダッシュボード・ガチャ・抽選を使った時刻、null はまだ（#352） */ last_used_at?: Iso | null
}
/** 自分の一覧の絞り込み（#352）。sort を付けるとピン留めが先 */
export interface MyProjectQuery { q?: string; status?: 'active' | 'archived' | 'all'; sort?: 'used' | 'created' | 'name'; page?: number; page_size?: number }
export interface MyProjectPage { projects: Project[]; total: number; status_counts: { active: number; archived: number } }

// ---- 景品のファイル（FileResponse）。file_type 'text' はテキスト／リンクの景品（容量に数えない）
/** イベントの書き出しファイル（format gacha3-project）。中身はサーバーが決める */
export interface ProjectDoc { format: 'gacha3-project'; version: number; project: { name: string }; gachas: unknown[]; participants?: unknown[]; records?: { rolls: unknown[] } }
export interface FileItem {
  id: number; project_id: number | null; owner_id?: number | null; filename: string; original_name: string; file_size: number; mime_type: string | null
  uploaded_by: number; file_type: 'file' | 'text'; text_content: string | null; stock_quantity: number | null
  /** 景品の種類。上げた時に縦横比から推定、null は未設定 */ item_kind?: ItemKind | null
  /** 1 個あたりの発注原価（円）、null は入れていない（B-6） */ cost_yen?: number | null; created_at: Iso
}
export interface FileListSummary { total_files: number; uploaded_file_count: number; text_entry_count: number; total_bytes: number; unlimited_stock_count: number; out_of_stock_count: number }
export interface FileList { items: FileItem[]; total: number; page: number; page_size: number; pages: number; summary: FileListSummary }
export interface FileQuery { search?: string; file_type?: 'file' | 'text'; media?: 'image' | 'video' | 'audio'; stock_status?: 'all' | 'unlimited' | 'finite' | 'out_of_stock'; sort_by?: 'created_at' | 'original_name' | 'file_size' | 'stock_quantity'; sort_order?: 'asc' | 'desc'; page?: number; page_size?: number }

// ---- レアリティ（PrizeTagResponse）。sort_order は大きいほど上（既定 N=0…LR=5）
/** レアリティ。gacha_set_id はそれを持つガチャ（ガチャごと、2026-11-27）。空はガチャに分ける前の残り */
export interface PrizeTag { id: number; project_id: number; gacha_set_id?: number | null; name: string; color: string | null; probability: number | null; sort_order: number; created_at: Iso }

// ---- ガチャ（GachaSetResponse ＋ 仕様 3 章の pt 設定と 3.1 の天井）
export type ServerPityReward = { kind: 'tag_at_least'; tag_id: number } | { kind: 'prize'; prize_id: number } | { kind: 'choice' }
export interface ServerPityRule { type: 'per_draw' | 'every_n' | 'total_count' | 'total_pt'; n: number; quantity: number; reward: ServerPityReward; include_haipos?: boolean }
/** 回す画面用: そのリスナーのこのガチャの全履歴から（#122） */
export interface GachaProgress { target_id: number | null; rolls: number; pt_spent: number; owned_prize_ids: number[]; remaining: number | null }
export interface GachaPrize {
  id: number; gacha_set_id: number; name: string; description: string | null; weight: number; is_lose: boolean; lose_message: string | null
  file_id: number | null; tag_id: number | null; created_at: Iso; calculated_probability: number | null
  /** 同じ等級の中で出やすくする（#381） */ is_pickup?: boolean
  /** コンプで渡す（#382）。無ければ渡す */ comp_eligible?: boolean
  /** 仮置き（ファイル未設定）。受け取りページでは名前と「準備中」 */ is_pending?: boolean
}
/** 景品をメンバーごとに差し替えるファイル（#383） */
export interface PrizeOverride { id: number; target_id: number; target_name: string; file_id: number; file_name: string; file_type: 'file' | 'text' }
export interface GachaSet {
  id: number; project_id: number; name: string; description: string | null; draw_mode: DrawMode; probability_mode: ProbabilityMode
  status: 'draft' | 'active' | 'distributed'; source_set_id: number | null; pity_enabled: boolean; pity_count: number | null
  created_at: Iso; prizes: GachaPrize[]; roll_count: number; /** メンバーごとの被り（当たり − 景品の種類）の合計 */ duplicate_count: number; has_rolls: boolean; can_edit: boolean
  // 仕様 3 章（#7・#8）・3.1（#18〜#23）
  pt_per_roll: number | null; bundles: Bundle[]; comp_pt: number | null; haipos_free_rolls: number | null; pity_rules: ServerPityRule[]
  pity_counts_free: boolean // 天井の累計に配ポスの無料分を含める（既定は含めない）
  show_rates: boolean // 受け取りページに排出率を出す（#109）
  pickup_rate: number // ピックアップの倍率（百分率、150・200・300・500、#381）
  discord_new_only: boolean // Discord の個人チャンネルには新しく取った景品だけ送る（#385）
  sort_order: number; last_rolled_at: Iso | null // 配信者が決めた並び（#356）と最後に回した時
}
/** 一覧の軽量版（GET /api/projects/{pid}/gacha-sets?view=summary） */
export interface GachaSetSummary {
  id: number; project_id: number; name: string; status: GachaSet['status']; draw_mode: DrawMode
  pt_per_roll: number | null; sort_order: number; created_at: Iso; roll_count: number; last_rolled_at: Iso | null
  prize_count: number; win_prize_count: number
}
/** コピー元のガチャ一覧（GET /api/projects/{pid}/gacha-sets/copy-sources） */
export interface CopySource {
  id: number; name: string; project_id: number; project_name: string; draw_mode: DrawMode; prize_count: number
}
/** 取り込める既存のガチャ（#356）。単体のガチャは move（記録ごと移す）、ほかのイベントのガチャは copy */
export interface ImportSource {
  gacha_set_id: number; name: string; status: GachaSet['status']; mode: 'move' | 'copy'; project_id: number; project_name: string | null
  last_rolled_at: Iso | null; roll_count: number; tag_names: string[]; new_tag_names: string[]
}
export type GachaSetPatch = Partial<Pick<GachaSet, 'name' | 'description' | 'draw_mode' | 'probability_mode' | 'pity_enabled' | 'pity_count' | 'pity_counts_free' | 'pt_per_roll' | 'bundles' | 'comp_pt' | 'haipos_free_rolls' | 'pity_rules' | 'show_rates' | 'pickup_rate' | 'discord_new_only'>>
export type PrizeCreate = { name?: string; weight: number; is_lose?: boolean; lose_message?: string | null; file_id?: number | null; tag_id?: number | null; description?: string | null
  /** ファイル無しの仮置きのまま作る（名前だけのテキストを作らない）。受け取りページでは名前と「準備中」 */ placeholder?: boolean }
export type PrizePatch = Partial<PrizeCreate> & { is_pickup?: boolean; comp_eligible?: boolean }

// ---- 回す（仕様 3 章の本文。count・pt・haipos・comp）
// target_id が null は試しでまだいない人（name で引く、D16）。本当に引くときは必ず ID
export type RollBody = { target_id: number | null; name?: string; use_balance?: boolean } & ({ count: number; haipos?: boolean } | { pt: number; haipos?: boolean } | { haipos: true } | { comp: true })
export interface RollResult { roll_number: number; prize_id: number | null; prize_name: string; is_lose: boolean; file_id: number | null; lose_message: string | null; is_pity: boolean; pity_rule_index: number | null; tag: { id: number; name: string; color: string | null } | null }
export interface RollItem { prize_id: number | null; prize_name: string; is_lose: boolean; file_id: number | null; lose_message: string | null; tag: RollResult['tag']; count: number; pity_count: number }
export interface PityGrant { id: number; gacha_set_id: number; target_id: number; status: string; created_at: Iso | null }
export interface RollResponse {
  target_id: number; target_name: string; gacha_set_id: number; gacha_set_name: string; draw_mode: DrawMode
  total_rolls: number; remaining_rolls: number | null; exhausted: boolean; items: RollItem[]; stock_out_prize_names: string[]
  draw_id: number | null; pt_spent: number; pt_leftover: number | null; paid_rolls: number; haipos_rolls: number; dl_url: string | null
  share_url?: string | null // 人に渡す短いリンク /s/…
  balance_used?: number; balance_short?: number // 残高から消費した pt と足りなかった分（A-3）
}

// ---- リスナー（TargetResponse ＋ 仕様 #17・#27）
export interface Target {
  id: number; project_id: number; name: string; dl_token: string; dl_url: string | null; share_url?: string | null; is_archived: boolean
  archived_at: Iso | null; archived_name: string | null; created_at: Iso; updated_at: Iso | null
  prize_count: number; file_count: number; total_pt_spent: number; receive_last_opened_at: Iso | null
  discord_channel_id?: string | null // Bot の送り先（人に付く、D3）
  listener_id?: number | null // 「人」（D1）
  stock_prize_count?: number // 在庫を数える景品（リアグ）の当たりの個数（#276、一覧だけ）
}
/** 配信者全体のリスナー（人、D1）。project_ids は参加しているイベント */
/** ダッシュボードの数（設計案 6 章） */
export interface Dashboard { sets: Record<string, number>; listeners: number; unopened: number; files: number; file_bytes: number; out_of_stock: number; rolls_total: number; rolls_today: number; pt_total: number; cost: DashboardCost | null }
/** 発注原価と利益（B-6）。原価を 1 つも入れていなければ Dashboard.cost は null、率が空なら sales 以下が null */
export interface DashboardCost { cost_yen: number; pt_yen_rate: number | null; sales_yen: number | null; profit_yen: number | null; margin: number | null }
export interface Person { id: number; name: string; is_archived: boolean; discord_channel_id: string | null; project_ids: number[]; total_pt_spent: number; pt_balance: number }
export interface Participation { target_id: number; project_id: number; project_name: string; is_archived: boolean; dl_url: string | null; share_url?: string | null; prize_count: number; total_pt_spent: number; created_at: Iso }
/** 人の詳細（D1）。dl_url は人ごとの受け取りリンク（D2、全部のイベント分）。アーカイブ中は null（リンクは止まる） */
export interface PersonDetail { id: number; name: string; is_archived: boolean; discord_channel_id: string | null; dl_url: string | null; share_url?: string | null; total_pt_spent: number; pt_balance: number; participations: Participation[] }
/** メンバーに登録した pt（引いた分とは別、2026-11-22） */
/** draw_id は回したときの自動の消費。voided はその回を取り消した印（残高に数えない） */
export interface PtEntry { id: number; occurred_at: string; pt: number; memo: string | null; draw_id?: number | null; voided?: boolean }
/** 登録した結果。消費は残高を 0 にする所まで: short は足りなかった分、id が null は記録しなかった（残高 0） */
export interface PtSaved { id: number | null; pt: number; short: number }
export interface PtBulkResult { added: { listener_id: number; name: string; pt: number }[]; short: { listener_id: number; name: string; short: number }[]; errors: { line: number; text: string; reason: string }[] }
export interface PtEntryBody { occurred_at: string; pt: number; memo: string | null }
// ---- Discord の Bot（#113〜#116）
/** つないだサーバー（配信者ごとに複数、2026-11-22） */
export interface DiscordGuild { id: string; name: string | null; category_ids: string[]; visible_category_ids?: string[] | null; can_create: boolean
  /** 有効化しているか・今送り先になっているか（2026-11-24 有料化、無い時は両方 true 扱い） */ enabled?: boolean; active?: boolean }
/** guild・can_create は最初のサーバー（前の画面のため） */
export interface DiscordState { enabled: boolean; guild: { id: string; name: string | null } | null; invite_url: string | null; can_create: boolean
  guilds?: DiscordGuild[]; bot?: { online: boolean; user: string | null } | null; send_link?: boolean
  /** 有効にできるサーバーの数（null = 枠なし）・選び直しが要るか（2026-11-24 有料化） */ slots?: number | null; reselect?: boolean }
/** Discord のページの送り先の一覧の 1 行 */
export interface DiscordMember { id: number; name: string; channel_id: string | null; channel_name: string | null; guild_id: string | null; guild_name: string | null
  last_sent_at: string | null; last_error: string | null }
/** Discord のページのイベントの 1 行: 引いた結果を送るサーバー（null = 送らない、2026-11-23 案 A） */
export interface DiscordProjectGuild { id: number; name: string; guild_id: string | null }
export interface DiscordChannel { id: string; name: string; parent_id: string | null; category: string | null }
export interface DiscordChannels { guild: { id: string; name: string | null }; missing_permissions: string[] | null; channels: DiscordChannel[]; categories: { id: string; name: string; count: number }[]
  total: number; limit: number; per_category: number; category_ids: string[]; categories_full: boolean
  /** チャンネルを選ぶときに表示するカテゴリ。null = 全部、'none' = カテゴリなし */ visible_category_ids?: string[] | null }
/** イベントの結果を流すチャンネル（A-2）。channel_id が null = 流さない */
export interface DiscordFeed { channel_id: string | null; guild_id: string | null; last_error: string | null }
/** ウォッチパーティー（C-9）。code は止めても残り、次に始めた時に使い回す */
export interface WatchState { on: boolean; code: string | null }
/** 見る人へ届く 1 回の引き（景品ごとのまとめ。受け取りリンクは含めない） */
export interface WatchDraw { id: number; member: string; gacha: string; rolls: number; items: (Pick<RollItem, 'prize_id' | 'prize_name' | 'is_lose' | 'count' | 'pity_count'> & { tag: { id: number; name: string; color: string | null; sort_order: number } | null })[] }
/** リスナーを作るときの送り先。null = なし */
export type DiscordForTarget = { channel_id: string; guild_id?: string } | { create: true; guild_id?: string }

// ---- 履歴（GET /api/projects/{pid}/gacha-history の 1 行。is_pity は仕様 3.1）
export interface HistoryItem {
  /** 古い記録は数、1 回の引きを 1 行で持つ新しい記録は "d<引きの id>-<順番>"（2026-11-22） */
  id: number | string; draw_id?: number | null; target_id: number
  /** 履歴から直す（A-1）の単位: d<引き> か r<古い 1 行>。voided は取り消した回（include_voided の時だけ出る） */
  draw_ref?: string; voided?: boolean; target_name: string | null; gacha_set_id: number; gacha_set_name: string | null
  prize_id: number | null; prize_name: string | null; is_lose: boolean; is_pity: boolean; file_id: number | null; roll_number: number; rolled_at: Iso
  target_archived?: boolean // アーカイブした人（名前は元の名前、#131）
  /** 新しい形の引きだけ: その回の pt・連数・残高から消費した pt（A-3） */
  draw_pt?: number; draw_rolls?: number; balance_used?: number
}
export interface HistoryPage { items: HistoryItem[]; total: number; page: number; page_size: number; pages: number }
/** 1 回の引き 1 行（GET /api/projects/{pid}/gacha-history/draws、#274）。rolls・items は絞り込んだ後の数。
 *  key は d<引き> か、引きの無い古い行の束の r<最初の行>。draw_ref は直す単位（古い行が複数の束は null、1 連ずつの中で直す） */
export interface DrawRowItem { prize_id: number | null; prize_name: string | null; is_lose: boolean; tag: { id: number; name: string; color: string | null; sort_order: number } | null; count: number; pity_count: number }
export interface DrawRow {
  key: string; draw_ref: string | null; at: Iso; target_id: number; target_name: string | null; target_archived?: boolean
  gacha_set_id: number; gacha_set_name: string | null; rolls: number; draw_rolls: number | null; pt: number; balance_used: number; voided: boolean; items: DrawRowItem[]
}
export interface DrawPage { items: DrawRow[]; total: number; page: number; page_size: number; pages: number }
/** 履歴から直す（A-1）: 1 回の引きの中身と操作の記録 */
export interface DrawDetail {
  ref: string; gacha_set_id: number; gacha_set_name: string; draw_mode: string; target_id: number; target_name: string | null
  at: Iso | null; kind: string | null; voided: boolean; rolls: number; pt_spent: number
  items: { prize_id: number; prize_name: string | null; is_lose: boolean; tag: { name: string; color: string | null; sort_order: number } | null; count: number; pity_count: number }[]
  prizes: { id: number; name: string; is_lose: boolean }[]
  logs: { action: 'void' | 'restore' | 'adjust' | 'transfer' | 'convert' | 'resend'; detail: Record<string, unknown> | null; by: string | null; at: Iso | null }[]
  can_resend: boolean
}
export interface HistoryQuery { include_voided?: boolean; draw_key?: string; target_id?: number; gacha_set_id?: number; target_name?: string; gacha_set_ids?: string; tag_ids?: string; q?: string; draw_mode?: string; date_from?: string; date_to?: string; exclude_lose?: boolean; page?: number; page_size?: number }
/** 全部のイベントの履歴（GET /api/gacha-history/draws）。アーカイブしていない自分のイベントだけ。行にイベントが付き、絞り込んだ後の合計も返る */
export interface GlobalDrawRow extends DrawRow { project_id: number | null; project_name: string | null }
export interface DrawSummary { draw_count: number; roll_count: number; pt_total: number }
export interface GlobalDrawPage { items: GlobalDrawRow[]; total: number; page: number; page_size: number; pages: number; summary: DrawSummary }
/** state は include_voided より優先（live=取り消し以外、voided=取り消しだけ、all=全部） */
export interface GlobalHistoryQuery extends Omit<HistoryQuery, 'draw_key'> { project_id?: number; listener_id?: number; state?: 'all' | 'live' | 'voided' }

// ---- 受け取り（GET /api/dl/{token} の TargetDLPageResponse、GET /api/download/{token}/info・gacha-history）
export interface DLFile { id: number; original_name: string; file_size: number; mime_type: string | null; item_kind?: ItemKind | null; won_at: Iso | null; gacha_set_name: string | null; gacha_set_id: number | null; tag_id: number | null; tag_name: string | null; is_common: boolean; added_at: Iso | null }
export interface DLText { id: number; original_name: string; text_content: string; won_at: Iso | null; gacha_set_name: string | null; gacha_set_id: number | null; tag_id: number | null; tag_name: string | null; is_common: boolean; added_at: Iso | null }
export interface DLRate { gacha_set_id: number; tags: { name: string; color: string | null; percent: number }[]; prizes: { name: string; tag_name: string | null; tag_color: string | null; is_lose: boolean; is_pickup?: boolean; percent: number }[] }
/** 仮置きの景品（ファイル未設定）。名前と「準備中」だけを出す */
export interface DLPending { id: number; original_name: string; won_at: Iso | null; gacha_set_name: string | null; gacha_set_id: number | null; tag_id: number | null; tag_name: string | null }
export interface DLPage { target_name: string; is_archived: boolean; files: DLFile[]; text_entries: DLText[]; pending_entries?: DLPending[]; common_files: DLFile[]; common_text_entries: DLText[]; total_files: number; total_size: number; rates?: DLRate[] }
/** 仕様 4 章: info に project_name・streamer_name を足す。 */
export interface DownloadInfo { target_name: string; is_archived: boolean; message?: string; project_name: string | null; streamer_name: string | null; file_count?: number
  /** 広告を出すか（配信者のプランで決まる、無ければ出す）・デザイン（2026-11-24 有料化） */ ads?: boolean; theme?: import('../domain/theme.ts').PageTheme
  /** 配信者欄（#390）。何も設定していなければ無い */ profile?: DLProfile
  /** ログインなしで出した受け取りリンクの期限（#389）。期限の無いリンクには無い */ expires_at?: Iso }
export interface DLHistorySet { gacha_set_id: number; gacha_set_name: string; total_rolls: number; wins: number; loses: number; pity_count: number; /** 当たりの景品の種類の数 */ distinct_prizes: number; /** 被り（当たり − 景品の種類） */ duplicates: number; rolls: { roll_number: number; prize_name: string; is_lose: boolean; is_pity: boolean; rolled_at: Iso }[]; next_offset?: number | null }
/** 等級の色はタグ名から（受け取りの応答は tag_name だけ）。 */
export interface DLTagColor { [tag_name: string]: string }

// ---- 自分の景品（仕様 4 章 #28〜#30）
export interface MyLink { id: number; project_name: string; streamer_name: string | null; target_name: string; file_count: number | null; dl_url: string | null; status: 'ok' | 'rotated' | 'archived'
  /** 登録した時のトークン。端末の記録と重ならないようにする（#388）。人ごとのリンク（/dl/all）の行には無い */ token?: string
  /** アカウントに登録していない、この端末で開いたリンクの記録（#388）。外すときは端末から消す */ device?: import('../domain/deviceLinks.ts').DeviceLink }

// ---- 配信予定（#391）。時刻と日付は予定の timezone。weekdays は月=0〜日=6
export type ScheduleKind = 'once' | 'weekly'
export interface ScheduleIn {
  title: string; kind: ScheduleKind; date: string | null; weekdays: number[]; starts_on: string | null; ends_on: string | null
  /** 'HH:MM'。終了が開始以下なら翌日に終わる */ start_time: string; end_time: string
  is_public: boolean
  /** 省くとサーバーの既定 Asia/Tokyo */ timezone?: string
  /** 更新で省くと今の値のまま */ skip_dates?: string[]
}
export interface Schedule extends Required<ScheduleIn> { id: number; created_at: Iso; updated_at: Iso | null }
/** 展開した 1 回。date は開始の現地の日付、starts_at・ends_at は時差つき */
export interface Occurrence { schedule_id: number; title: string; kind: ScheduleKind; date: string; starts_at: Iso; ends_at: Iso; is_public: boolean; skipped: boolean }

export interface Api {
  // アカウント
  /** GET /api/auth/registration（#6） */ registration(): Promise<{ open: boolean }>
  /** POST /api/auth/register（#3〜#5） */ register(body: { email: string; password: string; username?: string; agree_terms?: boolean }): Promise<AuthUser>
  /** POST /api/auth/login */ login(body: { email: string; password: string }): Promise<AuthUser>
  /** POST /api/auth/logout */ logout(): Promise<void>
  /** GET /api/auth/me */ me(): Promise<AuthUser | null>
  /** GET /api/me/profile（#390） */ profile(): Promise<Profile>
  /** PUT /api/me/profile（丸ごと置き換え、#390） */ saveProfile(body: Profile): Promise<Profile>
  /** POST /api/auth/forgot-password */ forgotPassword(body: { email: string }): Promise<{ message: string }>
  /** POST /api/auth/reset-password */ resetPassword(body: { email: string; code: string; new_password: string }): Promise<AuthUser>
  /** GET /api/auth/invite/validate?token= */ inviteValidate(token: string): Promise<InviteValidate>
  /** POST /api/auth/invite/register */ inviteRegister(body: { token: string; password: string; email?: string; username?: string; agree_terms?: boolean }): Promise<AuthUser>

  // イベント
  /** GET /api/projects/user/my-projects → {projects} */ myProjects(): Promise<Project[]>
  /** GET /api/projects/user/my-projects?q&status&sort&page&page_size（#352） */ myProjectsPage(q: MyProjectQuery): Promise<MyProjectPage>
  /** POST /api/projects/{pid}/archive */ archiveProject(pid: number): Promise<void>
  /** POST /api/projects/{pid}/unarchive（#352） */ unarchiveProject(pid: number): Promise<void>
  /** POST /api/projects */ createProject(body: { name: string; description?: string }): Promise<Project>
  /** GET /api/projects/{pid} */ getProject(pid: number): Promise<Project>
  /** PATCH /api/projects/{pid} */ updateProject(pid: number, body: { name?: string; description?: string | null; is_public?: boolean; allow_search?: boolean; pinned?: boolean }): Promise<Project>
  /** DELETE /api/projects/{pid} */ deleteProject(pid: number): Promise<void>
  /** GET /api/projects/{pid}/export（既定はひな形だけ） */ exportProject(pid: number, opt?: { participants?: boolean; records?: boolean }): Promise<ProjectDoc>
  /** POST /api/projects/import（新しいイベントとして） */ importProject(doc: ProjectDoc, opt?: { participants?: boolean; records?: boolean }): Promise<{ project_id: number; gachas: number; participants: number; rolls: number }>
  /** GET /api/projects（公開・検索） */ publicProjects(search?: string): Promise<PublicProject[]>
  /** GET /api/public/projects/{pid} */ publicPage(pid: number): Promise<PublicPage>
  /** GET /api/public/projects/{pid}/history */ publicHistory(pid: number, q?: { gacha_set_id?: number; page?: number; page_size?: number }): Promise<PublicHistory>
  /** POST /api/projects/import-local（#31・#32） */ importLocal(ws: Workspace): Promise<{ project_id: number; gacha_set_ids: Record<string, number>; target_ids: Record<string, number> }>

  // 景品のファイル
  // 景品ファイルは配信者の景品ライブラリ（2026-11-22）。pid が null なら /api/files、あればそのイベントから（上げた所の記録が残る）。どちらも同じライブラリを見る
  /** GET /api/files・/api/projects/{pid}/files */ listFiles(pid: number | null, q?: FileQuery): Promise<FileList>
  /** POST …/files/uploads（分割） */ uploadFile(pid: number | null, file: File, stock_quantity?: number | null, item_kind?: ItemKind | null): Promise<FileItem>
  /** POST …/files/text */ createTextFile(pid: number | null, body: { label: string; content: string; stock_quantity?: number | null }): Promise<FileItem>
  /** PATCH …/files/{fid} */ renameFile(pid: number | null, fid: number, original_name: string): Promise<FileItem>
  /** PATCH …/files/{fid}/stock */ updateFileStock(pid: number | null, fid: number, stock_quantity: number | null): Promise<FileItem>
  /** PATCH …/files/{fid}/cost */ updateFileCost(pid: number | null, fid: number, cost_yen: number | null): Promise<FileItem>
  /** PATCH /api/me/pt-yen-rate（1pt の円、配信者ごと） */ setPtYenRate(pt_yen_rate: number | null): Promise<{ pt_yen_rate: number | null }>
  /** PATCH …/files/{fid}/kind */ updateFileKind(pid: number | null, fid: number, item_kind: ItemKind | null): Promise<FileItem>
  /** DELETE …/files/{fid} */ deleteFile(pid: number | null, fid: number): Promise<void>
  /** GET /api/files/{fid}/content（自分のライブラリの中身。お品書きの画像に使う） */ fileContent(fid: number): Promise<Blob>

  // レアリティ
  /** GET /api/projects/{pid}/tags（sid でそのガチャの分だけ） */ listTags(pid: number, sid?: number): Promise<PrizeTag[]>
  /** POST /api/projects/{pid}/tags */ createTag(pid: number, body: { name: string; color?: string | null; probability?: number | null; sort_order: number; gacha_set_id?: number }): Promise<PrizeTag>
  /** PATCH /api/projects/{pid}/tags/{tid} */ updateTag(pid: number, tid: number, body: Partial<Pick<PrizeTag, 'name' | 'color' | 'probability' | 'sort_order'>>): Promise<PrizeTag>
  /** DELETE /api/projects/{pid}/tags/{tid} */ deleteTag(pid: number, tid: number): Promise<void>

  // ガチャ
  /** GET /api/projects/{pid}/gacha-sets */ listSets(pid: number): Promise<GachaSet[]>
  /** GET /api/projects/{pid}/gacha-sets?include_distributed=true&view=summary */ listSetSummaries(pid: number): Promise<GachaSetSummary[]>
  /** GET /api/projects/{pid}/gacha-sets/copy-sources */ listCopySources(pid: number): Promise<CopySource[]>
  /** GET /api/projects/{pid}/gacha-sets/{sid} */ getSet(pid: number, sid: number): Promise<GachaSet>
  /** POST /api/projects/{pid}/gacha-sets（tags を渡さなければ、いちばん新しいガチャのレアリティを写す） */ createSet(pid: number, body: { name: string; draw_mode?: DrawMode; tags?: { name: string; color?: string | null; sort_order: number }[] } & GachaSetPatch): Promise<GachaSet>
  /** PATCH /api/projects/{pid}/gacha-sets/{sid} */ updateSet(pid: number, sid: number, body: GachaSetPatch): Promise<GachaSet>
  /** POST /api/projects/{pid}/gacha-sets/{sid}/copy */ copySet(pid: number, sid: number, body?: { name?: string; draw_mode?: DrawMode }): Promise<GachaSet>
  /** PUT /api/projects/{pid}/gacha-sets/order — そのイベントの全ガチャをちょうど 1 回ずつ */ reorderSets(pid: number, ids: number[]): Promise<void>
  /** GET /api/projects/{pid}/gacha-sets/import-sources — 最近回した順 */ importSources(pid: number): Promise<ImportSource[]>
  /** POST /api/projects/{pid}/gacha-sets/import — 準備中・並びの最後に入る */ importSets(pid: number, items: { gacha_set_id: number; mode: ImportSource['mode'] }[]): Promise<{ items: { id: number; name: string }[]; added_tag_names: string[] }>
  /** DELETE /api/projects/{pid}/gacha-sets/{sid} */ deleteSet(pid: number, sid: number): Promise<void>
  /** POST /api/projects/{pid}/gacha-sets/{sid}/archive — 終える（回せなくなるだけ、D9） */ finishSet(pid: number, sid: number): Promise<void>
  /** POST /api/projects/{pid}/gacha-sets/{sid}/activate — 終えたのを戻す */ reopenSet(pid: number, sid: number): Promise<void>
  /** POST /api/projects/{pid}/gacha-sets/{sid}/to-weight — 固定確率を同じ確率の重みへ写す（D10） */ toWeight(pid: number, sid: number): Promise<GachaSet>
  /** POST /api/projects/{pid}/finish — 企画を終える（まだのガチャを全部） */ finishProject(pid: number): Promise<{ finished: number; gacha_set_ids: number[] }>
  /** POST /api/projects/{pid}/gacha-sets/{sid}/prizes */ addPrize(pid: number, sid: number, body: PrizeCreate): Promise<GachaPrize>
  /** PATCH /api/projects/{pid}/gacha-sets/{sid}/prizes/{prid} */ updatePrize(pid: number, sid: number, prid: number, body: PrizePatch): Promise<GachaPrize>
  /** DELETE /api/projects/{pid}/gacha-sets/{sid}/prizes/{prid} */ removePrize(pid: number, sid: number, prid: number): Promise<void>
  /** PUT /api/projects/{pid}/gacha-sets/{sid}/prizes/order — 景品の表示順（#275）。そのガチャの全景品をちょうど 1 回ずつ。抽選済みでも通る */ reorderPrizes(pid: number, sid: number, ids: number[]): Promise<GachaSet>
  /** POST /api/projects/{pid}/gacha-sets/{sid}/roll */ roll(pid: number, sid: number, body: RollBody): Promise<RollResponse>
  /** POST /api/projects/{pid}/gacha-sets/{sid}/test-roll（#16、何も書かない） */ testRoll(pid: number, sid: number, body: RollBody): Promise<RollResponse>

  // メンバーごとのファイル（#383）・メンバー分の保存（#387）
  /** GET /api/projects/{pid}/gacha-sets/{sid}/prizes/{prize_id}/overrides */
  listPrizeOverrides(pid: number, sid: number, prizeId: number): Promise<PrizeOverride[]>
  /** POST /api/projects/{pid}/gacha-sets/{sid}/prizes/{prize_id}/overrides */
  setPrizeOverride(pid: number, sid: number, prizeId: number, target_id: number, file_id: number): Promise<PrizeOverride>
  /** DELETE /api/projects/{pid}/gacha-sets/{sid}/prizes/{prize_id}/overrides/{override_id} */
  removePrizeOverride(pid: number, sid: number, prizeId: number, id: number): Promise<void>
  /** GET /api/projects/{pid}/targets/{tid}/prizes.zip?gacha_set_id= または ?draw= */
  memberZip(pid: number, tid: number, range?: { gacha_set_id?: number; draw?: string }): Promise<{ blob: Blob; filename: string }>

  // リスナー
  /** GET /api/projects/{pid}/targets?include_archived= */ listTargets(pid: number, include_archived?: boolean): Promise<Target[]>
  /** POST /api/projects/{pid}/targets（listenerId: 既にいる人をこのイベントに参加させる） */ createTarget(pid: number, name: string, discord?: DiscordForTarget | null, listenerId?: number): Promise<Target>
  /** GET /api/projects/{pid}/dashboard */ dashboard(pid: number): Promise<Dashboard>
  /** GET /api/listeners */ listPeople(includeArchived?: boolean): Promise<Person[]>
  /** POST /api/listeners（共通の名簿に足すだけ。どのイベントにも参加させない） */ createPerson(name: string, discord?: DiscordForTarget | null): Promise<Person>
  getPerson(id: number): Promise<PersonDetail>
  renamePerson(id: number, name: string): Promise<void>
  /** other を keep にまとめる（配信者が選んだときだけ） */ mergePeople(keep: number, other: number): Promise<void>
  archivePerson(id: number): Promise<void>
  restorePerson(id: number): Promise<void>
  /** POST /api/listeners/{lid}/rotate-token — 人ごとの受け取りリンクと短い別名を作り直す。前のリンクは使えなくなる */
  rotatePersonToken(id: number): Promise<{ id: number; dl_url: string | null; share_url: string | null }>
  /** GET /api/listeners/{lid}/pt-entries（新しい順） */ listPtEntries(lid: number): Promise<PtEntry[]>
  addPtEntry(lid: number, body: PtEntryBody): Promise<PtSaved>
  /** PUT /api/listeners/{lid}/pt-entries/{eid} */ editPtEntry(lid: number, eid: number, body: PtEntryBody): Promise<PtSaved>
  /** POST /api/listeners/pt-bulk（1 行「名前 pt」、A-3） */ ptBulk(body: { text: string; occurred_at: string; memo: string | null }): Promise<PtBulkResult>
  removePtEntry(lid: number, eid: number): Promise<void>
  /** GET /api/s/{code}（ログイン不要）: 短いリンクの行き先（/dl/… か /dl/all/…） */ resolveShort(code: string): Promise<string>
  /** GET /api/dl-all/{token}（ログイン不要） */ personLinks(token: string): Promise<{ name: string; streamer_name: string | null; links: MyLink[] }>
  // Discord の Bot（#113〜#116）。配信者に 1 つ（/api/discord…、2026-11-22）
  discordState(): Promise<DiscordState>
  discordLink(code: string, state: string): Promise<{ project_id: number | null; guild: { id: string; name: string } }>
  discordUnlink(): Promise<void>
  discordChannels(guildId?: string): Promise<DiscordChannels>
  saveDiscordSettings(body: { category_ids: string[]; guild_id?: string; visible_category_ids?: string[] | null }): Promise<void>
  /** DELETE /api/discord/guilds/{gid}: そのサーバーだけ外す */ discordUnlinkGuild(guildId: string): Promise<void>
  /** PUT /api/discord/preferences */ saveDiscordPrefs(body: { send_link: boolean }): Promise<void>
  /** GET /api/discord/members: そのサーバー（無ければ最初）での送り先 */ discordMembers(guildId?: string): Promise<DiscordMember[]>
  /** PUT /api/discord/members/{lid} */ setMemberChannel(lid: number, discord: DiscordForTarget | null, guildId?: string): Promise<void>
  /** POST /api/discord/members/{lid}/test */ testMember(lid: number, guildId?: string): Promise<{ ok: boolean; error: string | null }>
  /** GET /api/discord/projects */ discordProjects(): Promise<DiscordProjectGuild[]>
  /** GET /api/projects/{pid}/discord/guild */ projectDiscordGuild(pid: number): Promise<string | null>
  /** PUT /api/projects/{pid}/discord/guild: null = 送らない */ saveProjectDiscordGuild(pid: number, guildId: string | null): Promise<void>
  /** GET /api/discord/guild-members: つないだサーバーのメンバーの名前（回す画面の候補）。読めなければ error に理由 */ discordGuildMembers(): Promise<{ names: string[]; error: string | null }>
  /** GET /api/projects/{pid}/discord/message（結果の本文の 1 行目、null は既定の文面） */ discordMessage(pid: number): Promise<string | null>
  /** PUT /api/projects/{pid}/discord/message */ saveDiscordMessage(pid: number, template: string | null): Promise<string | null>
  /** GET /api/projects/{pid}/discord/feed */ discordFeed(pid: number): Promise<DiscordFeed>
  /** PUT /api/projects/{pid}/discord/feed: channel_id が null = 流さない */ saveDiscordFeed(pid: number, body: { channel_id: string | null; guild_id?: string }): Promise<DiscordFeed>
  /** GET /api/projects/{pid}/watch */ watchState(pid: number): Promise<WatchState>
  /** PUT /api/projects/{pid}/watch: 始める・止める・renew で作り直す */ saveWatch(pid: number, body: { on: boolean; renew?: boolean }): Promise<WatchState>
  /** GET /api/public/watch/{code}（ログイン不要）: 知らない URL は 404 */ publicWatch(code: string): Promise<{ on: boolean }>
  /** 既存のリスナーの送り先（参加者の行から）。null = 外す（チャンネルは消さない） */
  linkTargetChannel(pid: number, tid: number, discord: DiscordForTarget | null): Promise<{ discord_channel_id: string | null }>
  /** PATCH /api/projects/{pid}/targets/{tid} */ renameTarget(pid: number, tid: number, name: string): Promise<Target>
  /** DELETE /api/projects/{pid}/targets/{tid}（アーカイブ。リンクは無効になる） */ archiveTarget(pid: number, tid: number): Promise<void>
  /** POST /api/projects/{pid}/targets/{tid}/rotate-token */ rotateToken(pid: number, tid: number): Promise<Target>
  /** POST /api/projects/{pid}/targets/{tid}/common-files {file_id} */ addCommonFile(pid: number, tid: number, file_id: number): Promise<Target>
  /** DELETE /api/projects/{pid}/targets/{tid}/common-files {file_id} */ removeCommonFile(pid: number, tid: number, file_id: number): Promise<Target>

  // 履歴
  /** GET /api/projects/{pid}/gacha-history */ history(pid: number, q?: HistoryQuery): Promise<HistoryPage>
  /** GET /api/projects/{pid}/gacha-history/draws（1 回の引き 1 行、#274） */ historyDraws(pid: number, q?: HistoryQuery): Promise<DrawPage>
  /** GET /api/gacha-history/draws（全部のイベントの 1 回の引き 1 行、新しい順） */ allHistoryDraws(q?: GlobalHistoryQuery): Promise<GlobalDrawPage>
  /** GET /api/projects/{pid}/draws/{ref}（A-1） */ getDraw(pid: number, ref: string): Promise<DrawDetail>
  /** POST /api/projects/{pid}/draws/{ref}/{void|restore|adjust|transfer|convert}（A-1）。直した後の中身を返す */
  editDraw(pid: number, ref: string, action: 'void' | 'restore' | 'adjust' | 'transfer' | 'convert', body?: Record<string, unknown>): Promise<DrawDetail>
  /** POST /api/projects/{pid}/draws/{ref}/resend（A-1） */ resendDraw(pid: number, ref: string): Promise<{ ok: boolean }>
  /** GET /api/projects/{pid}/gacha-sets/{sid}/progress */ progress(pid: number, sid: number, tid: number | null): Promise<GachaProgress>

  // 受け取り（ログイン不要）
  /** GET /api/dl/{token} */ dlPage(token: string): Promise<DLPage>
  /** GET /api/download/{token}/info（仕様 #26・#27） */ downloadInfo(token: string): Promise<DownloadInfo>
  /** GET /api/download/{token}/gacha-history */ dlHistory(token: string): Promise<{ target_name: string; is_archived: boolean; sets: DLHistorySet[] }>
  /** GET /api/download/{token}/gacha-history/rolls（続き・タブで絞る、#167） */ dlHistoryRolls(token: string, gacha_set_id: number, kind: 'all' | 'win' | 'lose' | 'pity', offset: number): Promise<{ rolls: DLHistorySet['rolls']; next_offset: number | null }>
  /** GET /api/download/{token}?gacha_set_id= （ZIP） */ downloadZip(token: string, gacha_set_id?: number): Promise<{ blob: Blob; filename: string }>
  /** GET /api/download/{token}/file/{fid} */ downloadFile(token: string, fid: number): Promise<{ blob: Blob; filename: string }>
  /** 同じ道の URL。audio・video の src に使い、Range で少しずつ読む（#386） */ mediaUrl(token: string, fid: number): string
  /** 等級の色（受け取りの応答に無いので、本物は tag_name に色を足すか固定の表）。 */ tagColors(token: string): DLTagColor

  // 好きな物と交換（GET …/pity-grants?status=pending・POST …/pity-grants/{gid}/choose）
  pityGrants(pid: number, sid: number): Promise<PityGrant[]>
  choosePityGrant(pid: number, sid: number, gid: number, prize_id: number): Promise<void>


  // 招待（ログインした人。normal の招待だけ）
  /** GET /api/auth/invitations */ myInvitations(): Promise<Invitation[]>
  /** POST /api/auth/invitations */ createInvitation(body: { invite_email?: string | null; expires_in_days: number }): Promise<{ invite_url: string }>
  /** DELETE /api/auth/invitations/{id} */ deleteInvitation(id: number): Promise<void>

  /** POST /api/metrics/plan-view（/plan の表示を数える、204） */ planView(): Promise<void>

  // サイト管理（super_admin）
  /** GET /api/auth/admin/stats */ adminStats(): Promise<AdminStats>
  /** GET /api/auth/admin/stats/usage */ adminUsage(q: { from: string; to: string }): Promise<AdminUsage>
  /** GET /api/auth/admin/users */ adminUsers(): Promise<AdminUser[]>
  /** POST /api/auth/admin/users */ adminCreateUser(body: { email: string; password: string; username?: string }): Promise<AdminUser>
  /** PATCH .../users/{id}/role?site_role= */ adminSetRole(id: number, site_role: 'normal' | 'super_admin'): Promise<void>
  /** PATCH .../users/{id}/active?is_active= */ adminSetActive(id: number, is_active: boolean): Promise<void>
  /** PATCH .../users/{id}/storage */ adminSetStorage(id: number, body: { storage_quota_bytes: number | null; /** プランを含めた容量の上限 */ quota_bytes?: number | null; file_expiry_days: number | null }): Promise<void>
  /** PATCH .../users/{id}/password */ adminSetPassword(id: number, new_password: string): Promise<void>
  /** DELETE .../users/{id} */ adminDeleteUser(id: number): Promise<void>
  /** GET /api/auth/admin/invitations */ adminInvitations(): Promise<Invitation[]>
  /** POST /api/auth/admin/invitations */ adminCreateInvitation(body: { site_role: 'normal' | 'super_admin'; invite_email?: string | null; expires_in_days: number }): Promise<{ invite_url: string }>
  /** DELETE /api/auth/admin/invitations/{id} */ adminDeleteInvitation(id: number): Promise<void>
  /** GET /api/auth/admin/discord */ adminDiscord(): Promise<DiscordSecrets>
  /** PUT /api/auth/admin/discord: 空でない値は入れ替え、clear の鍵は消す */ adminSaveDiscord(body: Partial<Record<DiscordSecretKey, string>> & { clear?: DiscordSecretKey[] }): Promise<DiscordSecrets>
  /** GET /api/auth/admin/guest-links?page=: サイト管理者以外は 404 */ adminGuestLinks(q: { page: number }): Promise<AdminGuestLinks>
  /** POST /api/auth/admin/guest-links/{id}/disable: そのリンクだけ 410 にする */ adminStopGuestLink(id: number): Promise<AdminGuestLink>

  // 自分の景品（#28〜#30）
  /** POST /api/me/receive-links */ addMyLink(link: string): Promise<MyLink>
  /** GET /api/me/receive-links */ myLinks(): Promise<MyLink[]>
  /** DELETE /api/me/receive-links/{id} */ removeMyLink(id: number): Promise<void>

  // 配信予定（#391）。本人の物だけで、他人の id は 404
  /** GET /api/schedules */ listSchedules(): Promise<Schedule[]>
  /** POST /api/schedules */ createSchedule(body: ScheduleIn): Promise<Schedule>
  /** PUT /api/schedules/{id}（全部置き換え） */ updateSchedule(id: number, body: ScheduleIn): Promise<Schedule>
  /** DELETE /api/schedules/{id} */ deleteSchedule(id: number): Promise<void>
  /** GET /api/schedules/occurrences?start&end（時差つき、期間と重なる回） */ occurrences(start: string, end: string): Promise<Occurrence[]>
  /** POST /api/schedules/{id}/skips */ skipDate(id: number, date: string): Promise<Schedule>
  /** DELETE /api/schedules/{id}/skips/{date} */ unskipDate(id: number, date: string): Promise<Schedule>

  // ローカルモードの受け取りリンク（取り込み前の端末のガチャ）。本物はアカウントの roll の dl_url を使う。
  /** guest はログインしていない時（#389）。その時のリンクには期限 expires_at が付く */
  publishDraw(ws: Workspace, gachaId: string, listenerId: string, guest: boolean): Promise<{ dl_url: string; share_url?: string | null; token: string; expires_at: Iso | null }>
  /** POST /api/local-links/claim: この端末でログイン前に出したリンクを自分のアカウントへ移す。移した物が無ければ false */
  claimDevice(): Promise<boolean>
  openedAt(listenerId: string): string | null
}

export class ApiError extends Error {
  status: number
  /** サーバーが待つように言った秒数（503 の Retry-After）。無ければ undefined */
  retryAfter?: number
  constructor(status: number, message: string, retryAfter?: number | null) {
    super(message)
    this.status = status
    if (retryAfter != null) this.retryAfter = retryAfter
  }
}
