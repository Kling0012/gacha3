// User types
export interface User {
  id: number
  email: string
  username: string | null
  is_active: boolean
  site_role: 'normal' | 'super_admin'
  storage_quota_bytes: number | null
  file_expiry_days: number | null
  total_upload_bytes: number | null
  created_at: string
}

// Project types (simplified - owner-based)
export interface Project {
  id: number
  name: string
  description: string | null
  is_public: boolean
  has_password: boolean
  allow_search: boolean
  created_by: number
  status: 'active' | 'archived'
  created_at: string
  target_count?: number
  file_count?: number
  gacha_set_count?: number
  is_owner?: boolean
}

// Target types (new)
export interface Target {
  id: number
  project_id: number
  name: string
  dl_token: string
  dl_url: string | null
  is_archived: boolean
  archived_at: string | null
  archived_name: string | null
  created_at: string
  updated_at: string | null
  prize_count: number
  file_count: number
}

export interface TargetCreate {
  name: string
}

export interface TargetUpdate {
  name: string
}

export interface TargetDLFile {
  id: number
  original_name: string
  file_size: number
  mime_type: string | null
  won_at: string | null
  gacha_set_name: string | null
  gacha_set_id: number | null
  tag_id: number | null
  tag_name: string | null
  is_common: boolean
  added_at: string | null
}

export interface TargetDLTextEntry {
  id: number
  original_name: string  // label
  text_content: string
  won_at: string | null
  gacha_set_name: string | null
  gacha_set_id: number | null
  tag_id: number | null
  tag_name: string | null
  is_common: boolean
  added_at: string | null
}

export interface TargetDLPage {
  target_name: string
  is_archived: boolean
  files: TargetDLFile[]
  text_entries: TargetDLTextEntry[]
  common_files: TargetDLFile[]
  common_text_entries: TargetDLTextEntry[]
  total_files: number
  total_size: number
}

// Gacha history types
export interface GachaHistoryRoll {
  roll_number: number
  prize_name: string
  is_lose: boolean
  is_pity: boolean
  rolled_at: string | null
}

export interface GachaHistorySet {
  gacha_set_id: number
  gacha_set_name: string
  total_rolls: number
  wins: number
  loses: number
  pity_count: number
  rolls: GachaHistoryRoll[]
}

export interface GachaHistoryResponse {
  target_name: string
  is_archived: boolean
  sets: GachaHistorySet[]
}

// File types
export interface File {
  id: number
  project_id: number
  filename: string
  original_name: string
  file_path: string
  file_size: number
  mime_type: string | null
  uploaded_by: number
  file_type: 'file' | 'text'
  text_content: string | null
  stock_quantity: number | null
  created_at: string
}

export interface FileStockUpdate {
  stock_quantity: number | null
}

export interface FileListSummary {
  total_files: number
  uploaded_file_count: number
  text_entry_count: number
  total_bytes: number
  unlimited_stock_count: number
  out_of_stock_count: number
}

export interface FileListParams {
  search?: string
  file_type?: 'file' | 'text'
  stock_status?: 'all' | 'unlimited' | 'finite' | 'out_of_stock'
  sort_by?: 'created_at' | 'original_name' | 'file_size' | 'stock_quantity'
  sort_order?: 'asc' | 'desc'
  page?: number
  page_size?: number
}

// Gacha types

// Prize Tag types
export interface PrizeTag {
  id: number
  project_id: number
  name: string
  color: string
  sort_order: number
  probability: number | null  // 固定確率モード時のタグ全体の確率(%)
  created_at: string
}

export interface PrizeTagCreate {
  name: string
  color: string
  sort_order?: number
  probability?: number | null
}

export interface PrizeTagUpdate {
  name?: string
  color?: string
  sort_order?: number
  probability?: number | null
}

export interface GachaSet {
  id: number
  project_id: number
  name: string
  description: string | null
  draw_mode: 'exhaustible_set' | 'exhaustible_target' | 'exhaustible' | 'repeatable'
  probability_mode: 'weight' | 'fixed'
  source_set_id: number | null
  status: 'draft' | 'active' | 'distributed'
  distributed_at: string | null
  created_at: string
  pity_enabled: boolean
  pity_count: number | null
  prizes?: GachaPrize[]
  total_weight?: number
  roll_count?: number
  has_rolls?: boolean
  can_edit?: boolean
  probability_validation?: {
    is_valid: boolean
    errors: string[]
    warnings: string[]
    total_probability: number
  } | null
}

export interface GachaSetCreate {
  name: string
  description?: string
  draw_mode: 'exhaustible_set' | 'exhaustible_target' | 'repeatable'
  probability_mode?: 'weight' | 'fixed'
  pity_enabled?: boolean
  pity_count?: number | null
}

export interface GachaSetUpdate {
  name?: string
  description?: string
  draw_mode?: 'exhaustible_set' | 'exhaustible_target' | 'repeatable'
  probability_mode?: 'weight' | 'fixed'
  pity_enabled?: boolean
  pity_count?: number | null
}

