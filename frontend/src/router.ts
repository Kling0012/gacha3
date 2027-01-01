import { createRouter, createWebHashHistory, createWebHistory } from 'vue-router'
import Top from './views/Top.vue'
import Receive from './views/Receive.vue'
import { sessionLoaded, user } from './store/session.ts'
import { features, featuresLoaded } from './store/features.ts'
import { homeOf, modeOf, signedInHome } from './domain/mode.ts'
import { loginTo } from './domain/auth.ts'
import { isSite } from './site/flag.ts'
import { isStaleChunk, reloadOnce } from './domain/staleChunk.ts'
import { toast } from './toast.ts'
import { formatPageTitle, projectSectionTitle, resolveRouteTitle, type RouteTitle } from './composables/pageTitle.ts'

declare module 'vue-router' {
  interface RouteMeta {
    title?: RouteTitle
  }
}

const num = (k: string) => (r: { params: Record<string, string | string[]> }) => ({ [k]: Number(r.params[k]) })
const nums = (...ks: string[]) => (r: { params: Record<string, string | string[]> }) => Object.fromEntries(ks.map((k) => [k, Number(r.params[k])]))

export const router = createRouter({
  // 本物はパス（受け取りリンクはサーバーが /dl/{token} で出す）。サーバー無しのデモ（VITE_API=mock）だけハッシュ。
  history: import.meta.env.VITE_API === 'mock' ? createWebHashHistory() : createWebHistory(),
  routes: [
    // ログイン済みはホームを出さずにイベント一覧へ（ロゴ・「トップへ」から来ても同じ）。状態が分かるまで待つのでホームは一瞬も出ない
    { path: '/', component: Top, meta: { title: 'ガチャボックス' },
      beforeEnter: async () => { await Promise.all([sessionLoaded, featuresLoaded]); return user.value ? signedInHome(user.value, features.value.billing) : true } },
    // アカウント
    { path: '/signup', component: () => import('./views/Auth.vue'), props: { mode: 'signup' }, meta: { title: 'アカウント作成' } },
    { path: '/login', component: () => import('./views/Auth.vue'), props: { mode: 'login' }, meta: { title: 'ログイン' } },
    { path: '/signup/email', component: () => import('./views/auth/SignupEmail.vue'), meta: { title: 'メールアドレスの登録' } },
    { path: '/signup/terms', component: () => import('./views/auth/SignupTerms.vue'), meta: { title: 'アカウント作成' } },
    { path: '/forgot', component: () => import('./views/auth/Forgot.vue'), meta: { title: 'パスワードを忘れた' } },
    { path: '/reset', component: () => import('./views/auth/Reset.vue'), meta: { title: 'パスワードの再設定' } },
    { path: '/invite', component: () => import('./views/auth/Invite.vue'), meta: { title: '招待' } },
    { path: '/terms', component: () => import('./views/Terms.vue'), meta: { title: '利用規約' } },
    { path: '/legal/tokushoho', component: () => import('./views/Legal.vue'), meta: { title: '特定商取引法に基づく表記' } },
    { path: '/guide', component: () => import('./views/Guide.vue'), meta: { title: '使い方ガイド' } },
    { path: '/privacy', component: () => import('./views/Privacy.vue'), meta: { title: 'プライバシーポリシー' } },
    // ローカルモード（登録なし）
    { path: '/local', component: () => import('./views/LocalList.vue'), meta: { title: 'ガチャ' } },
    { path: '/local/history', component: () => import('./views/LocalHistory.vue'), meta: { title: '履歴' } },
    { path: '/local/g/:id', component: () => import('./views/GachaEdit.vue'), props: true, meta: { title: 'ガチャの中身' } },
    { path: '/local/g/:id/run', component: () => import('./views/GachaRun.vue'), props: true, meta: { title: '回す' } },
    // ログインした配信者（サーバー）
    { path: '/p', component: () => import('./views/account/ProjectList.vue'), meta: { auth: true, title: 'イベント', global: true } },
    // イベントの 8 ページ（設計案 6 章）。旧い ?tab= は新しいページへ
    { path: '/p/:pid(\\d+)', component: () => import('./views/project/Dashboard.vue'), props: num('pid'), meta: { auth: true, title: 'ダッシュボード', project: true },
      beforeEnter: (to) => { const m: Record<string, string> = { sets: 'sets', targets: 'targets', history: 'history' }; if (to.query.tab === 'files') return '/files'; const t = m[String(to.query.tab ?? '')]; return t ? `/p/${to.params.pid}/${t}` : true } },
    // 景品ファイルは配信者全体の景品ライブラリ（2026-11-22）。前のイベントの URL は全体へ
    { path: '/p/:pid(\\d+)/files', redirect: '/files' },
    // レアリティはガチャごとにガチャ設定の中で持つ（2026-11-27）。前のレアリティのページはガチャ設定へ
    { path: '/p/:pid(\\d+)/tags', redirect: (to) => `/p/${to.params.pid}/sets` },
    { path: '/p/:pid(\\d+)/:section(sets|run|targets|history|settings)', component: () => import('./views/project/ProjectSection.vue'),
      props: (r) => ({ pid: Number(r.params.pid), section: r.params.section }), meta: { auth: true, title: projectSectionTitle, project: true } },
    { path: '/p/:pid/g/:sid', component: () => import('./views/account/SetEdit.vue'), props: nums('pid', 'sid'), meta: { auth: true, title: 'ガチャの中身' } },
    { path: '/p/:pid/g/:sid/run', component: () => import('./views/account/SetRun.vue'), props: nums('pid', 'sid'), meta: { auth: true, title: '回す' } },
    // Discord は配信者全体の 1 ページ（2026-11-22）。古いイベントの下の URL はそこへ
    // 設定（2026-11-25 利用者「セキュリティじゃなくて設定というタブを作って、その中に」）: アカウント・ログインのタブ
    { path: '/settings', redirect: '/settings/account' },
    { path: '/settings/account', component: () => import('./views/account/AccountSettings.vue'), meta: { auth: true, title: 'アカウント設定', global: true } },
    { path: '/settings/login', component: () => import('./views/account/Security.vue'), meta: { auth: true, title: 'ログインと安全', global: true } },
    { path: '/settings/profile', component: () => import('./views/account/Profile.vue'), meta: { auth: true, title: 'プロフィール設定', global: true } },
    // 外部ログインの連携から戻る所（/security?oauth=…）も含めて、前の URL はログインのタブへ
    { path: '/security', redirect: (to) => ({ path: '/settings/login', query: to.query }) },
    { path: '/design', component: () => import('./views/account/Design.vue'), meta: { auth: true, title: 'デザイン', global: true } },
    // 招待リンクから来た人（/plan?invite=、backend の oauth.py も）は招待とチケットの入力欄へ
    { path: '/plan', component: () => import('./views/account/Plan.vue'), meta: { auth: true, title: 'プラン', global: true },
      beforeEnter: (to) => (typeof to.query.invite === 'string' ? { path: '/settings/invite', query: to.query } : true) },
    { path: '/settings/invite', component: () => import('./views/account/Invite.vue'), meta: { auth: true, title: '招待とチケット', global: true } },
    { path: '/discord', component: () => import('./views/account/DiscordSettings.vue'), meta: { auth: true, title: 'Discord 連携', global: true } },
    { path: '/p/:pid/discord', redirect: '/discord' },
    { path: '/discord/callback', component: () => import('./views/account/DiscordCallback.vue'), meta: { auth: true, title: 'Discord 連携の確認', global: true } },
    { path: '/p/:pid/t/:tid', component: () => import('./views/account/TargetDetail.vue'), props: nums('pid', 'tid'), meta: { auth: true, title: '参加者' } },
    { path: '/listeners', component: () => import('./views/people/People.vue'), meta: { auth: true, title: 'メンバー', global: true } },
    { path: '/listeners/:lid', component: () => import('./views/people/PersonDetail.vue'), props: num('lid'), meta: { auth: true, title: 'メンバー詳細', global: true } },
    { path: '/files', component: () => import('./views/people/Library.vue'), meta: { auth: true, title: '景品ファイル', global: true } },
    // 全部のイベントの履歴（2026-11-28 の新しいデザイン）
    { path: '/history', component: () => import('./views/account/AllHistory.vue'), meta: { auth: true, title: '履歴', global: true } },
    // 配信予定（#391）。参加者に切り替えている時は参加者の画面へ
    { path: '/schedule', component: () => import('./views/account/Schedule.vue'), meta: { auth: true, title: '配信予定', global: true },
      beforeEnter: async () => { await Promise.all([sessionLoaded, featuresLoaded]); return features.value.billing && modeOf(user.value) === 'viewer' ? homeOf('viewer') : true } },
    // 招待はサイト管理の中だけ（D5）
    { path: '/invites', redirect: '/admin/invites' },
    { path: '/admin', component: () => import('./views/admin/SiteAdmin.vue'), meta: { auth: true, title: 'ユーザー', global: true } },
    { path: '/admin/invites', component: () => import('./views/admin/AdminInvites.vue'), meta: { auth: true, title: '招待', global: true } },
    { path: '/admin/discord', component: () => import('./views/admin/AdminDiscord.vue'), meta: { auth: true, title: 'Discord の管理', global: true } },
    { path: '/pp/:id(\\d+)', component: () => import('./views/PublicProject.vue'), props: (r) => ({ id: Number(r.params.id) }), meta: { title: '公開イベント' } },
    { path: '/projects', component: () => import('./views/Explore.vue'), meta: { title: '公開中のイベント' } },
    // 旧い URL
    { path: '/site-admin/:rest(.*)*', redirect: '/admin' },
    { path: '/invitations', redirect: '/admin/invites' },
    // 旧いフロントのイベントの URL（/projects/:id・/projects/:id/admin/…）
    { path: '/projects/:id(\\d+)/:rest(.*)*', redirect: (to) => `/p/${to.params.id}` },
    { path: '/my-projects', redirect: '/p' },
    { path: '/forgot-password', redirect: (to) => ({ path: '/forgot', query: to.query }) },
    { path: '/reset-password', redirect: (to) => ({ path: '/reset', query: to.query }) },
    // リスナー・視聴者
    { path: '/s/:code', component: () => import('./views/ShortLink.vue'), props: true, meta: { title: '受け取り' } },
    { path: '/w/:code', component: () => import('./views/Watch.vue'), props: true, meta: { title: 'ウォッチパーティー' } },
    { path: '/dl/all/:token', component: () => import('./views/ReceiveAll.vue'), props: true, meta: { title: '受け取り' } },
    { path: '/dl/:token', component: Receive, props: true, meta: { title: '受け取り' } },
    { path: '/me', component: () => import('./views/MyPrizes.vue'), meta: { title: '自分の景品' } },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
  scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 },
})

// ログインが要るページ（meta.auth）: ログインしていなければログインのページへ。ログインの後は元のページに戻る
router.beforeEach(async (to) => {
  if (!to.meta.auth || isSite) return true
  await sessionLoaded
  return user.value ? true : loginTo(to.fullPath)
})

// 配備で古い版の JS が消えた後の移動（2026-11-27）: 移動先を新しい版で読み直す。読み直しても読めなければ知らせる
router.onError((err, to) => {
  if (!isStaleChunk(err)) return
  if (reloadOnce(sessionStorage, to.fullPath, Date.now())) location.assign(to.fullPath)
  else toast('ページを読み込めませんでした。再読み込みしてください')
})

router.afterEach((to) => {
  if (to.meta.project && to.params.pid) localStorage.setItem('gacha3-last-project', String(to.params.pid))
  document.title = formatPageTitle(resolveRouteTitle(to))
})
