// アカウントの設定の左のメニュー（docs/design/mock の acctShell、2026-11-28）
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { acctNav } from '../src/domain/acctNav.ts'

const N = (o: Partial<{ admin: boolean; billing: boolean; viewer: boolean }> = {}) => acctNav({ admin: false, billing: false, viewer: false, ...o })
const labels = (xs: { to: string; label: string }[]) => xs.map((i) => [i.to, i.label])

test('設定: 課金のある設置はモックの 6 つと配信者欄（#390）', () => {
  assert.deepEqual(labels(N({ billing: true }).settings), [
    ['/settings/account', 'アカウント'], ['/settings/login', 'ログインと安全'], ['/plan', 'プラン'],
    ['/settings/invite', '招待とチケット'], ['/design', '受け取りページのデザイン'], ['/settings/profile', '配信者欄'], ['/discord', 'Discord 連携'],
  ])
})

test('設定: 課金の無い設置はプラン・招待とチケット・デザインを出さない', () => {
  assert.deepEqual(N().settings.map((i) => i.label), ['アカウント', 'ログインと安全', '配信者欄', 'Discord 連携'])
})

test('設定: 参加者に切り替えている時は配信者のページを出さない', () => {
  assert.deepEqual(N({ billing: true, viewer: true }).settings.map((i) => i.label), ['アカウント', 'ログインと安全'])
})

test('運営: サイト管理者だけ。ユーザー・招待・Discord', () => {
  assert.deepEqual(N().admin, [])
  assert.deepEqual(labels(N({ admin: true }).admin), [['/admin', 'ユーザー'], ['/admin/invites', '招待'], ['/admin/discord', 'Discord']])
})

test('今いる所: Discord の招待から戻る所も Discord 連携', () => {
  const dc = N().settings.find((i) => i.to === '/discord')!
  assert.ok(dc.match('/discord') && dc.match('/discord/callback'))
  const acct = N().settings[0]
  assert.ok(acct.match('/settings/account') && !acct.match('/settings/login'))
})

test('設定のページは左のメニュー（.acct-grid・.acct-nav）の中に置く', () => {
  const nav = readFileSync(new URL('../src/components/SettingsTabs.vue', import.meta.url), 'utf8')
  assert.match(nav, /<div class="acct-grid">\s*<nav class="card acct-nav" aria-label="アカウントの設定">/)
  assert.match(nav, /<div class="acct-main"><slot \/><\/div>/)
  for (const f of ['account/AccountSettings', 'account/Security', 'account/Plan', 'account/Invite', 'account/Design', 'account/Profile', 'account/DiscordSettings', 'admin/SiteAdmin', 'admin/AdminInvites', 'admin/AdminDiscord']) {
    const v = readFileSync(new URL(`../src/views/${f}.vue`, import.meta.url), 'utf8')
    assert.match(v, /<SettingsTabs>\s*<header class="ph">/, f)
  }
  // Discord の招待から戻る所も左のメニューの中（見出しの代わりに待ちのカード）
  assert.match(readFileSync(new URL('../src/views/account/DiscordCallback.vue', import.meta.url), 'utf8'), /<SettingsTabs>\s*<div class="card empty/)
})