export interface GachaPrize {
  id: number
  gacha_set_id: number
  file_id: number | null
  name: string
  description: string | null
  weight: number
  calculated_probability: number | null  // 計算された確率(%)
  is_lose: boolean
  lose_message: string | null
  tag_id: number | null
  tag: { id: number; name: string; color: string; probability: number | null } | null
  file?: File
  created_at: string
}

export interface GachaPrizeCreate {
  name?: string
  description?: string
  weight: number
  file_id?: number
  is_lose?: boolean
  lose_message?: string
  tag_id?: number | null
}

export interface GachaPrizeUpdate {
  tag_id?: number | null
}

// Gacha Roll types (target-based)
export interface GachaRollRequest {
  target_id: number
  count: number
}

export interface GachaRollResult {
  roll_number: number
  prize_id: number
  prize_name: string
  is_lose: boolean
  file_id: number | null
  lose_message: string | null
  is_pity: boolean
  is_new: boolean
  tag: { id: number; name: string; color: string } | null
  prize: {
    id: number
    name: string
    is_lose: boolean
    lose_message: string | null
  }
}

export interface GachaRollResponse {
  target_id: number
  target_name: string
  gacha_set_id: number
  gacha_set_name: string
  draw_mode: string
  total_rolls: number
  remaining_rolls: number | null
  exhausted: boolean
  is_pity: boolean
  stock_out_prize_names: string[]
  all_prizes_out_of_stock: boolean
  results: GachaRollResult[]
  summary: {
    total_rolls: number
    wins: number
    loses: number
    unique_files: number
    file_ids: number[]
  }
}

// Distribution types (simplified - target-based)
export interface Distribution {
  id: number
  project_id: number
  target_id: number
  file_ids: number[]
  is_downloaded: boolean
  downloaded_at: string | null
  created_at: string
  updated_at: string | null
}

// Auth types
export interface LoginRequest {
  email: string
  password: string
}

export interface RegisterRequest {
  email: string
  password: string
  username?: string
}

export interface AuthResponse {
  access_token: string
  token_type: string
  user: User
}

// API Response types
export interface ApiResponse<T> {
  data: T
  message?: string
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  pages: number
}

// Error types
export interface ApiError {
  detail: string
  status_code: number
}

// List Response types
export interface ProjectListResponse {
  items: Project[]
  total: number
  page: number
  page_size: number
  pages: number
}

export interface FileListResponse {
  items: File[]
  total: number
  page: number
  page_size: number
  pages: number
  summary: FileListSummary
}

export interface UploadEndpoint {
  base_url: string | null  // When null, upload same-origin
  token: string | null  // Short-lived token for the direct upload host
  expires_in?: number | null
}

export interface ChunkedUploadSession {
  upload_id: string
  chunk_size: number
  total_chunks: number
  received: number[]
}

export interface GachaSetListResponse {
  items: GachaSet[]
  total: number
}

export interface TargetListResponse {
  items: Target[]
  total: number
}

// Gacha History types (for public project viewing)
export interface GachaHistoryItem {
  id: number
  target_id: number
  target_name: string
  gacha_set_id: number
  gacha_set_name: string
  prize_id: number
  prize_name: string
  is_lose: boolean
  file_id: number | null
  roll_number: number
  rolled_at: string
}

export interface GachaHistoryResponse {
  items: GachaHistoryItem[]
  total: number
  page: number
  page_size: number
  pages: number
}

export interface GachaSetFilterItem {
  id: number
  name: string
  status: string
  roll_count: number
}

export interface TargetFilterItem {
  id: number
  name: string
}

// Admin gacha archive history types
export interface AdminGachaRollDetail {
  id: number
  target_name: string
  prize_name: string
  is_lose: boolean
  is_pity: boolean
  tag: { id: number; name: string; color: string } | null
  rolled_at: string | null
}

export interface AdminGachaHistorySet {
  id: number
  name: string
  description: string | null
  draw_mode: string
  status: string
  created_at: string | null
  distributed_at: string | null
  roll_count: number
  rolls: AdminGachaRollDetail[]
}

// Invitation types
export interface Invitation {
  id: number
  token: string
  site_role: string
  invite_email: string | null
  created_by_email: string
  expires_at: string
  used_at: string | null
  used_by_email: string | null
  created_at: string
  is_used: boolean
  is_expired: boolean
}

export interface InvitationCreate {
  invite_email?: string
  site_role?: string
  expires_in_days?: number
}

export interface UserInvitationCreate {
  invite_email?: string
  expires_in_days?: number
}

export interface CreateUserRequest {
  email: string
  password: string
  username?: string
}

export interface InvitationResponse {
  id: number
  token: string
  site_role: string
  invite_email: string | null
  created_by: number
  expires_at: string
  used_at: string | null
  used_by: number | null
  created_at: string
  invite_url: string
}

export interface InviteValidateResponse {
  valid: boolean
  site_role: string
  expires_at: string
  invite_email: string | null
  has_email: boolean
  message: string | null
}

export interface InviteRegisterRequest {
  token: string
  password: string
  email?: string
  username?: string
}

// Password Reset types
export interface ForgotPasswordRequest {
  email: string
}

export interface ResetPasswordRequest {
  email: string
  code: string
  new_password: string
}
