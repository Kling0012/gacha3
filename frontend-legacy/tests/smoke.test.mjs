import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'
import test from 'node:test'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const read = (path) => readFileSync(resolve(root, path), 'utf8')

test('Modal keeps the v-model:show close contract', () => {
  const source = read('src/components/common/Modal.vue')

  assert.match(source, /update:show/, 'Modal must emit update:show for v-model users')
  assert.match(source, /emit\('update:show', false\)/, 'Modal close paths must clear the show model')
  assert.match(source, /emit\('close'\)/, 'Modal must preserve the close event')
  assert.match(source, /function close\(\)/, 'Modal close behavior must be centralized')
})

test('ConfirmDialog supports both explicit cancel and v-model:show users', () => {
  const source = read('src/components/common/ConfirmDialog.vue')

  assert.match(source, /update:show/, 'ConfirmDialog must expose update:show when used with v-model:show')
  assert.match(source, /emit\('update:show', false\)/, 'Canceling must clear the show model')
  assert.match(source, /emit\('cancel'\)/, 'Canceling must still notify existing @cancel handlers')
})

test('Pagination preserves file-list paging API and item range math', () => {
  const source = read('src/components/common/Pagination.vue')
  const adminFiles = read('src/views/admin/AdminFilesView.vue')

  assert.match(source, /page-change/, 'Pagination must keep the page-change event used by AdminFilesView')
  assert.match(source, /update:page/, 'Pagination must also support v-model-style page updates')
  assert.match(source, /pageSize\?: number/, 'Pagination must accept pageSize')
  assert.match(source, /currentPage - 1\) \* props\.pageSize \+ 1/, 'Range start must use pageSize')
  assert.match(source, /currentPage \* props\.pageSize/, 'Range end must use pageSize')
  assert.match(adminFiles, /@page-change="goToPage"/, 'AdminFilesView should continue receiving page-change')
})

test('Badge preserves compact and dot variants used across admin views', () => {
  const source = read('src/components/common/Badge.vue')
  const adminFiles = read('src/views/admin/AdminFilesView.vue')

  assert.match(source, /size\?: 'sm' \| 'md'/, 'Badge must support size="sm"')
  assert.match(source, /dot\?: boolean/, 'Badge must support dot')
  assert.match(source, /v-if="dot"/, 'Badge must render the dot marker')
  assert.match(adminFiles, /<Badge[^>]+dot/, 'Smoke fixture should cover a dot consumer')
})

test('StatCard renders trend slot content used by file summary cards', () => {
  const source = read('src/components/common/StatCard.vue')
  const adminFiles = read('src/views/admin/AdminFilesView.vue')

  assert.match(source, /\$slots\.trend/, 'StatCard must detect the trend slot')
  assert.match(source, /<slot name="trend"/, 'StatCard must render trend slot content')
  assert.match(adminFiles, /<template #trend>/, 'Smoke fixture should cover a trend-slot consumer')
})

test('Auth boot uses a non-sensitive auth hint before calling /auth/me', () => {
  const router = read('src/router/index.ts')
  const authStore = read('src/stores/auth.ts')

  assert.match(authStore, /const AUTH_HINT_COOKIE_NAME = 'auth_hint'/, 'Auth store should look for the non-sensitive auth hint cookie')
  assert.match(authStore, /function hasAuthHint\(\)/, 'Auth store should expose auth hint detection')
  assert.match(router, /const shouldInitializeAuth = requiresAuth \|\| requiresProjectOwner \|\| requiresSuperAdmin \|\| authStore\.hasAuthHint\(\)/, 'Router should only initialize auth when needed or hinted')
  assert.match(router, /Public pages without an auth hint do not need to block on \/auth\/me\./, 'Router should document the public-page fast path')
  assert.doesNotMatch(router, /if \(!authStore\.initialized\) \{\s*await authStore\.initialize\(\)\s*\}/, 'Router must not block every page on auth initialization')
})

test('Privacy policy is public and discloses Google Drive backup handling', () => {
  const router = read('src/router/index.ts')
  const login = read('src/views/auth/LoginView.vue')
  const privacy = read('src/views/PrivacyPolicyView.vue')

  assert.match(router, /path: '\/privacy'/, 'Privacy policy needs a stable public URL')
  assert.match(router, /name: 'privacy-policy'/, 'Privacy policy route name should remain stable')
  assert.doesNotMatch(
    router.match(/\{\s*path: '\/privacy'[\s\S]*?\n\s*\}/)?.[0] || '',
    /requiresAuth/,
    'Privacy policy must not require authentication'
  )
  assert.match(login, /to="\/privacy"/, 'Login page should expose the privacy policy')
  assert.match(privacy, /暗号化したデータベースバックアップ/, 'Policy must disclose backup data')
  assert.match(privacy, /アプリ自身が作成したファイルのみ/, 'Policy must disclose limited Drive access')
  assert.match(privacy, /第三者へ提供しません/, 'Policy must disclose third-party handling')
  assert.match(privacy, /アクセス権を取り消す/, 'Policy must explain revocation')
})

test('Login requests stop loading and report stalled connections', () => {
  const authStore = read('src/stores/auth.ts')

  assert.match(authStore, /const LOGIN_REQUEST_TIMEOUT_MS = 10_000/, 'Login requests must have a bounded timeout')
  assert.match(authStore, /timeout: LOGIN_REQUEST_TIMEOUT_MS/, 'Login must apply the bounded timeout')
  assert.match(authStore, /ECONNABORTED/, 'Login must report Axios timeout errors')
  assert.match(authStore, /ETIMEDOUT/, 'Login must report browser timeout errors')
  assert.match(authStore, /e\.request && !e\.response/, 'Login must report connection failures without a response')
  assert.match(authStore, /finally \{\s*loading\.value = false\s*\}/, 'Login must always clear its loading state')
})

test('Successful authentication does not block the next protected route', () => {
  const authStore = read('src/stores/auth.ts')
  const loginAction = authStore.match(/async function login[\s\S]*?(?=\n  async function register)/)?.[0] || ''
  const registerAction = authStore.match(/async function register[\s\S]*?(?=\n  async function fetchUser)/)?.[0] || ''

  assert.match(loginAction, /user\.value = userData\s+initialized\.value = true/, 'Login success must mark auth initialization complete')
  assert.match(registerAction, /user\.value = userData\s+initialized\.value = true/, 'Registration success must mark auth initialization complete')
})

test('AdminFiles filters use a bounded responsive layout', () => {
  const adminFiles = read('src/views/admin/AdminFilesView.vue')

  assert.match(adminFiles, /grid grid-cols-1 gap-3 md:grid-cols-2/, 'File filters should wrap before they overflow')
  assert.match(adminFiles, /xl:grid-cols-\[minmax\(0,2fr\)_repeat\(5,minmax\(0,1fr\)\)\]/, 'Desktop filter columns should be bounded by the card width')
  assert.match(adminFiles, /md:col-span-2 xl:col-span-1/, 'Search input should use full row space only on medium layouts')
  assert.doesNotMatch(adminFiles, /xl:flex-row xl:items-end/, 'File filters must not return to a fixed-width horizontal row')
})

test('User invitation management route and API contracts stay wired', () => {
  const router = read('src/router/index.ts')
  const header = read('src/components/common/AppHeader.vue')
  const authApi = read('src/api/auth.ts')
  const types = read('src/types/index.ts')
  const view = read('src/views/InvitationsView.vue')

  assert.match(router, /path: '\/invitations'/, 'Authenticated users need an invitations route')
  assert.match(router, /name: 'user-invitations'/, 'Invitation route name should remain stable')
  assert.match(header, /to="\/invitations"/, 'Header should expose the user invitation screen')
  assert.match(authApi, /post<InvitationResponse>\('\/auth\/invitations'/, 'User invite creation must use cookie-auth API')
  assert.match(authApi, /get<Invitation\[]>\('\/auth\/invitations'\)/, 'User invite list must use cookie-auth API')
  assert.match(authApi, /delete<\{ message: string \}>\(`\/auth\/invitations\//, 'User invite deletion must use cookie-auth API')
  assert.match(types, /export interface UserInvitationCreate/, 'User invite payload must not reuse admin role selection')
  assert.doesNotMatch(types.match(/export interface UserInvitationCreate \{[\s\S]*?\n\}/)?.[0] || '', /site_role/, 'User invite payload must not include site_role')
  assert.match(view, /authApi\.createInvitation/, 'Invitation view should create user invitations')
  assert.match(view, /navigator\.clipboard\.writeText/, 'Invitation view should expose URL copy')
})


test('Admin project name editing stays wired to the project update API', () => {
  const layout = read('src/views/admin/AdminLayout.vue')
  const dashboard = read('src/views/admin/AdminDashboardView.vue')

  assert.match(layout, /const isEditingProjectName = ref\(false\)/, 'Admin layout should expose project-name edit state')
  assert.match(layout, /projectsApi\.update\(projectId\.value, \{ name: trimmedName \}\)/, 'Project name saves must use the project update API')
  assert.match(layout, /project-name-updated/, 'Project name saves should notify child views')
  assert.match(dashboard, /window\.addEventListener\('project-name-updated', handleProjectNameUpdated\)/, 'Dashboard should refresh its subtitle after a rename')
  assert.match(dashboard, /window\.removeEventListener\('project-name-updated', handleProjectNameUpdated\)/, 'Dashboard should remove the rename listener')
})

test('Gacha prize creation can derive the prize name from the selected file', () => {
  const view = read('src/views/admin/AdminGachaView.vue')
  const types = read('src/types/index.ts')

  assert.match(types.match(/export interface GachaPrizeCreate \{[\s\S]*?\n\}/)?.[0] || '', /name\?: string/, 'Prize create payload should not require a separate name')
  assert.match(view, /const canAddPrize = computed/, 'Prize add form should centralize add eligibility')
  // 名前のみの非はずれ景品は受け取りページに表示されないため、非はずれはファイル必須
  assert.doesNotMatch(view, /newPrize\.value\.name\.trim\(\) \|\| newPrize\.value\.file_id/, 'Name-only normal prizes must not be submittable anymore')
  assert.match(view, /if \(newPrize\.value\.is_lose\) return true\r?\n\s+return Boolean\(newPrize\.value\.file_id\)/, 'Normal prizes must have a selected file; lose prizes stay name-only')
  assert.match(view, /name: normalizedName \|\| undefined/, 'Empty prize names should be omitted from the API payload')
  assert.match(view, /:disabled="isAddingPrize \|\| !canAddPrize"/, 'Add button should use the file-required eligibility rule')
})

test('Invitation forms drop the email input for URL-only invitations', () => {
  const userView = read('src/views/InvitationsView.vue')
  const adminView = read('src/views/SiteAdminUsersView.vue')
  const types = read('src/types/index.ts')

  // ユーザー招待フォームが invite_email を送信しない（URL-only）
  assert.doesNotMatch(userView, /\binviteEmail\b/, 'User invite form must not reference inviteEmail')
  // ユーザー招待一覧は作成者(=自分)を表示しない
  assert.doesNotMatch(userView, /created_by_email/, 'User invitation list must not show the creator (self) column')

  // admin 招待も site_role を維持しつつ invite_email 入力を廃止
  assert.match(adminView, /newInvite\.site_role/, 'Admin invite form must keep site_role selection')
  assert.doesNotMatch(adminView, /newInvite\.invite_email/, 'Admin invite form must not reference invite_email')
  const invitationCreate = types.match(/export interface InvitationCreate \{[\s\S]*?\n\}/)?.[0] || ''
  assert.match(invitationCreate, /invite_email\?: string/, 'Admin invite payload email must be optional')
})

test('Site admin invitations use cookie-auth admin endpoints', () => {
  const authApiSrc = read('src/api/auth.ts')
  const adminView = read('src/views/SiteAdminUsersView.vue')

  // authApi が super_admin 専用の cookie 認証エンドポイントを使う
  assert.match(authApiSrc, /post<InvitationResponse>\('\/auth\/admin\/invitations'/, 'Admin invite creation must use cookie-auth admin API')
  assert.match(authApiSrc, /get<Invitation\[\]>\('\/auth\/admin\/invitations'\)/, 'Admin invite list must use cookie-auth admin API')
  assert.match(authApiSrc, /\/auth\/admin\/invitations\/\$\{/, 'Admin invite deletion must use cookie-auth admin API')

  // SiteAdminUsersView が authApi 経由で呼ぶ（adminApi ではなく）
  assert.match(adminView, /authApi\.createAdminInvitation/, 'SiteAdminUsersView must create invitations via cookie-auth')
  assert.match(adminView, /authApi\.listAdminInvitations/, 'SiteAdminUsersView must list invitations via cookie-auth')
  assert.match(adminView, /authApi\.deleteAdminInvitation/, 'SiteAdminUsersView must delete invitations via cookie-auth')
})

test('TargetDLView TOC tracks active tab, filters, and scrollspy', () => {
  const view = read('src/views/TargetDLView.vue')

  // セクションID と scroll-margin-top（ジャンプ先が隠れない土台）
  assert.match(view, /id="text-entries"/, 'Text entries section must carry an anchor id')
  assert.match(view, /history-set-\$\{set\.gacha_set_id\}/, 'History sets must carry anchor ids')
  assert.match(view, /scroll-mt-2\b/, 'Section scroll margin is minimal (no fixed header)')

  // 目次はタブ別に出し分け（履歴タブでもリンクが死なない）
  assert.match(view, /<template v-if="activeTab === 'files'">/, 'TOC must branch by active tab (files)')
  assert.match(view, /href="#text-entries"/, 'TOC must link to the text entries section')
  assert.match(view, /#history-set-\$\{set\.gacha_set_id\}/, 'TOC must link to history sets')
  // 目次はフィルタ後のセットに追従（死んだリンクを出さない）
  assert.match(view, /v-for="gs in filteredGachaSets"/, 'TOC links must follow filteredGachaSets')
  // scrollspy と共有する単一真理源
  assert.match(view, /const sectionIds = computed/, 'TOC needs a sectionIds computed as single source of truth')

  // scrollspy + ジャンプ関数
  assert.match(view, /const activeSection = ref/, 'scrollspy needs activeSection state')
  assert.match(view, /function pickActive/, 'scrollspy must resolve the active section with a viewport-aware fallback')
  assert.match(view, /IntersectionObserver/, 'scrollspy must use IntersectionObserver')
  assert.match(view, /observer\?\.disconnect\(\)/, 'observer must disconnect on unmount')
  assert.match(view, /@click\.prevent="jumpTo\(/, 'TOC links must preventDefault and call jumpTo')
  assert.match(view, /\.focus\(\{ preventScroll: true \}\)/, 'jumpTo must move focus for keyboard/SR users')
  assert.match(view, /:aria-current="/, 'TOC links must expose aria-current for the active section')
})

test('Site admin user management uses cookie-auth endpoints without Basic credentials', () => {
  const authApiSrc = read('src/api/auth.ts')
  const view = read('src/views/SiteAdminUsersView.vue')

  // Basic認証クライアント（ビルド時埋め込み資格情報）は完全に排除する
  assert.doesNotMatch(view, /adminApi/, 'Site admin view must not use the removed Basic-auth adminApi client')
  let adminTsExists = true
  try { read('src/api/admin.ts') } catch { adminTsExists = false }
  assert.equal(adminTsExists, false, 'Basic-auth admin API client must stay deleted')

  // ユーザー管理はcookie認証API（/auth/admin/users）を使う
  assert.match(authApiSrc, /get<User\[\]>\('\/auth\/admin\/users'\)/, 'User listing must use the cookie-auth API')
  assert.match(authApiSrc, /post<User>\('\/auth\/admin\/users'/, 'User creation must use the cookie-auth API')
  assert.match(authApiSrc, /\/auth\/admin\/users\/\$\{userId\}\/role/, 'Role updates must use the cookie-auth API')
  assert.match(authApiSrc, /\/auth\/admin\/users\/\$\{userId\}\/active/, 'Activation toggles must use the cookie-auth API')
  assert.match(authApiSrc, /\/auth\/admin\/users\/\$\{userId\}\/storage/, 'Storage settings must use the cookie-auth API')
  assert.match(authApiSrc, /\/auth\/admin\/users\/\$\{userId\}\/password/, 'Password changes must use the cookie-auth API')
  assert.match(authApiSrc, /apiClient\.delete<\{ message: string \}>\(`\/auth\/admin\/users\/\$\{userId\}`\)/, 'User deletion must use the cookie-auth API')

  // 本番Nginxは旧Basic認証API(:8001)を参照しない（upstream解決失敗で起動しなくなる）
  const nginxConf = read('nginx.conf')
  assert.doesNotMatch(nginxConf, /admin-backend|:8001/, 'Nginx must not proxy to the retired Basic-auth admin API')
})

test('TargetDLView set totals count unique files across tag columns', () => {
  const view = read('src/views/TargetDLView.vue')

  // 同一ファイルを別タグで獲得しても、セット欄の合計は二重計上しない（zip実サイズと一致）
  assert.doesNotMatch(view, /gs\.totalSize \+= f\.file_size/, 'Set totals must not double-count files won under multiple tags')
  assert.match(view, /new Map\(gs\.files\.map\(\(f\) => \[f\.id, f\.file_size\]\)\)/, 'Set totals must aggregate per unique file id')
})
test('toasts auto-dismiss by type, pause on hover, and keep the close button', () => {
  const toast = read('src/composables/useToast.ts')
  assert.match(toast, /success: 4000/, 'success toasts must default to 4s')
  assert.match(toast, /info: 4000/, 'info toasts must default to 4s')
  assert.match(toast, /warning: 6000/, 'warning toasts must default to 6s')
  assert.match(toast, /error: 8000/, 'error toasts must default to 8s')
  assert.doesNotMatch(toast, /, 0\)/, 'helpers must not force sticky toasts')
  const container = read('src/components/common/ToastContainer.vue')
  assert.match(container, /@mouseenter="pauseToast\(toast\.id\)"/, 'Hovering must pause the dismiss timer')
  assert.match(container, /@click\.stop="removeToast\(toast\.id\)"/, 'Manual close button must remain')
})
test('Ctrl/Cmd+Enter confirm is wired once and skips disabled buttons', () => {
  const src = read('src/composables/useCtrlEnterConfirm.ts')
  assert.match(src, /e\.ctrlKey \|\| e\.metaKey/, 'Both Ctrl and Cmd must trigger confirm')
  assert.match(src, /primary\.disabled\) return/, 'Disabled primary buttons must not be triggered')
  assert.match(read('src/App.vue'), /useCtrlEnterConfirm\(\)/, 'App must install the shortcut once')
  assert.match(read('src/components/common/Modal.vue'), /data-modal-panel/, 'Modal panels must be discoverable')
})
test('AdminFilesView allows inline rename through filesApi.rename', () => {
  const view = read('src/views/admin/AdminFilesView.vue')
  assert.match(view, /filesApi\.rename\(projectId, file\.id, name\)/, 'Rename must call the rename API')
  assert.match(view, /e\.key === 'Escape'/, 'Esc must cancel the rename')
  assert.match(view, /@blur="cancelRename"/, 'Clicking outside must cancel the rename')
})
